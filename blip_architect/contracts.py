"""Evidence-only extraction. No remote fetch, execution or example values in plans."""

import json
import re
from collections import defaultdict
from urllib.parse import urlsplit, parse_qsl

from .integration import valid, route, IDENT

HEADER = r"[A-Za-z][A-Za-z0-9_-]{0,60}"
START = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*\.?\s+)?(GET|POST|PUT|PATCH|DELETE|HEAD)\s+(?:https?://[^/\s]+)?(/[\w./:{}-]*)(?:\s*$|\s+[-–—].*)",
    re.I,
)
STATUS = re.compile(
    r"^(?:HTTP(?:/\d\.\d)?\s+|(?:response|resposta)\s*:?\s*)?([2-5]\d\d)\b", re.I
)
TYPES = {
    "string": "string",
    "text": "string",
    "data/hora": "string",
    "datetime": "string",
    "uuid": "string",
    "integer": "integer",
    "int": "integer",
    "number": "number",
    "boolean": "boolean",
    "bool": "boolean",
    "object": "object",
    "objeto": "object",
}
ROW = re.compile(
    r"^("
    + IDENT
    + r")\s+(\S+)(?:\s+\([^)]{1,40}\))?\s+(sim|não|nao|yes|no|true|false|required|optional)\b(.*)",
    re.I,
)
RESPONSE = re.compile(r"^(?:respostas?|responses?|retorno)\b", re.I)


def field(value):
    kind = {
        int: "integer",
        float: "number",
        str: "string",
        bool: "boolean",
        dict: "object",
        list: "array",
    }.get(type(value))
    if not kind:
        raise ValueError("tipo não demonstrado")
    rule = dict(type=kind)
    if kind == "array":
        if (
            not value
            or len({type(v) for v in value}) != 1
            or type(value[0]) not in (int, float, str, bool)
        ):
            raise ValueError("lista sem tipo simples uniforme")
        rule["items"] = field(value[0])["type"]
    return rule


def merge(samples):
    result = {}
    for sample in samples:
        if not isinstance(sample, dict) or len(sample) > 35:
            raise ValueError("exemplo não é objeto plano suportado")
        for k, v in sample.items():
            if not valid(k):
                raise ValueError("campo inválido")
            shape = field(v)
            if k in result and shape != result[k]:
                raise ValueError("tipos conflitantes")
            result[k] = shape
    if len(result) > 35:
        raise ValueError("campos em excesso")
    for k in result:
        result[k]["required"] = all(k in s for s in samples)
    return result


def complete(op, examples):
    responses, variants = {}, {}
    counts = {}
    for status, rows in examples.items():
        if not status.startswith("2"):
            responses[status] = {}
            continue
        if not rows or len(rows) > 32:
            raise ValueError("resposta de sucesso sem exemplo válido")
        counts[status] = len(rows)
        props = responses[status] = merge(rows)
        if len(rows) < 2 or all(r["required"] for r in props.values()):
            continue
        for key, rule in props.items():
            if not rule["required"]:
                continue
            # Only a Boolean or explicit status tag may enter the schema, never tokens/IDs.
            if rule["type"] == "boolean":
                labels = [str(r[key]).lower() for r in rows]
            elif key.lower() in ("status", "type", "kind", "outcome") and all(
                isinstance(r[key], str)
                and re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_-]{0,39}", r[key])
                for r in rows
            ):
                labels = [r[key] for r in rows]
            else:
                continue
            if len(set(labels)) == len(rows):
                variants[status] = dict(
                    field=key,
                    cases={
                        label: sorted(k for k in row if not props[k]["required"])
                        for label, row in zip(labels, rows)
                    },
                )
                break
        else:
            raise ValueError("variantes de resposta sem discriminador inequívoco")
    if not counts:
        raise ValueError("faltam exemplos com código HTTP de sucesso")
    op.update(responses=responses, variants=variants, examples=counts)
    return op


def read_object(text):
    match = re.search(r'\{\s*(?:"|\})', text)
    if not match or text[: match.start()].rstrip().endswith("["):
        raise ValueError("JSON de exemplo ausente")
    try:
        return json.JSONDecoder().raw_decode(text[match.start() :])[0]
    except (ValueError, RecursionError):
        raise ValueError("JSON de exemplo incompleto") from None


def sections(text):
    current = None
    lines = []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        start = START.fullmatch(line)
        if start or (
            not STATUS.match(line)
            and re.match(r"^\d+(?:\.\d+)*\.?\s+[A-Za-zÀ-ÿ]", line)
        ):
            if current:
                yield (*current, lines)
            lines = []
            current = (start[1].upper(), start[2], n) if start else None
        elif current:
            lines.append(line)
    if current:
        yield (*current, lines)


def parse_section(op, lines):
    cut = next(
        (i for i, l in enumerate(lines) if RESPONSE.match(l) or STATUS.match(l)),
        len(lines),
    )
    if cut == len(lines):
        raise ValueError("seção sem resposta HTTP")
    auth, body, constraints = {}, {}, {}
    params = [["path", x] for x in re.findall(r"\{(" + IDENT + r")\}", op["path"])]
    mode = ""
    for i, line in enumerate(lines[:cut]):
        if re.fullmatch(r"(?:cabeçalhos?|headers?)\s*:?", line, re.I):
            mode = "headers"
        elif re.match(
            r"^(?:parâmetros? de consulta|query parameters?|query string)", line, re.I
        ):
            mode = "query"
        elif re.match(
            r"^(?:corpo da requisição|request body|body\b|payload\b)", line, re.I
        ):
            mode = "body"
        h = re.match(
            r"^(" + HEADER + r")(?::|\s+(?:sim|yes|required)\s+)(.*)", line, re.I
        )
        if h and (
            mode == "headers"
            or h[1].lower() in ("authorization", "x-api-key", "api-key")
        ):
            key = h[1]
            if key.lower() == "authorization":
                scheme = re.search(r"\b(Bearer|Basic)\b", h[2], re.I)
                if not scheme:
                    raise ValueError("esquema de autenticação incerto")
                auth[key] = scheme[1].title() + " "
            elif key.lower() not in (
                "content-type",
                "accept",
                "homologação",
                "body",
                "response",
                "request",
            ):
                auth[key] = ""
        if mode == "query":
            q = re.match(
                r"^(" + IDENT + r")\s+(sim|yes|required|true|não|no|optional)\b(.*)",
                line,
                re.I,
            )
            if q:
                if q[2].lower() in ("não", "no", "optional"):
                    raise ValueError("consulta opcional requer confirmação")
                params.append(["query", q[1]])
                if "yyyy-mm-dd" in q[3].lower():
                    constraints[q[1]] = {"date": True}
                count = re.search(r"\b(?:um dos|one of) (\d+) ", q[3], re.I)
                if count and 1 <= int(count[1]) <= 50:
                    heading = next(
                        (
                            j
                            for j in range(i + 1, cut)
                            if lines[j].lower() == "valores aceitos de " + q[1].lower()
                        ),
                        None,
                    )
                    if heading:
                        values = [
                            v.split()[0]
                            for v in lines[heading + 2 : heading + 2 + int(count[1])]
                            if v
                        ]
                        if len(values) == int(count[1]) and all(
                            valid(v) for v in values
                        ):
                            constraints.setdefault(q[1], {})["enum"] = values
        if line.startswith(op["method"] + " ") and "?" in line:
            for name, _ in parse_qsl(line.split("?", 1)[1], keep_blank_values=True):
                if not valid(name):
                    raise ValueError("parâmetro inválido")
                if ["query", name] not in params:
                    params.append(["query", name])
        row = ROW.match(line)
        if row and mode == "body" and row[2][0].isalpha():
            k, t, required, desc = row.groups()
            if not valid(k) or t.lower() not in TYPES or k in body:
                raise ValueError("declaração de campo incompatível")
            body[k] = dict(
                type=TYPES[t.lower()],
                required=required.lower() in ("sim", "yes", "true", "required"),
            )
            width = re.search(
                r"\b(?:de|exactly) (\d{1,4}) (?:caracteres|characters)\b", desc, re.I
            )
            if width:
                body[k].update(minLength=int(width[1]), maxLength=int(width[1]))
    if op["method"] in ("POST", "PUT", "PATCH"):
        raw = "\n".join(lines[:cut])
        if not body:
            body = merge([read_object(raw)])
        elif re.search(r'\{\s*"', raw):
            sample = read_object(raw)
            if any(
                k not in body or field(v)["type"] != body[k]["type"]
                for k, v in sample.items()
            ):
                raise ValueError("tabela e exemplo divergentes")
    codes = [
        (i, STATUS.match(l)[1])
        for i, l in enumerate(lines)
        if i >= cut and STATUS.match(l)
    ]
    examples = defaultdict(list)
    for j, (i, status) in enumerate(codes):
        rows = examples[status]
        if status.startswith("2"):
            rows.append(
                read_object(
                    "\n".join(
                        lines[i : codes[j + 1][0] if j + 1 < len(codes) else None]
                    )
                )
            )
    if any(
        k.startswith("2") and any(not v for v in rows) for k, rows in examples.items()
    ):
        raise ValueError("sucesso sem campos comprovados")
    return complete(
        dict(op, body=body, params=params, auth=auth, constraints=constraints), examples
    )


def text_contracts(text):
    groups = defaultdict(list)
    for method, path, n, lines in sections(text):
        if not route(method, path):
            continue
        # A concrete identifier copied from an example is not a new endpoint.
        if any(re.search(r"\d{4,}", seg) for seg in path.split("/")):
            continue
        op = dict(
            method=method,
            path=path,
            label=method + " " + path,
            source="Documento",
            line=n,
        )
        try:
            op = parse_section(op, lines)
        except ValueError as e:
            op["issue"] = str(e)
        except (TypeError, IndexError, AttributeError, RecursionError):
            op["issue"] = "formato não suportado"
        groups[method, path].append(op)
    for rows in groups.values():
        found = [x for x in rows if "body" in x]
        yield from found or [rows[-1]]


def collection(doc):
    # Only collapse fully identical structures. Divergent contracts remain ambiguous.
    seen = set()
    for item in requests(doc):
        key = json.dumps(item, sort_keys=True)
        if key not in seen:
            seen.add(key)
            yield item


def requests(doc):
    todo = [(doc, None)]
    while todo:
        row, auth = todo.pop()
        if not isinstance(row, dict):
            continue
        auth = row.get("auth") or auth
        children = row.get("item")
        if isinstance(children, list):
            todo.extend((child, auth) for child in reversed(children))
        req = row.get("request")
        if not isinstance(req, dict):
            continue
        op = None
        try:
            url = req["url"]
            raw = url if isinstance(url, str) else url.get("raw", "")
            parts = urlsplit(re.sub(r"^\{\{[^}]+\}\}", "", raw))
            structured = isinstance(url, dict)
            path = (
                "/" + "/".join(url["path"])
                if structured and isinstance(url.get("path"), list)
                else parts.path
            )
            path = re.sub(r"\{\{(" + IDENT + r")\}\}", r"{\1}", path)
            method = req["method"].upper()
            if not route(method, path):
                continue
            op = dict(
                method=method, path=path, label=method + " " + path, source="Postman"
            )
            params = [
                ["path", a or b]
                for a, b in re.findall(
                    r"/(?::(" + IDENT + r")|\{(" + IDENT + r")\})", path
                )
            ]
            if structured and "query" in url:
                params.extend(
                    ["query", q["key"]] for q in url["query"] if not q.get("disabled")
                )
            else:
                params.extend(
                    ["query", k]
                    for k, _ in parse_qsl(parts.query, keep_blank_values=True)
                )
            headers = {}
            a = req.get("auth") or auth or {}
            kind = a.get("type", "noauth")
            if kind in ("basic", "bearer"):
                headers["Authorization"] = kind.title() + " "
            elif kind == "apikey":
                props = {i["key"]: i.get("value") for i in a["apikey"]}
                if props.get("in", "header") != "header":
                    raise ValueError()
                headers[props["key"]] = ""
            elif kind != "noauth":
                raise ValueError()
            for h in req.get("header", []):
                if h.get("disabled") or h["key"].lower() in ("content-type", "accept"):
                    continue
                prefix = re.match(r"^(Bearer|Basic)\s", h.get("value", ""), re.I)
                headers[h["key"]] = prefix[1].title() + " " if prefix else ""
            if not all(valid(k) for _, k in params) or not all(
                re.fullmatch(HEADER, k) for k in headers
            ):
                raise ValueError()
            payload = req.get("body") or {}
            if payload and payload.get("mode") != "raw":
                raise ValueError()
            body = merge([json.loads(payload["raw"])]) if payload.get("raw") else {}
            examples = defaultdict(list)
            for e in row.get("response", []):
                status = str(e["code"])
                if not re.fullmatch("[2-5][0-9]{2}", status):
                    continue
                rows = examples[status]
                if status.startswith("2"):
                    rows.append(
                        {}
                        if status == "204" and not e.get("body")
                        else json.loads(e["body"])
                    )
            op = complete(dict(op, params=params, auth=headers, body=body), examples)
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            if op:
                op["issue"] = (
                    "confira o corpo JSON, a autenticação e os exemplos de sucesso salvos no Postman"
                )
        if op:
            yield op
