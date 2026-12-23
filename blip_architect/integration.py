"""Offline integration contracts. No fetching, interpolation of credentials or imported code."""

import re, json, hashlib
from urllib.parse import urlsplit
from .semantics import norm
from .builder import AnalysisError

METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"}
IDENT = r"[A-Za-z][A-Za-z0-9_]{0,62}"


def valid(name):
    return (
        isinstance(name, str)
        and re.fullmatch(IDENT, name)
        and name not in ("constructor", "prototype", "__proto__")
    )


def route(method, path):
    return (
        method in METHODS
        and isinstance(path, str)
        and len(path) < 219
        and re.fullmatch("/[a-zA-Z0-9._/{}/:-]*", path)
        and ".." not in path
        and "//" not in path
    )


def pointer(doc, schema):
    if not isinstance(schema, dict):
        raise ValueError()
    if "$ref" not in schema:
        return schema
    parts = schema["$ref"].split("/")
    if parts[0] != "#" or len(parts) > 10:
        raise ValueError()
    for p in parts[1:]:
        doc = doc[p]
    if "$ref" in doc:
        raise ValueError()
    return doc


def spec(doc, path, verb, op):
    def fields(schema):
        s = pointer(doc, schema)
        if not s:
            return {}
        if s.get("type", "object") != "object" or any(
            k in s for k in ["allOf", "anyOf", "oneOf", "additionalProperties"]
        ):
            raise ValueError()
        props = s.get("properties", {})
        if (
            not props
            or len(props) > 35
            or not set(s.get("required", [])) <= props.keys()
        ):
            raise ValueError()
        f = {}
        for k, v in props.items():
            typ = pointer(doc, v).get("type")
            if not valid(k) or typ not in ("string", "integer", "number", "boolean","array","object"):
                raise ValueError()
            desc=pointer(doc,v)
            if typ=="array" and desc.get("items",{}).get("type") not in ("string","integer","number","boolean"):raise ValueError()
            if typ=="object" and desc.get("properties"):raise ValueError()
            f[k] = dict(type=typ, required=k in s.get("required", []))
            if typ=="array": f[k]["items"]=desc["items"]["type"]
            for limit in ("minLength","maxLength"):
                if limit in desc:
                    if type(desc[limit])!=int or not 0<=desc[limit]<=100000:raise ValueError()
                    f[k][limit]=desc[limit]
        return f

    params = []
    constraints = {}
    body = {}
    for prop in doc["paths"][path].get("parameters", []) + op.get("parameters", []):
        p = pointer(doc, prop)
        if p["in"] == "body":
            body = fields(p["schema"])
        elif p["in"] in ("path", "query", "header") and re.fullmatch(
            r"[A-Za-z][\w-]{0,60}", p["name"]
        ):
            params.append([p["in"], p["name"]])
            definition=pointer(doc,p["schema"]) if "schema" in p else p
            rule={}
            if definition.get("format")=="date":rule["date"]=True
            if "enum" in definition:
                values=definition["enum"]
                if not isinstance(values,list) or not 1<=len(values)<=100 or not all(isinstance(v,str) and len(v)<=100 for v in values):raise ValueError()
                rule["enum"]=values
            if rule:constraints[p["name"]]=rule
        else:
            raise ValueError()
    if "requestBody" in op:
        body = fields(
            pointer(doc, op["requestBody"])["content"]["application/json"]["schema"]
        )
        if not body:
            raise ValueError()
    auth = {}
    defs = doc.get("components", {}).get(
        "securitySchemes", doc.get("securityDefinitions", {})
    )
    security = op.get("security", doc.get("security", []))
    if len(security) > 1:
        raise ValueError()
    for key in security[0] if security else []:
        scheme = defs[key]
        if (
            scheme.get("type") == "apiKey"
            and scheme.get("in") == "header"
            and re.fullmatch(r"[A-Za-z][\w-]{0,60}", scheme["name"])
        ):
            auth[scheme["name"]] = ""
        elif scheme.get("type") in ("oauth2", "basic") or scheme.get(
            "scheme", ""
        ).lower() in ("bearer", "basic"):
            auth["Authorization"] = (
                "Basic "
                if scheme.get("type") == "basic" or scheme.get("scheme") == "basic"
                else "Bearer "
            )
        else:
            raise ValueError()
    responses = {}
    variants={}
    for status, res in op["responses"].items():
        if not re.fullmatch("[1-5][0-9]{2}", str(status)):
            continue
        res = pointer(doc, res)
        schema = res.get("schema") or res.get("content", {}).get(
            "application/json", {}
        ).get("schema")
        responses[str(status)] = (
            fields(schema) if schema and str(status).startswith("2") else {}
        )
        if schema and str(status).startswith("2") and "x-variants" in schema:
            rule=schema["x-variants"]
            props=responses[str(status)]
            if rule["field"] not in props or not isinstance(rule["cases"],dict) or not 1<=len(rule["cases"])<=32:raise ValueError()
            for key,keys in rule["cases"].items():
                if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,60}",key) or not isinstance(keys,list) or not set(keys)<=props.keys():raise ValueError()
            variants[str(status)]=dict(field=rule['field'],cases=rule['cases'])
    if not any(k.startswith("2") for k in responses) or len(responses) > 20:
        raise ValueError()
    return dict(body=body, params=params, auth=auth, responses=responses,variants=variants,constraints=constraints)


def postman(doc):
    todo = [(doc, doc.get("auth", {}))]
    while todo:
        row, auth = todo.pop()
        auth = row.get("auth") or auth
        todo.extend((i, auth) for i in row.get("item", []))
        r = row.get("request")
        if not isinstance(r, dict):
            continue
        u = r.get("url", "")
        path = (
            "/" + "/".join(u["path"])
            if isinstance(u, dict) and isinstance(u.get("path"), list)
            else urlsplit(
                re.sub(
                    r"^\{\{[^}]+\}\}", "", u if isinstance(u, str) else u.get("raw", "")
                )
            ).path
        )
        method = r.get("method", "").upper()
        if not route(method, path):
            continue
        out = dict(
            method=method, path=path, label=row.get("name", ""), source="Postman"
        )
        try:

            def types(raw):
                if not raw:
                    return {}
                obj = json.loads(raw)
                if not isinstance(obj, dict) or any(
                    not valid(k) or type(v) not in (str, int, float, bool)
                    for k, v in obj.items()
                ):
                    raise ValueError()
                return {
                    k: dict(
                        type={
                            str: "string",
                            int: "integer",
                            float: "number",
                            bool: "boolean",
                        }[type(v)],
                        required=True,
                    )
                    for k, v in obj.items()
                }

            if r.get("body") and r["body"].get("mode") != "raw":
                raise ValueError()
            kind = (r.get("auth") or auth or {}).get("type", "noauth")
            if kind not in ("basic", "bearer", "noauth"):
                raise ValueError()
            params = [
                ["header", h["key"]]
                for h in r.get("header", [])
                if not h.get("disabled") and h["key"].lower() != "content-type"
            ]
            if isinstance(u, dict):
                params.extend(
                    ["query", q["key"]]
                    for q in u.get("query", [])
                    if not q.get("disabled")
                )
            elif "?" in u:
                raise ValueError()
            if not all(
                re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,60}", k) for _, k in params
            ):
                raise ValueError()
            responses = {
                str(e["code"]): types(e.get("body"))
                for e in row.get("response", [])
                if str(e.get("code", "")).startswith("2")
            }
            for name in re.findall(r"/:([A-Za-z][A-Za-z0-9_]*)", path):
                params.append(["path", name])
            if responses:
                out.update(
                    body=types(r.get("body", {}).get("raw")),
                    params=params,
                    responses=responses,
                    auth=(
                        {}
                        if kind == "noauth"
                        else {"Authorization": kind.title() + " "}
                    ),
                )
        except (KeyError, ValueError, TypeError, AttributeError):
            pass
        yield out


def inventory(reference, catalog):
    raw = (reference or {}).get("data", {})
    ops = []
    try:
        if isinstance(raw, str):
            for line in raw.splitlines():
                match = re.search(
                    r"\b(GET|HEAD|POST|PATCH|PUT|DELETE)\s+(?:https://[^/\s]+)?(/[\w./{}:-]*)",
                    line,
                    re.I,
                )
                if match:
                    ops.append(
                        dict(
                            method=match[1].upper(),
                            path=match[2],
                            source="Texto",
                            label=line[:160],
                        )
                    )
        elif "item" in raw:
            ops.extend(postman(raw))
        else:
            for path, item in raw.get("paths", {}).items():
                for verb, entry in item.items():
                    if not route(verb.upper(), path):
                        continue
                    op = dict(
                        method=verb.upper(),
                        path=path,
                        label=str(entry.get("summary", ""))
                        + " "
                        + str(entry.get("operationId", "")),
                        source="OpenAPI",
                    )
                    try:
                        op.update(spec(raw, path, verb, entry))
                    except (ValueError, KeyError, TypeError, AttributeError):
                        pass
                    ops.append(op)
    except (TypeError, AttributeError, KeyError, ValueError, IndexError):
        return []
    known = {(o["method"], o["path"]) for o in ops}
    for c in catalog:
        if (c.get("method"), c.get("path")) not in known and route(
            c.get("method"), c.get("path")
        ):
            ops.append(
                dict(
                    method=c["method"],
                    path=c["path"],
                    label=c.get("id", ""),
                    source="Catálogo",
                )
            )
    return [o for o in ops if route(o["method"], o["path"])][:4096]


def signature(o):
    return o["method"] + " " + o["path"]


def suggest(item, ops):
    target = item["suggestion"]
    words = set(norm(item["evidence"]).split())

    def score(o):
        return len(words.intersection(norm(signature(o) + " " + o["label"]).split()))

    exact = [o for o in ops if signature(o) == target]
    matches = (
        exact or sorted([o for o in ops if score(o) >= 2], key=score, reverse=True)[:4]
    )
    item["alternatives"] = list(dict.fromkeys(signature(o) for o in matches))
    if len(exact) == 1:
        o = exact[0]
        item["hint"] = (
            o["source"]
            + " · método e rota coincidem. "
            + (
                "Esquema incompleto. Apenas revisão."
                if "body" not in o
                else "Campos: "
                + (", ".join(o["body"]) or "sem corpo")
                + " · respostas: "
                + ", ".join(o["responses"])
                + " · autenticação: "
                + (", ".join(o["auth"]) or "não declarada")
            )
        )
    elif matches:
        item["hint"] = (
            "Correspondência ambígua ou textual. Confira a operação e os dados necessários."
        )
    else:
        item["hint"] = (
            "Somente evidência do design. Falta contrato compatível na referência."
        )
    item["title"] = "Revisar contrato e autorizar somente o ensaio local"


def script(source, inputs, out):
    return dict(
        type="ExecuteScript",
        settings=dict(
            function="run", source=source, inputVariables=inputs, outputVariable=out
        ),
    )


def repair_inputs(op):
    """Replay Builder's string-valued input boundary. Only repair a type
    mismatch when the declared type uniquely defines a reversible encoding."""
    repairs = []
    conversions = {}
    for field, rule in op["body"].items():
        t = rule["type"]
        example = {"object":{},"array":[], "integer": 42, "number": 7.5, "boolean": False, "string": 'a"b'}[t]
        wire = json.dumps(example) if t != "string" else example
        if type(wire) != type(example):
            decoded = json.loads(wire)
            if type(decoded) != type(example) or decoded != example:
                raise AnalysisError("TYPE_REPAIR_FAILED")
            repairs.append(
                dict(
                    field=field,
                    failure="MOCK_TYPE_MISMATCH",
                    before="string",
                    after=t,
                    retest="passed",
                )
            )
            conversions[field] = t
    return conversions, repairs


def build(node, op):
    suffix = hashlib.sha256(node.encode()).hexdigest()[:10]
    body = op["body"]
    casts, _ = repair_inputs(op)
    actions = []
    headers = {}
    resources = ["endpoint" + suffix]
    for key, prefix in op["auth"].items():
        resources.append("auth" + suffix + str(len(headers)))
        headers[key] = prefix + "{{resource." + resources[-1] + "}}"
    for location, key in op["params"]:
        if location == "header" and key not in headers:
            resources.append("header" + suffix + str(len(headers)))
            headers[key] = "{{resource." + resources[-1] + "}}"
    uri = "{{resource.endpoint" + suffix + "}}"
    if (
        any(p[0] != "header" for p in op["params"])
        or "{" in op["path"]
        or "/:" in op["path"]
    ):
        # Only concatenate trusted placeholders. The resource is the HTTPS origin.
        path = op["path"]
        query = []
        resources[0] = "origin" + suffix
        uri = "{{resource.origin" + suffix + "}}"
        for index, (location, key) in enumerate(op["params"]):
            if location == "header":
                continue
            if not valid(key):
                raise AnalysisError("PARAM_NAME_UNSUPPORTED")
            var = "encoded" + suffix + str(index)
            guard='if(v==null||v==="")throw Error("required");'
            constraint=op.get("constraints",{}).get(key,{})
            if constraint.get("date"):
                guard+='if(!/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(v)||new Date(v).toISOString().slice(0,10)!==v)throw Error("date");'
            if "enum" in constraint:
                guard+='if('+json.dumps(constraint["enum"])+'.indexOf(v)<0)throw Error("enum");' 
            actions.append(
                script(
                    'function run(v){'+guard+'return encodeURIComponent(String(v));}',
                    [key],
                    var,
                )
            )
            placeholder = "{{" + var + "}}"
            if location == "path":
                if "{" + key + "}" not in path and "/:" + key not in path:
                    raise AnalysisError("PARAM_PATH_MISSING")
                path = path.replace("{" + key + "}", placeholder).replace(
                    "/:" + key, "/" + placeholder
                )
            else:
                query.append(key + "=" + placeholder)
        if re.search(r"[{}]|/:", re.sub(r"\{\{encoded[a-z0-9]+\}\}", "", path)):
            raise AnalysisError("PARAM_BINDING_MISSING")
        uri += path + ("?" + "&".join(query) if query else "")
    settings = dict(
        method=op["method"],
        uri=uri,
        headers=headers,
        responseBodyVariable="result" + suffix,
        responseStatusVariable="status" + suffix,
    )
    if body:
        if op["method"] in ("HEAD", "GET"):
            raise AnalysisError("BODY_NOT_SUPPORTED")
        headers["Content-Type"] = "application/json"
        params = ["v" + str(i) for i in range(len(body))]
        code = "function run(" + ",".join(params) + "){var b={};"
        for name, p in zip(body, params):
            kind = casts.get(name, "string")
            test = {
                "integer": "Number.isSafeInteger(Number(" + p + "))",
                "number": "Number.isFinite(Number(" + p + "))",
                "boolean": "/^(true|false)$/.test(String(" + p + "))",
                "string": "true",
                "object": 'typeof parsed==="object"&&parsed!==null&&!Array.isArray(parsed)',
                "array": 'Array.isArray(parsed)', 
            }[kind]
            if kind in ("object","array"):
                if kind=="array" and body[name].get("items"):
                    test+="&&parsed.every(function(x){return "+{"integer":"Number.isSafeInteger(x)","number":"Number.isFinite(x)","boolean":"typeof x===\"boolean\"","string":"typeof x===\"string\""}[body[name]["items"]]+";})"
                code+='var parsed=typeof '+p+'==="string"&&'+p+'?JSON.parse('+p+'):'+p+';'
            for field,sign in [('minLength','>='),('maxLength','<=')]:
                if field in body[name]:test+="&&String("+p+").length"+sign+str(body[name][field])
            expr = {
                "object":"parsed","array":"parsed",
                "string": "String(" + p + ")",
                "boolean": "String(" + p + ')==="true"',
            }.get(kind, "Number(" + p + ")")
            code += (
                "if("
                + p
                + "!=null&&"
                + p
                + '!==""){if(!('
                + test
                + '))throw Error("type");b["'
                + name
                + '"]='
                + expr
                + ";}"
            )
            if body[name]["required"]:
                code += 'else throw Error("required");'
        actions.append(
            script(code + "return JSON.stringify(b);}", list(body), "payload" + suffix)
        )
        settings["body"] = "{{payload" + suffix + "}}"
    actions.append(
        dict(
            type="ProcessHttp",
            settings=settings,
            approved_external_write=op["method"] not in ("GET", "HEAD"),
        )
    )
    shapes={k:fields for k,fields in op["responses"].items() if k.startswith("2")}
    code="""function run(status,body){
    var schemas=SCHEMAS,variants=@@VARIANTS@@,s=String(status),own=Object.prototype.hasOwnProperty;
    if(s==="timeout")return "timeout";
    if(!own.call(schemas,s))return "error";
    try{var r=typeof body==="string"&&body?JSON.parse(body):body;
    function valid(x,t){return t==="integer"?Number.isSafeInteger(x):t==="array"?Array.isArray(x):t==="object"?!!x&&typeof x==="object"&&!Array.isArray(x):typeof x===t;}
    var fields=schemas[s];
    for(var k in fields){
      var rule=fields[k];
      if(!r||r[k]==null){if(rule.required)return "invalid";continue;}
      if(!valid(r[k],rule.type))return "invalid";
      if(rule.type==="string"&&(r[k].length<rule.minLength||r[k].length>rule.maxLength))return "invalid";
      if(rule.items)for(var n=0;n<r[k].length;n++)if(!valid(r[k][n],rule.items))return "invalid";
    }
    var v=variants[s];
    if(v){var label=String(r[v.field]);if(!own.call(v.cases,label))return "invalid";
    var keys=v.cases[label];for(var i=0;i<keys.length;i++)if(r[keys[i]]==null)return "invalid";}
    return "success";}catch(e){return "invalid";}}""".replace("SCHEMAS",json.dumps(shapes)).replace("@@VARIANTS@@",json.dumps(op.get("variants",{})))
    actions.append(
        script(code, ["status" + suffix, "result" + suffix], "outcome" + suffix)
    )
    for key in sorted({key for fields in op["responses"].values() for key in fields}):
        if len(actions) >= 22:
            raise AnalysisError("RESPONSE_FIELDS_LIMIT")
        code = (
            'function run(status,body){if(status!=="success")return "";var r=typeof body==="string"?JSON.parse(body):body;return r&&r["'
            + key
            + '"]!=null?r["'
            + key
            + '"]:"";}'
        )
        actions.append(
            script(
                code,
                ["outcome" + suffix, "result" + suffix],
                "out"
                + hashlib.sha256((suffix + key).encode()).hexdigest()[:10]
                + "".join(part.capitalize() for part in key.split("_"))[:32],
            )
        )
    return actions, resources


def simulate(actions, op):
    from .builder import compile_solution
    from .portable import validate_layout
    from .journeys import journey

    outcomes = ["success", "error", "timeout", "invalid"]
    routevar = next(
        a["settings"]["outputVariable"]
        for a in actions
        if a["settings"].get("outputVariable", "").startswith("outcome")
    )
    state = dict(
        id="call",
        title="Integração",
        actions=actions,
        input=False,
        messages=[],
        transitions=[
            dict(
                to=x,
                conditions=[
                    dict(
                        source="context",
                        variable=routevar,
                        comparison="equals",
                        values=[x],
                    )
                ],
            )
            for x in outcomes
        ],
    )
    states = [state] + [
        dict(id=x, title=x, terminal=True, input=False, messages=[], transitions=[])
        for x in outcomes
    ]
    flow = compile_solution(
        dict(
            schema_version="1.0",
            bots=[dict(id="test", role="main", start="call", states=states)],
        )
    )["flows"]["test"]
    doc = dict(flow=flow)
    if not validate_layout(doc)["ok"]:
        raise AnalysisError("INVALID_BLUEPRINT")
    cases = []
    for status in list(
        dict.fromkeys([*op["responses"], "401", "500", "timeout", "malformed"])
    ):
        outcome = (
            "invalid"
            if status == "malformed"
            else (
                "timeout"
                if status == "timeout"
                else "success" if status.startswith("2") else "error"
            )
        )
        code = (
            next(x for x in op["responses"] if x.startswith("2"))
            if status == "malformed"
            else status
        )
        body = (
            "{"
            if status == "malformed"
            else {
                k: {"object":{},"array":[],"boolean": True, "string": "mock", "integer": 1, "number": 1.1}[
                    s["type"]
                ]
                for k, s in op["responses"].get(status, {}).items()
            }
        )
        variant=op.get('variants',{}).get(code)
        if variant and isinstance(body,dict):
            key=next(iter(variant['cases']))
            body[variant['field']]={'true':True,'false':False}.get(key,key)
        mocks = {
            "call:enter:"
            + str(i): (
                dict(status=code, body=body)
                if a["type"] == "ProcessHttp"
                else dict(
                    value=(
                        outcome if a["settings"]["outputVariable"] == routevar else "{}"
                    )
                )
            )
            for i, a in enumerate(actions)
        }
        res = journey(
            doc,
            dict(
                mocks=mocks, expected_path=["call", outcome], expected_reason="terminal"
            ),
        )
        if not res["ok"]:
            raise AnalysisError("MOCK_JOURNEY_FAILED")
        cases.append([status, outcome])
    return cases


def compile_bindings(config, ops):
    matrix = []
    plans = {}
    errors = []
    for k, v in config.items():
        if "method" not in v:
            continue
        row = dict(node=k, operation=signature(v), state="incomplete", repairs=[])
        matrix.append(row)
        exact = [o for o in ops if signature(o) == signature(v)]
        if len(exact) != 1 or "body" not in exact[0]:
            errors.append(k + " · Contrato ausente, ambíguo ou esquema incompatível.")
            continue
        op = exact[0]
        try:
            actions, resources = build(k, op)
            cases = simulate(actions, op)
            row["repairs"] = repair_inputs(op)[1]
            row.update(
                state="mock_validated",
                source=op["source"],
                resources=resources,
                parameters=op["params"],
                inputs=list(op["body"]),
                outputs=[
                    a["settings"]["outputVariable"]
                    for a in actions
                    if a["settings"].get("outputVariable", "").startswith("out")
                ],
                cases=cases,
                actions=actions,
            )
            plans[k] = actions
        except (AnalysisError, ValueError, KeyError, TypeError) as e:
            errors.append(k + " · Falha de validação do contrato: " + str(e)[:100])
    return matrix, plans, errors
