"""Compile data-backed predicates. Reference code is never copied or evaluated."""

from collections import defaultdict
import re, json
from .graph import links, digest
from .quality import actions, waits
from .builder import _uid, AnalysisError
from .semantics import norm


def messages(state):
    for a in actions(state):
        if a.get("type") == "SendMessage":
            v = a.get("settings", {}).get("content")
            if isinstance(v, dict):
                v = v.get("text")
            if isinstance(v, str):
                yield v


def similar(left, right):
    a, b = [set(norm(" ".join(messages(s))).split()) for s in (left, right)]
    return len(a & b) >= 5 and len(a & b) / max(1, len(a | b)) >= 0.65


def learn_first(flow, new, returning):
    matches = set()
    for sid, state in flow.items():
        first = flow.get((state.get("$defaultOutput") or {}).get("stateId"))
        if not first or not similar(first, new):
            continue
        for e in state["$conditionOutputs"]:
            other = flow.get(e.get("stateId"))
            if not other or not similar(other, returning):
                continue
            cs = e.get("conditions", [])
            if (
                len(cs) != 2
                or [c.get("comparison") for c in cs] != ["exists", "equals"]
                or e.get("conditionType", "and") != "and"
            ):
                continue
            var = cs[0].get("variable", "")
            if (
                not re.fullmatch(r"contact\.extras\.[A-Za-z][a-zA-Z0-9_]{0,60}", var)
                or cs[1].get("variable") != var
            ):
                continue
            values = cs[1].get("values")
            if (
                not isinstance(values, list)
                or len(values) != 1
                or str(values[0]).lower() not in ("true", "sim", "yes", "1")
            ):
                continue
            field = var.split(".")[-1]
            if any(
                a.get("type") == "MergeContact"
                and not a.get("conditions")
                and a.get("settings", {}).get("extras", {}).get(field) == values[0]
                for a in actions(first)
            ):
                matches.add((sid, field, str(values[0])))
    return next(iter(matches)) if len(matches) == 1 else None


def hours(text):
    days = ["segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo"]
    import unicodedata

    text = (
        unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    )
    rows = set()
    for a, b, h, m, x, y in re.findall(
        r"\b(\w+)(?:-feira)?\s+a\s+(\w+)(?:-feira)?\s*,?\s*das\s+(\d{1,2})[h:](\d{2})?\s+as\s+(\d{1,2})[h:](\d{2})?",
        text,
    ):
        if a not in days or b not in days or days.index(a) > days.index(b):
            continue
        if max(int(h), int(x)) > 23 or max(int(m or 0), int(y or 0)) > 59:
            continue
        lo, hi = int(h) * 60 + int(m or 0), int(x) * 60 + int(y or 0)
        if lo < hi:
            rows.add((days.index(a) + 1, days.index(b) + 1, lo, hi))
    return next(iter(rows)) if len(rows) == 1 else None


def clock(rule, minutes):
    a, b, lo, hi = rule
    return f"function run(){{var d=new Date(Date.now()+({minutes})*60000),day=d.getUTCDay()||7,t=d.getUTCHours()*60+d.getUTCMinutes();return day>={a}&&day<={b}&&t>={lo}&&t<{hi};}}"


def learn_phone(flow):
    options = set()
    for s in flow.values():
        for act in actions(s):
            cfg = act.get("settings", {})
            if act.get("type") != "ExecuteScript" or not re.search(
                "phone|telefone", cfg.get("outputVariable", ""), re.I
            ):
                continue
            source = cfg.get("source", "")
            digits = re.findall(
                r'\bddd\w*\s*=\s*\[([\d\s,\'"]{20,1000})\]', source, re.I
            )
            if (
                len(digits) != 1
                or r"\d{10,11}" not in source
                or ".includes(" not in source
            ):
                continue
            codes = sorted(set(re.findall(r'["\'](\d\d)["\']', digits[0])))
            if codes:
                options.add(tuple(codes))
    return next(iter(options)) if len(options) == 1 else None


def operation_actions(human, operation):
    """Exact HTTP operation only. A suffix match could borrow unrelated bindings."""
    verb, path = operation.split(" ", 1)
    origins = set()
    matches = []
    for h in human.values():
        for act in actions(h):
            cfg = act.get("settings", {})
            if act.get("type") != "ProcessHttp" or cfg.get("method") != verb:
                continue
            uri = cfg.get("uri", "")
            if not isinstance(uri, str):
                continue
            base = uri.partition("?")[0]
            prefix = re.match(r"^(?:https?://[^/?#]+|\{\{[a-zA-Z][\w.]*\}\})", base)
            host = prefix[0] if prefix else ""
            if base[len(host) :] != path:
                continue
            origins.add(host)
            matches.append(act)
    return matches if len(origins) == 1 else []


def input_field(human, row, seen):
    # Only accept a unique request field fed solely by a captured input.
    sources = defaultdict(set)
    for h in human.values():
        for a in actions(h):
            cfg = a.get("settings", {})
            if a.get("type") == "SetVariable":
                sources[cfg.get("variable")].add(str(cfg.get("value")))
            elif cfg.get("outputVariable"):
                sources[cfg["outputVariable"]].add(None)
    candidates = []
    for name in row["inputs"]:
        refs = seen.get(name, set())
        if len(refs) != 1 or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*", name):
            continue
        v = next(iter(refs))
        match = re.fullmatch(r"\{\{([a-zA-Z]\w*)\}\}", v)
        if (
            v == "{{input.content}}"
            or match
            and sources[match[1]] == {"{{input.content}}"}
        ):
            candidates.append(name)
    return candidates[0] if len(candidates) == 1 else None


def array_field(label, api):
    # Match singularity questions to a unique typed field, independent of spelling.
    if not re.search(
        r"\b(?:apenas (?:um|uma)|somente (?:um|uma)|only one|single|exactly one)\b",
        label,
    ):
        return None
    words = set(label.replace("e mail", "email").split()) - {
        "apenas",
        "somente",
        "single",
        "exactly",
        "only",
        "one",
        "uma",
        "validacao",
        "dados",
        "usuario",
        "retorno",
        "array",
        "api",
    }
    matches = set()
    for sid, row in api.items():
        for schema in row["contract"]["responses"].values():
            for field, spec in schema.items():
                if spec.get("type") != "array":
                    continue
                tokens = norm(re.sub(r"([a-z])([A-Z])", r"\1 \2", field)).split()
                if any(
                    len(w) >= 3 and (w in tokens or w + "s" in tokens) for w in words
                ):
                    matches.add((sid, field))
    return next(iter(matches)) if len(matches) == 1 else None


def automate(doc, proof, ref, rows, found):
    example = ref.get("example") or {}
    human = example.get("flow", {})
    if not isinstance(human, dict) or len(human) > 3000:
        raise AnalysisError("INVALID_EXAMPLE")
    if human and any(
        not isinstance(s, dict)
        or not isinstance(s.get("$conditionOutputs"), list)
        or not isinstance(s.get("$contentActions"), list)
        for s in human.values()
    ):
        raise AnalysisError("INVALID_EXAMPLE")
    flow = doc["flow"]
    origin = proof["origin"]
    by_node = proof["nodes"]
    rules = proof["inferred"] = []
    contexts = proof["scenarios"] = []
    incoming = defaultdict(set)
    for i, s in flow.items():
        for e in links(s):
            incoming[e["stateId"]].add(i)

    def add(s, kind, settings, leave=False):
        phase = "$leavingCustomActions" if leave else "$enteringCustomActions"
        s[phase].append(
            {
                "$id": _uid(s["id"], phase, str(len(s[phase]))),
                "type": kind,
                "settings": settings,
                "$invalid": False,
            }
        )

    def assign(s, var, val, leave=False):
        add(s, "SetVariable", dict(variable=var, value=val), leave)

    def script(s, var, args, src):
        add(
            s,
            "ExecuteScript",
            dict(function="run", inputVariables=args, outputVariable=var, source=src),
        )

    def record(k, kind, facts):
        rules.append(dict(node=k, rule=kind, evidence=facts))
        proof["setup"] = [
            x for x in proof["setup"] if x["node"] != k or x["kind"] != "condition"
        ]

    def condition(var, val, cmp="equals"):
        return dict(
            source="context",
            variable=var,
            comparison=cmp,
            values=[] if val is None else [val],
        )

    def nearest(i):
        seen = set()
        while len(incoming[i]) == 1:
            i = next(iter(incoming[i]))
            if i in seen or i not in flow or waits(flow[i]):
                break
            seen.add(i)
            if i in api:
                return api[i]

    api = {by_node[r["node"]]: r for r in rows if r["node"] in by_node}
    offset = ref.get("utc_minutes")
    codes = learn_phone(human)
    if codes:
        proof["test_area_code"] = codes[0]
    if human:
        proof["example_sha256"] = digest(example)
    for i, s in flow.items():
        k = origin.get(i)
        if not k:
            continue
        label = norm(s["$title"].split(" · ")[0])
        edges = s["$conditionOutputs"]
        if not edges or not all(
            len(e["conditions"]) == 1
            and re.fullmatch(
                "route[a-f0-9]{14}", e["conditions"][0].get("variable", "")
            )
            for e in edges
        ):
            continue
        literals = [e["conditions"][0]["values"][0] for e in edges]
        by = {norm(v): e for v, e in zip(literals, edges)}
        yes, no = by.get("sim"), by.get("nao")
        var = "verified" + digest(k)[:12]

        def binary():
            yes["conditions"] = [condition(var, "true")]
            no["conditions"] = [condition(var, "false")]

        if yes and no and len(edges) == 2:
            if "primeiro acesso" in label:
                selected = learn_first(human, flow[yes["stateId"]], flow[no["stateId"]])
                if not selected or len(incoming[yes["stateId"]]) != 1:
                    continue
                evidence, field, value = selected
                key = "contact.extras." + field
                no["conditions"] = [
                    condition(key, None, "exists"),
                    condition(key, value),
                ]
                yes["conditions"] = [
                    condition(key, None, "notExists"),
                    condition(key, value, "notEquals"),
                ]
                yes["conditionType"] = "or"
                s["$conditionOutputs"] = [no, yes]
                add(flow[yes["stateId"]], "MergeContact", dict(extras={field: value}))
                contexts.append(dict(contact={key: value}))
                record(k, "contact_history", dict(state=evidence, property=key))
                continue
            if (
                "horario de atendimento" in label
                and type(offset) is int
                and -720 <= offset <= 840
            ):
                window = hours(
                    found.get(origin[no["stateId"]], {}).get("characters", "")
                    or " ".join(messages(flow[no["stateId"]]))
                )
                if not window:
                    continue
                script(s, var, [], clock(window, offset))
                binary()
                for minute in [window[2] - 1, window[2], window[3] - 1, window[3]]:
                    contexts.append(
                        dict(
                            epoch=1704067200000
                            + ((window[0] - 1) * 1440 + minute - offset) * 60000
                        )
                    )
                contexts.append(
                    dict(epoch=1704067200000 + (6 * 1440 + window[2] - offset) * 60000)
                )
                record(
                    k,
                    "weekly_window",
                    dict(
                        source=origin[no["stateId"]], window=window, utc_minutes=offset
                    ),
                )
                continue
            threshold = re.search(
                r"\b([2-9])(?:a|o)? (?:tentativa|erro no mesmo ponto)", label
            )
            if threshold:
                count = "attempt" + digest(k)[:12]
                assign(flow["onboarding"], count, "0")
                script(
                    s,
                    count,
                    [count],
                    "function run(n){return String((Number(n)||0)+1);}",
                )
                script(
                    s,
                    var,
                    [count],
                    "function run(n){return Number(n)>=" + threshold[1] + ";}",
                )
                binary()
                record(
                    k,
                    "attempt_threshold",
                    dict(limit=int(threshold[1]), scope="session"),
                )
                proof["issues"].append(
                    dict(
                        node=k,
                        reason="Definir quando reiniciar a contagem de tentativas.",
                    )
                )
                continue
            if (
                "telefone" in label
                and "formato valido" in label
                and codes
                and len(incoming[i]) == 1
            ):
                prev = flow[next(iter(incoming[i]))]
                if waits(prev):
                    assign(prev, "phoneNumber", "{{input.content}}", True)
                    script(
                        s,
                        var,
                        ["phoneNumber"],
                        r'function run(v){var p=String(v||"").replace(/\D/g,"");return /^\d{10,11}$/.test(p)&&! /^(\d)\1+$/.test(p)&&'
                        + json.dumps(codes)
                        + ".indexOf(p.slice(0,2))>=0;}",
                    )
                    binary()
                    record(k, "phone_shape", dict(area_codes=len(codes)))
                    continue
        if (
            len(set(e["stateId"] for e in edges)) == 1
            and len(edges) > 1
            and s.get("$defaultOutput", {}).get("stateId") == "fallback"
        ):
            # A status not present in the design must still use fallback.
            if not all(re.match(r"^\d{3}\b", x) for x in literals):
                continue
        row = nearest(i)
        if row:
            http = next(
                a["settings"] for a in row["actions"] if a["type"] == "ProcessHttp"
            )
            status = [re.match(r"^(\d{3})\b", v) for v in literals]
            if (
                all(status)
                and len({m[1] for m in status}) == len(edges)
                and all(m[1] in row["contract"]["responses"] for m in status)
            ):
                for e, code in zip(edges, status):
                    e["conditions"] = [
                        condition(http["responseStatusVariable"], code[1])
                    ]
                record(k, "http_status", dict(source=row["node"]))
                continue
            for spec in row["contract"].get("variants", {}).values():
                field = spec["field"]
                cases = [
                    re.sub("^" + re.escape(field) + r"\s*:\s*", "", v).strip()
                    for v in literals
                ]
                out = [n for n in row["outputs"] if n.lower().endswith(field.lower())]
                if (
                    len(out) != 1
                    or set(cases) != set(spec["cases"])
                    or len(set(cases)) != len(edges)
                ):
                    continue
                for e, v in zip(edges, cases):
                    e["conditions"] = [condition(out[0], v)]
                record(k, "response_variant", dict(field=field, source=row["node"]))
                break
        if "categoria das notas" in label and len(incoming[i]) == 1:
            prev = flow[next(iter(incoming[i]))]
            ranges = [re.fullmatch(r"([0-9]+)-([0-9]+)", v) for v in literals]
            if (
                not all(ranges)
                or not waits(prev)
                or any(
                    len(r[1]) > 3
                    or len(r[2]) > 3
                    or not 0 <= int(r[1]) <= int(r[2]) <= 100
                    for r in ranges
                )
            ):
                continue
            choices = {
                int(t)
                for r in ranges
                for t in range(int(r[1]), min(101, int(r[2]) + 1))
            }
            if not choices or sum(int(r[2]) - int(r[1]) + 1 for r in ranges) != len(
                choices
            ):
                continue
            script(
                s,
                var,
                ["input.content"],
                r'function run(v){var m=/^([0-9]+)(?:\s*-|$)/.exec(String(v));return m?m[1]:"invalid";}',
            )
            for e, r in zip(edges, ranges):
                e["conditions"] = [
                    dict(
                        source="context",
                        variable=var,
                        comparison="equals",
                        values=[str(j) for j in range(int(r[1]), int(r[2]) + 1)],
                    )
                ]
            record(k, "score_ranges", dict(labels=literals))
    # Only compile safe platform bindings confirmed by the same method, path and field.
    captured = {}
    phone_targets = set()
    for i, row in api.items():
        s = flow[i]
        verb, path = row["operation"].split(" ", 1)
        seen = defaultdict(set)
        for a in operation_actions(human, row["operation"]):
            cfg = a["settings"]
            uri = cfg["uri"]
            try:
                body = json.loads(cfg.get("body") or "{}")
            except (ValueError, TypeError):
                continue
            if not isinstance(body, dict):
                continue
            for field, v in list(body.items()) + re.findall(r"[?&](\w+)=([^&]+)", uri):
                if isinstance(v, str):
                    seen[field].add(v)
        captured[i] = input_field(human, row, seen)
        required = {k for k, v in row["contract"]["body"].items() if v.get("required")}
        fields = set(row["inputs"]) | {v for _, v in row["parameters"]}
        bindings = {}
        for field in fields:
            refs = seen[field]
            if len(refs) != 1:
                continue
            v = next(iter(refs))
            if v in (
                "{{contact.identity}}",
                "{{calendar.datetime}}",
                "{{input.message.id}}",
                "{{contact.name}}",
                "{{contact.phoneNumber}}",
            ):
                if field in required or field not in row["inputs"]:
                    bindings[field] = v
            elif re.fullmatch(r"\+\d{1,3}\{\{contact.phoneNumber\}\}", v):
                bindings[field] = v
        proof.setdefault("optional_inputs", {})[i] = sorted(
            set(row["inputs"]) - required
        )
        if any("{{contact.phoneNumber}}" in value for value in bindings.values()):
            phone_targets.add(i)
        if bindings:
            for field, v in sorted(bindings.items(), reverse=True):
                s["$enteringCustomActions"].insert(
                    0,
                    {
                        "$id": _uid(i, "binding", field),
                        "type": "SetVariable",
                        "settings": dict(variable=field, value=v),
                        "$invalid": False,
                    },
                )
            record(origin[i], "request_sources", sorted(bindings))
        for field in {
            name for spec in row["contract"]["responses"].values() for name in spec
        }:
            matches = [x for x in row["outputs"] if x.lower().endswith(field.lower())]
            if field.lower() in {
                "password",
                "secret",
                "authorization",
                "token",
                "apikey",
            }:
                continue
            if len(matches) != 1 or not re.fullmatch(
                r"[a-zA-Z][a-zA-Z0-9_]{0,60}", field
            ):
                continue
            if not any(
                field in a.get("settings", {}).get("inputVariables", [])
                or "{{" + field + "}}" in str(a.get("settings", {}).get("content", ""))
                for st in flow.values()
                for a in actions(st)
            ):
                continue
            if (
                sum(
                    any(field in r for r in other["contract"]["responses"].values())
                    for other in api.values()
                )
                != 1
            ):
                continue
            assign(s, field, "{{" + matches[0] + "}}")
            record(origin[i], "response_source", field)
    # Map an explicit option slot to the exact connected list, not to a fabricated resource.
    for i, s in flow.items():
        k = origin.get(i)
        if not k or not waits(s) or len(incoming[i]) != 1:
            continue
        parent = next(iter(incoming[i]))
        menus = [
            a["settings"]["content"]
            for a in actions(flow[parent])
            if a.get("settings", {}).get("type") == "application/vnd.lime.select+json"
        ]
        if len(menus) != 1:
            continue
        values = [x["text"] for x in menus[0]["options"]]
        slots = [
            x
            for x in proof["setup"]
            if x["node"] == k
            and x["kind"] == "option"
            and norm(x["source"]) in ("opcao", "option")
        ]
        if len(slots) != 1:
            continue
        conditions = [c for e in s["$conditionOutputs"] for c in e["conditions"]]
        slot = [
            c
            for c in conditions
            if c.get("values") == ["{{resource." + slots[0]["resource"] + "}}"]
        ]
        if len(slot) != 1 or any(v in values for c in conditions for v in c["values"]):
            continue
        slot[0]["values"] = values
        proof["setup"].remove(slots[0])
        proof["issues"] = [
            r
            for r in proof["issues"]
            if not (
                r["node"] == origin[parent]
                and r["reason"].startswith("Opções sem saída")
            )
        ]
        record(k, "list_options", len(values))
    # A human guard on a write takes priority over the visual shortcut.
    for i, row in api.items():
        method, path = row["operation"].split(" ", 1)
        if method != "POST":
            continue
        guards = set()
        matched = operation_actions(human, row["operation"])
        for a in matched:
            cs = a.get("conditions", [])
            if (
                len(cs) == 1
                and cs[0].get("comparison") == "notEquals"
                and cs[0].get("values") == ["false"]
            ):
                guards.add(cs[0].get("variable", "").partition("@")[2])
        if (
            len(matched) != 1
            or len(guards) != 1
            or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*", next(iter(guards)), re.I)
        ):
            continue
        flag = next(iter(guards))
        gate = (flow[i].get("$defaultOutput") or {}).get("stateId")
        if gate not in flow:
            continue
        success = [
            e["stateId"]
            for e in flow[gate]["$conditionOutputs"]
            if any(c.get("values") == ["success"] for c in e["conditions"])
        ]
        if len(success) != 1:
            continue
        for before in list(incoming[i]):
            if not any(
                r["node"] == origin.get(before)
                and r["rule"] == "response_variant"
                and r["evidence"]["field"] == flag
                for r in rules
            ):
                continue
            for edge in flow[before]["$conditionOutputs"]:
                if edge["stateId"] == i and edge["conditions"][0].get("values") == [
                    "false"
                ]:
                    edge["stateId"] = success[0]
                    record(
                        origin[before],
                        "skip_guarded_write",
                        dict(field=flag, skipped=origin[i], target=origin[success[0]]),
                    )
        primary = {
            c["values"][0]
            for before in incoming[i]
            for e in flow[before]["$conditionOutputs"]
            if e["stateId"] == i
            for c in e["conditions"]
            if c.get("source") == "input"
            and len(c["values"]) == 1
            and norm(c["values"][0]).startswith(("aceitar", "accept"))
        }
        if len(primary) != 1:
            continue
        choice = next(iter(primary))
        for j, state in flow.items():
            if (
                state.get("$title", "").split(" · ")[0] != choice
                or (state.get("$defaultOutput") or {}).get("stateId") != success[0]
            ):
                continue
            if not incoming[j] or not all(
                any(
                    e["stateId"] == j
                    and any(
                        c.get("values") == [choice] and c.get("source") == "input"
                        for c in e["conditions"]
                    )
                    for e in flow[parent]["$conditionOutputs"]
                )
                for parent in incoming[j]
            ):
                continue
            if not any(
                choice in c.get("values", [])
                for h in human.values()
                for e in links(h)
                for c in e.get("conditions", [])
            ):
                continue
            state["$contentActions"] = []
            state["$defaultOutput"]["stateId"] = i
            proof["issues"] = [
                x
                for x in proof["issues"]
                if x["node"] != origin[j] or "Entrada inferida" not in x["reason"]
            ]
            record(origin[j], "explicit_confirmation", dict(target=origin[i]))
    for i, s in flow.items():
        k = origin.get(i)
        if not k:
            continue
        label = norm(s["$title"].split(" · ")[0])
        edges = s["$conditionOutputs"]
        if not edges and waits(s):
            next_id = (s.get("$defaultOutput") or {}).get("stateId")
            row = api.get(next_id)
            field = captured.get(next_id)
            if row and field:
                assign(s, field, "{{input.content}}", True)
                record(k, "request_input", dict(target=row["node"], field=field))
        if len(edges) != 2 or not all(
            len(e["conditions"]) == 1
            and e["conditions"][0].get("variable", "").startswith("route")
            for e in edges
        ):
            continue
        by = {norm(e["conditions"][0]["values"][0]): e for e in edges}
        if set(by) != {"sim", "nao"}:
            continue
        yes, no = by["sim"], by["nao"]
        if (
            "telefone disponivel no canal" in label
            and codes
            and yes["stateId"] in api
            and yes["stateId"] in phone_targets
        ):
            yes["conditions"] = [condition("contact.phoneNumber", None, "exists")]
            no["conditions"] = [condition("contact.phoneNumber", None, "notExists")]
            contexts.append(dict(without_phone=True))
            record(k, "channel_phone", dict(property="contact.phoneNumber"))
            for parent in incoming[i]:
                if not any(
                    r["node"] == origin.get(parent) and r["rule"] == "phone_shape"
                    for r in rules
                ):
                    continue
                # Only update a contact after a validated input, never on the invalid edge.
                if any(
                    a.get("type") == "MergeContact"
                    and a.get("settings", {}).get("phoneNumber")
                    for h in human.values()
                    for a in actions(h)
                ):
                    st = flow[parent]
                    valid = next(
                        e for e in st["$conditionOutputs"] if e["stateId"] == i
                    )
                    add(
                        st,
                        "MergeContact",
                        dict(phoneNumber="{{phoneNumber}}", extras={}),
                    )
                    st["$enteringCustomActions"][-1]["conditions"] = valid["conditions"]
        pair = array_field(label, api)
        if pair:
            producer, field = pair
            outs = [
                x for x in api[producer]["outputs"] if x.lower().endswith(field.lower())
            ]
            if len(outs) == 1:
                var = "single" + digest(k)[:12]
                script(
                    s,
                    var,
                    outs,
                    'function run(v){try{var x=typeof v==="string"?JSON.parse(v):v;return Array.isArray(x)&&x.length?String(x.length===1):"missing"}catch(e){return "missing"}}',
                )
                yes["conditions"] = [condition(var, "true")]
                no["conditions"] = [condition(var, "false")]
                record(k, "array_size", dict(field=field))
    # Bind menu continuations and input capture only when there is a unique successor.
    from .builder import _input

    for i, s in flow.items():
        k = origin.get(i)
        if not k:
            continue
        j = (s.get("$defaultOutput") or {}).get("stateId")
        if j not in flow or len(incoming[j]) != 1:
            continue
        nxt = flow[j]
        dst = origin.get(j)
        options = proof["intent"][k]["options"]
        if options and not s["$conditionOutputs"] and not nxt["$conditionOutputs"]:
            if (
                len(options) == 1
                and not waits(s)
                and proof["intent"].get(dst, {}).get("kind") == "menu"
            ):
                from .delivery import target

                s["$contentActions"].append(_input(i, "open"))
                s["$conditionOutputs"] = [
                    dict(
                        target(j),
                        conditions=[
                            dict(source="input", comparison="equals", values=options)
                        ],
                        **{"$id": _uid(i, "open", "edge"), "$connId": "con_1"},
                    )
                ]
                s["$defaultOutput"] = target("fallback")
                record(k, "open_menu", dict(target=dst))
            elif waits(nxt) and proof["intent"].get(dst, {}).get("kind") == "input":
                variable = "answer" + digest(k)[:12]
                assign(nxt, variable, "{{input.content}}", True)
                record(k, "capture_response", dict(variable=variable))
            else:
                continue
            proof["issues"] = [
                r
                for r in proof["issues"]
                if not (r["node"] == k and r["reason"].startswith("Opções sem saída"))
            ]
        title = norm(found[k].get("characters", ""))
        if "cnpj" in title and waits(nxt) and not options:
            following = (nxt.get("$defaultOutput") or {}).get("stateId")
            if following not in flow or len(incoming[following]) != 1:
                continue
            decision = flow[following]
            edges = decision["$conditionOutputs"]
            if "formato valido" not in norm(decision["$title"]) or len(edges) != 2:
                continue
            if not any(
                "cnpj" in str(a["settings"].get("outputVariable", "")).lower()
                and "charCodeAt" in str(a["settings"].get("source"))
                and "% 11" in str(a["settings"].get("source"))
                for st in human.values()
                for a in actions(st)
                if a.get("type") == "ExecuteScript"
            ):
                continue
            if not all(
                c.get("variable", "").startswith("route")
                for e in edges
                for c in e["conditions"]
            ):
                continue
            by = {norm(e["conditions"][0]["values"][0]): e for e in edges}
            if set(by) != {"sim", "nao"}:
                continue
            script(decision, "cnpj", ["input.content"], CNPJ)
            by["sim"]["conditions"] = [condition("cnpj", None, "exists")]
            by["nao"]["conditions"] = [condition("cnpj", None, "notExists")]
            record(origin[following], "cnpj_check", dict(prompt=k))
    # Track only structural milestone ids. Never include a contact, message or payload.
    if any(a["type"] == "TrackEvent" for h in human.values() for a in actions(h)):
        for i, s in flow.items():
            profile = proof["intent"].get(origin.get(i), {})
            if profile.get("kind") in ("start", "end", "menu", "api", "desk"):
                add(
                    s,
                    "TrackEvent",
                    dict(category="Journey." + profile["kind"], action=origin[i]),
                )
    from .contracts import sections

    doc_text = ref.get("data", "")
    statuses = defaultdict(set)
    if isinstance(doc_text, str):
        for method, path, line, lines in sections(doc_text):
            key = (method + " " + path, line)
            for ln in lines:
                pair = re.match(r"^([45]\d\d)\s+([a-z][a-z0-9_]{1,64})\b", ln)
                if pair:
                    statuses[key].add((pair[1], pair[2]))
    for i, s in flow.items():
        k = origin.get(i)
        if not k:
            continue
        edges = s["$conditionOutputs"]
        if not edges or not all(
            len(e["conditions"]) == 1
            and re.fullmatch(
                "route[a-f0-9]{14}", e["conditions"][0].get("variable", "")
            )
            for e in edges
        ):
            continue
        row = nearest(i)
        if not row:
            continue
        cfg = next(x["settings"] for x in row["actions"] if x["type"] == "ProcessHttp")
        source = cfg["responseStatusVariable"]
        body = cfg["responseBodyVariable"]
        known = statuses[row["operation"], row["contract"].get("line")]
        labels = [e["conditions"][0]["values"][0].split() for e in edges]
        if all(len(pair) == 2 and tuple(pair) in known for pair in labels):
            statusvar = "reason" + digest(k)[:12]
            script(
                s,
                statusvar,
                [body],
                'function run(v){try{var x=typeof v==="string"?JSON.parse(v):v;return String(x.status||"");}catch(e){return "";}}',
            )
            for e, (code, value) in zip(edges, labels):
                e["conditions"] = [condition(source, code), condition(statusvar, value)]
            record(k, "documented_errors", dict(source=row["node"], labels=labels))
        elif (
            "erro transitorio" in norm(s["$title"])
            and len({e["stateId"] for e in edges}) == 1
        ):
            identical = edges[0]["stateId"]
            if any(key == row["operation"] for key, _ in statuses):
                s["$conditionOutputs"] = []
                s["$defaultOutput"] = {
                    "stateId": identical,
                    "typeOfStateId": "state",
                    "$invalid": False,
                }
                record(k, "converging_routes", dict(target=origin.get(identical)))
    for i, row in api.items():
        key = (row["operation"], row["contract"].get("line"))
        row["test_statuses"] = sorted(statuses[key])
    # Track the observed origin of a retry, without assuming a previous session.
    # A marker is set only by an explicit HTTP edge leading back into the graph.
    for i, s in flow.items():
        k = origin.get(i)
        if not k:
            continue
        label = norm(found.get(k, {}).get("characters", ""))
        edges = s["$conditionOutputs"]
        if len(edges) != 2 or not all(
            len(e["conditions"]) == 1
            and re.fullmatch(
                "route[a-f0-9]{14}", e["conditions"][0].get("variable", "")
            )
            for e in edges
        ):
            continue
        by = {norm(e["conditions"][0]["values"][0]): e for e in edges}
        if set(by) != {"sim", "nao"}:
            continue
        yes, no = by["sim"], by["nao"]
        if "origem" in label and "token expirado" in label and ("401" in label or "origem do usuario" in label):
            sources = []
            for j, st in flow.items():
                row = nearest(j)
                if not row:
                    continue
                for edge in st["$conditionOutputs"]:
                    if not any(
                        re.fullmatch(r"401\s*[-—]", str(v).strip())
                        for c in edge["conditions"]
                        for v in c.get("values", [])
                    ):
                        continue
                    if "401" not in row["contract"]["responses"]:
                        continue
                    src = next(
                        a["settings"]["responseStatusVariable"]
                        for a in row["actions"]
                        if a["type"] == "ProcessHttp"
                    )
                    sources.append((j, src, edge["stateId"]))
            if len(sources) != 1:
                continue
            j, src, target = sources[0]
            if not any(
                any(
                    c.get("variable") == a["settings"].get("variable")
                    and c.get("comparison") == "exists"
                    for state in human.values()
                    for edge in links(state)
                    for c in edge.get("conditions", [])
                )
                for h in human.values()
                for a in actions(h)
                if a.get("type") == "SetVariable"
                and a.get("settings", {}).get("value") == "{{state.previous.id}}"
                and a["settings"].get("variable")
            ):
                continue
            marker = "origin" + digest(k)[:12]
            assign(flow["onboarding"], marker, "false")
            assign(flow[j], marker, "true", True)
            flow[j]["$leavingCustomActions"][-1]["conditions"] = [condition(src, "401")]
            yes["conditions"] = [condition(marker, "true")]
            no["conditions"] = [condition(marker, "false")]
            assign(flow[yes["stateId"]], marker, "false")
            record(
                k,
                "session_http_origin",
                dict(source=origin[j], status=401, target=origin.get(target)),
            )
        if (
            "smalltalk" in label
            and "input inicial" in label
            and waits(flow["onboarding"])
        ):
            examples = sorted(
                set(re.findall(r'[“"]([^”"\n]{1,40})[”"]', found[k]["characters"]))
            )
            if not examples or not all(re.fullmatch(r"[\w ]+", v) for v in examples):
                continue
            initial = "initial" + digest(k)[:12]
            assign(flow["onboarding"], initial, "{{input.content}}", True)
            # Preserve the unknown route for anything outside the literal examples.
            yes["conditions"] = [condition(initial, examples[0])]
            yes["conditions"][0]["values"] = examples
            s["$conditionOutputs"] = [yes, no]
            from .repair import vocabulary
            words = vocabulary(human, examples)
            if words:
                output = "greeting" + digest(k)[:12]
                script(s,output,[initial],
                    'function run(v){var t=String(v||"").toLowerCase().normalize("NFD").replace(/[\\u0300-\\u036f]/g,"").replace(/[!?.,]+$/,"").trim();return '+
                    json.dumps(words)+'.indexOf(t)>=0;}')
                yes["conditions"]=[condition(output,"true")]
                no["conditions"]=[condition(output,"false")]
                record(k,"reference_lexicon",dict(terms=len(words),sha256=digest(words),examples=examples))
                contexts.extend([dict(initial_input=e) for e in examples])
                continue
            for example in examples[:1]:
                contexts.append(dict(initial_input=example))
            record(k, "literal_examples", dict(examples=examples, partial=True))
    # A section heading is executable through its following prompt and capture.
    # Ticket, timer, notification and agent components are not headings.
    for item in list(proof["setup"]):
        if item["kind"] != "action":
            continue
        k = item["node"]
        i = by_node.get(k)
        if i not in flow:
            continue
        st = flow[i]
        if st["$conditionOutputs"] or waits(st):
            continue
        j = (st.get("$defaultOutput") or {}).get("stateId")
        if j not in flow or not any(
            a.get("type") == "SendMessage" for a in actions(flow[j])
        ):
            continue
        node = found[k]
        label = norm(node.get("characters", ""))
        name = norm(node.get("name", ""))
        dest = origin.get(j)
        menu = proof["intent"].get(dest, {}).get("kind") == "menu"
        after = (flow[j].get("$defaultOutput") or {}).get("stateId")
        capture = after in flow and waits(flow[after])
        if name == "menu" and label == "menu" and menu:
            pass
        elif (
            name == "template"
            and re.match(r"^[0-9]+[.][0-9]+[.][0-9]+\s", node.get("characters", ""))
            and (menu or capture)
        ):
            pass
        elif (
            label
            and re.search(r"\bcoleta (tel|telefone|cpf|cnpj)\b", label)
            and capture
        ):
            if not any(
                field in label and field in norm(" ".join(messages(flow[j])))
                for field in ("cpf", "cnpj", "celular", "telefone", "tel")
            ):
                continue
        else:
            continue
        proof["setup"].remove(item)
        record(
            k,
            "section_prompt",
            dict(prompt=dest, capture=origin.get(after) if capture else None),
        )
    from .repair import external_settings
    external_settings(doc, proof)
    proof["mock_plan"] = mocks_for(flow, api)
    proof["sha256"] = digest(doc)


def mocks_for(flow, api):
    """Generate bounded provider responses only. Never stub script or choice values."""
    from .runtime4 import sample

    defaults = {}
    alternatives = []
    for i, row in api.items():
        for j, act in enumerate(flow[i]["$enteringCustomActions"]):
            if act["type"] != "ProcessHttp":
                continue
            key = f"{i}:enter:{j}"
            contract = row["contract"]
            for status, schema in contract["responses"].items():
                spec = contract.get("variants", {}).get(status)
                for case in (list(spec["cases"]) if spec else [None]):
                    body = {
                        k: sample(v)
                        for k, v in schema.items()
                        if v.get("required") or spec and k in spec["cases"][case]
                    }
                    if spec:
                        body[spec["field"]] = {"true": True, "false": False}.get(
                            case, case
                        )
                    m = dict(status=status, body=body)
                    if status.startswith("2") and key not in defaults:
                        defaults[key] = m
                    else:
                        alternatives.append((key, m))
            for status, value in row["test_statuses"]:
                alternatives.append((key, dict(status=status, body=dict(status=value))))
            alternatives.append((key, dict(status="timeout", body={})))
    return defaults, alternatives


def group_issues(failures, found):
    """Deduplicate escalation by owner task. Every original finding remains indexed."""
    groups = defaultdict(list)
    for n, failure in enumerate(failures):
        key, _, reason = failure.partition(" · ")
        node = found.get(key, {})
        text = norm(
            node.get("characters", "") + " " + node.get("name", "") + " " + reason
        )
        if "Execução interrompida" in reason or "Jornada incompleta" in reason:
            category = "Testar jornadas após corrigir as causas abaixo"
        elif "recurso externo" in norm(reason):
            category = "Configurar origens e autenticação das integrações"
        elif "Variável sem" in reason:
            category = "Completar o mapeamento de dados e campos de resposta"
        elif re.search(
            r"\b(ia|intencao|agente|agent|conhecimento|smalltalks|fuzzy)\b", text
        ):
            category = "Vincular agentes, intenções e base de conhecimento"
        elif re.search(
            r"\b(ticket|fila|atendente|atendimento|encerrado|inatividade)\b", text
        ):
            category = "Confirmar eventos de fila, transferência e encerramento"
        elif re.search(r"\b(api|http|status|erro|retorno)\b", text):
            category = "Revisar resultados e política de erros das integrações"
        elif re.search(
            r"\b(tentativa|tentativas|contagem|telefone|cnpj|otp|autenticacao)\b", text
        ):
            category = "Confirmar validação, repetição e limites de autenticação"
        elif re.search(r"\b(entrada|opcoes|mensagem|componente|texto|menu)\b", text):
            category = "Revisar componentes ambíguos e mensagens sem conteúdo"
        elif re.search(
            r"\b(pesquisa|pesquisas|nota|avaliacao|canal|beneficio)\b", text
        ):
            category = "Confirmar coleta e persistência da pesquisa"
        else:
            category = "Validar redirecionamentos, contexto e saídas"
        groups[category].append(n)
    return dict(groups)


CNPJ = r"""function run(raw){
 var v=String(raw||"").toUpperCase().replace(/[^0-9A-Z]/g,"");
 if(!/^[0-9A-Z]{12}[0-9]{2}$/.test(v)||/^(.)\1+$/.test(v))return "";
 for(var n=12;n<=13;n++){
 var total=0;
 for(var j=0;j<n;j++)total+=(v.charCodeAt(j)-48)*(2+(n-1-j)%8);
 var mod=total%11;
 if(Number(v.charAt(n))!==(mod<2?0:11-mod))return "";
 }
 return v;
}"""
