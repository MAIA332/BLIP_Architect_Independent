"""Portable specialist checks. No file access, evaluation of input code or network."""

import re
import json
from collections import Counter
from urllib.parse import parse_qsl
from .builder import _flow, AnalysisError
from .patterns import build_menu, whole_inputs
from .graph import check, digest, links, page, compare

PHASES = ("$enteringCustomActions", "$leavingCustomActions", "$localCustomActions")
SCRIPT = ("ExecuteScript", "ExecuteScriptV2")
CAMEL = re.compile("[a-z][a-zA-Z0-9]{0,79}")
IDENT = re.compile("[A-Za-z_][A-Za-z0-9_]*")
BINDING = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_.]*)")


def actions(s):
    for field in PHASES:
        for i, a in enumerate(s.get(field, [])):
            yield field, i, a


def wa(payload):
    """Inspect rendered WhatsApp lists, reply buttons or Lime immediate selections."""
    issues = []

    def require(good, code):
        if not good:
            issues.append(code)

    def text(v, n, code):
        require(
            isinstance(v, str)
            and bool(v.strip())
            and len(v) <= n
            and len(v) + sum(ord(ch) > 65535 for ch in v) <= n,
            code,
        )

    obj = payload.get("messageDynamic", payload)
    if "options" in obj:
        buttons = obj["options"]
        text(obj.get("text"), 1024, "BODY")
        titles = [r.get("text") for r in buttons]
        for r in buttons:
            if r.get("previewText") is not None:
                text(r["previewText"], 20, "PREVIEW")
        ids = None
    else:
        msg = obj.get("interactive", obj)
        text(msg.get("body", {}).get("text"), 1024, "BODY")
        act = msg.get("action", {})
        if msg.get("type") == "list":
            text(act.get("button"), 20, "LIST_BUTTON")
            sections = act.get("sections", [])
            require(1 <= len(sections) <= 10, "SECTIONS")
            rows = []
            for sec in sections:
                if len(sections) > 1 or "title" in sec:
                    text(sec.get("title"), 24, "SECTION_TITLE")
                require(bool(sec.get("rows")), "EMPTY_SECTION")
                rows.extend(sec.get("rows", []))
            require(1 <= len(rows) <= 10, "ROW_COUNT")
            for r in rows:
                text(r.get("title"), 24, "ROW_TITLE")
                text(r.get("id"), 200, "ROW_ID")
                if "description" in r:
                    text(r["description"], 72, "DESCRIPTION")
            require(len({r.get("id") for r in rows}) == len(rows), "DUPLICATE_ID")
            return sorted(set(issues))
        check(msg.get("type") == "button", "WA_FORMAT")
        buttons = act.get("buttons", [])
        titles = [x.get("reply", {}).get("title") for x in buttons]
        ids = [x.get("reply", {}).get("id") for x in buttons]
        for x in buttons:
            require(x.get("type") == "reply", "REPLY_TYPE")
    require(1 <= len(titles) <= 3, "BUTTON_COUNT")
    for t in titles:
        text(t, 20, "BUTTON_TITLE")
    require(len(set(titles)) == len(titles), "DUPLICATE_TITLE")
    if ids is not None:
        for x in ids:
            text(x, 256, "BUTTON_ID")
            require(isinstance(x, str) and x == x.strip(), "BUTTON_ID")
        require(len(set(ids)) == len(ids), "DUPLICATE_ID")
    return sorted(set(issues))


def channel(doc, args):
    payload = args.get("payload", doc)
    issues = wa(payload)
    if "expected" in args and digest(args["expected"]) != digest(payload):
        issues.append("FIGMA_MISMATCH")
    return dict(ok=not issues, errors=issues, sha256=digest(payload), live=False)


def profile(doc, args):
    """Search structural patterns without exposing payloads, JS or credential values."""
    flow = _flow(doc)
    rows = []
    for sid, state in sorted(flow.items()):
        writes = set()
        reads = set()
        kinds = []
        api = []
        handoffs = []
        for ph, i, a in actions(state):
            z = a.get("settings", {})
            kinds.append(a.get("type"))
            for key in (
                "outputVariable",
                "responseStatusVariable",
                "responseBodyVariable",
                "variable",
            ):
                if z.get(key):
                    writes.add(z[key])
            reads.update(z.get("inputVariables", []))
            if a.get("type") == "ProcessHttp":
                api.append(
                    {
                        "method": z.get("method"),
                        "route_hash": digest(z.get("uri", "").split("?")[0]),
                        "phase": ph,
                        "index": i,
                    }
                )
            if a.get("type") == "ForwardToAgent":
                handoffs.extend(h["name"] for h in z.get("handoffs", []))
        reads.update(BINDING.findall(json.dumps(state, ensure_ascii=False)))
        for edge in links(state):
            reads.update(
                c["variable"].split("@")[0]
                for c in edge.get("conditions", [])
                if c.get("variable")
            )
        kinds.extend(
            c["action"]["type"] for c in state["$contentActions"] if "action" in c
        )
        if args.get("variable") and args["variable"] not in reads | writes:
            continue
        if args.get("action") and args["action"] not in kinds:
            continue
        if args.get("state") and sid != args["state"]:
            continue

        def names(values):
            return sorted(
                x
                for x in values
                if isinstance(x, str)
                and re.fullmatch("[A-Za-z_][A-Za-z0-9_.-]{0,95}", x)
            )

        rows.append(
            dict(
                id=sid,
                sha256=digest(state),
                reads=names(reads),
                writes=names(writes),
                actions=dict(Counter(kinds)),
                http=api,
                scripts=[
                    dict(
                        phase=p, index=i, sha256=digest(a["settings"].get("source", ""))
                    )
                    for p, i, a in actions(state)
                    if a.get("type") in SCRIPT
                ],
                handoffs=names(handoffs),
                dynamic=sum(
                    str(e.get("stateId")).startswith("{{") for e in links(state)
                ),
            )
        )
    meta = page(rows, args)
    start = meta["offset"]
    return dict(ok=True, sha256=digest(doc), patterns=rows[start : start + 40], **meta)


def renewal(z):
    uri = z.get("uri", "")
    path, _, q = uri.partition("?")
    pairs = parse_qsl(q, keep_blank_values=True)
    headers = {k.lower(): v for k, v in z.get("headers", {}).items()}
    return (
        z.get("method") == "GET"
        and path == "{{config.apiURL}}/api/v1/blip/renewals"
        and sorted(k for k, v in pairs) == ["endDate", "startDate"]
        and all(re.fullmatch(r"\{\{[a-zA-Z][a-zA-Z0-9.@]*\}\}", v) for k, v in pairs)
        and len(set(v for _, v in pairs)) == 2
        and not z.get("body")
        and headers.get("x-api-key") == "{{config.ApiKey}}"
        and headers.get("authorization") == "Bearer {{accessToken}}"
        and z.get("responseStatusVariable")
        and z.get("responseBodyVariable")
    )


def silent_cycles(flow):
    # Only unconditional default paths, without input, agents or redirections.
    graph = {}
    for key, state in flow.items():
        if (
            state.get("$conditionOutputs")
            or any(
                "input" in c and not c["input"].get("bypass")
                for c in state.get("$contentActions", [])
            )
            or any(
                a.get("type") in ("ForwardToAgent", "Redirect")
                for _, _, a in actions(state)
            )
        ):
            continue
        target = (state.get("$defaultOutput") or {}).get("stateId")
        if target in flow:
            graph[key] = target
    done = set()
    for key in graph:
        seen = {}
        while key in graph and key not in done:
            if key in seen:
                yield list(seen)[seen[key] :]
                break
            seen[key] = len(seen)
            key = graph[key]
        done.update(seen)


def findings(doc, base=None, strict=False, alper=False):
    flow = _flow(doc)
    old = _flow(base) if base else {}
    issues = []

    def flag(code, path, severity="error"):
        issues.append(dict(state=sid, path=path, code=code, severity=severity))

    for sid, s in flow.items():
        before = old.get(sid, {})
        if before == s:
            continue
        prior = {a["$id"]: a for _, _, a in actions(before) if a.get("$id")}
        if s.get("id", sid) != sid:
            flag("STATE_ID", "id")
        if s.get("$invalid"):
            flag("BUILDER_INVALID", "$invalid")
        ids = set()
        edges = list(links(s))
        for j, e in enumerate(edges):
            dest = e.get("stateId", "")
            path = "edge/" + str(j)
            if str(dest).startswith("{{"):
                flag("DYNAMIC_TARGET", path, "review")
            elif dest not in flow:
                flag("MISSING_TARGET", path)
        names = set()
        for e in edges:
            for c in e.get("conditions", []):
                if c.get("variable") == "input.content@content.value.name":
                    names.update(c.get("values", []))
        for ph, i, a in actions(s):
            path = ph + "/" + str(i)
            z = a.get("settings", {})
            kind = a.get("type")
            if a.get("$id"):
                if a["$id"] in ids:
                    flag("DUPLICATE_ACTION", path)
                ids.add(a["$id"])
            prev = prior.get(a.get("$id"), {})
            if a == prev and kind != "ForwardToAgent":
                continue
            if kind in SCRIPT:
                if any("@" in str(x) for x in z.get("inputVariables", [])):
                    flag("SCRIPT_INPUT_PROPERTY", path)
                out = z.get("outputVariable")
                if out and not CAMEL.fullmatch(out):
                    if "_" in out or (
                        strict
                        and base is not None
                        and out != prev.get("settings", {}).get("outputVariable")
                    ):
                        flag("SCRIPT_OUTPUT_CAMEL", path)
                    else:
                        flag("LEGACY_NAME", path, "review")
                if kind == "ExecuteScript" and re.search(
                    r"\b(?:let|const)\s+\w|=>|\.includes\(", z.get("source", "")
                ):
                    flag("CHECK_ES5", path, "review")
            elif kind == "ProcessHttp":
                if "/blip/renewals" in z.get("uri", "") and alper and not renewal(z):
                    flag("RENEWALS_CONTRACT", path)
                for key, v in z.get("headers", {}).items():
                    if key.lower() in (
                        "authorization",
                        "x-api-key",
                    ) and not re.fullmatch(
                        r"(?:Bearer |Key |Basic )?\{\{[\w.@-]+\}\}", str(v)
                    ):
                        flag("CREDENTIAL_REVIEW", path, "error" if strict else "review")
            elif kind == "ForwardToAgent":
                declared = [h["name"] for h in z.get("handoffs", [])]
                if len(set(declared)) != len(declared):
                    flag("DUPLICATE_HANDOFF", path)
                if set(declared) - names:
                    flag("HANDOFF_MISSING_EDGE", path, "error" if strict else "review")
                if names - set(declared):
                    flag("UNDECLARED_HANDOFF", path, "review")
        content = set()
        for i, c in enumerate(s["$contentActions"]):
            path = "$contentActions/" + str(i)
            a = c.get("action", {})
            z = a.get("settings", {})
            v = z.get("content")
            if a.get("$id"):
                content.add(a["$id"])
            mirror = a.get("$cardContent", {}).get("document", {})
            if "content" in mirror and "content" in z and mirror["content"] != v:
                flag("CARD_MIRROR", path, "error" if strict else "review")
            if a.get("type") == "SendRawMessage":
                v = z.get("rawContent")
                if (
                    isinstance(v, str)
                    and v.strip().startswith("{")
                    and not v.strip().startswith("{{")
                ):
                    try:
                        v = json.loads(v)
                    except ValueError:
                        flag("RAW_REVIEW", path, "review")
                if isinstance(v, str) and "{{" in v:
                    flag("RENDER_REQUIRED", path, "review")
            if isinstance(v, dict) and (
                "interactive" in v or ("options" in v and v.get("scope") == "immediate")
            ):
                if "{{" in json.dumps(v):
                    flag("RENDER_REQUIRED", path, "review")
                    continue
                for issue in wa(v):
                    flag("WA_" + issue, path, "error" if strict else "review")
        for j, e in enumerate(edges):
            if e.get("$contentId") and e["$contentId"] not in content:
                flag("CONTENT_LINK", str(j), "review")
    for cycle in silent_cycles(flow):
        if any(old.get(k) != flow[k] for k in cycle):
            sid = cycle[0]
            flag("DEFAULT_CYCLE", "$defaultOutput", "review")
    return issues


def review(doc, args):
    from .portable import validate_layout

    base = doc if "_server_comparison" in args else None
    candidate = args.get("_server_comparison", doc)
    report = validate_layout(candidate, include_specialist=False)
    profile_name = args.get("profile", "default")
    check(profile_name in ("alper", "default", "strict", "alper-renovacao-hml"), "PROFILE_INVALID")
    issues = findings(
        candidate, base, profile_name != "default", profile_name in ("alper", "alper-renovacao-hml")
    )
    result = {}
    if base:
        result = compare(base, candidate, args)
        a, b = _flow(base), _flow(candidate)
        changed = {sid for sid in a.keys() | b.keys() if a.get(sid) != b.get(sid)}
        result.update(
            added=len(b.keys() - a.keys()),
            removed=len(a.keys() - b.keys()),
            unchanged=len(a.keys() - changed),
            base_sha256=digest(base),
        )
        if result["metadata_changed"]:
            issues.append(dict(code="TOP_LEVEL_CHANGE", severity="error"))
        for state in a.keys() & b.keys():
            if bool(a[state].get("root")) != bool(b[state].get("root")):
                issues.append(dict(state=state, code="ROOT_CHANGE", severity="error"))
        if a.keys() - b.keys():
            issues.append(dict(code="STATE_REMOVED", severity="error"))
        if "allowedStates" in args and changed - set(args["allowedStates"]):
            issues.append(dict(code="SCOPE_EXCEEDED", severity="error"))
    if profile_name == "alper-renovacao-hml":
        check(base is not None, "COMPARISON_REQUIRED")
        from .alper import evaluate
        matrix = evaluate(base, candidate)
        result["renewals"] = matrix
        for row in matrix["checks"]:
            if not row["passed"]:
                issues.append(dict(state=row["state"], code=row["id"], severity="error"))
    counts = Counter(x["code"] for x in issues)
    total = sum(x["severity"] == "error" for x in issues) + report["error_count"]
    offset = args.get("findingOffset", 0)
    check(type(offset) == int and offset >= 0, "OFFSET_INVALID")
    result.update(
        ok=not total,
        blocked=bool(total),
        error_count=total,
        validation_errors=report["errors"][:40],
        findings=issues[offset : offset + 40],
        finding_count=len(issues),
        counts=dict(counts),
        sha256=digest(candidate),
        live=False,
    )
    return result


def rename(flow, sid, op, allowed):
    old, new = op["from"], op["to"]
    check(
        IDENT.fullmatch(old) and CAMEL.fullmatch(new) and old != new, "RENAME_INVALID"
    )
    pattern = re.compile(r"(?<![\w$])" + re.escape(old) + r"(?![\w$])")
    # References in script source and opaque fields require manual review.
    exact = {
        "outputVariable",
        "inputVariables",
        "variable",
        "responseStatusVariable",
        "responseBodyVariable",
    }
    bind = re.compile(r"(\{\{\s*)" + re.escape(old) + r"(?=[@.\s}])")

    def walk(x, key=""):
        nonlocal count
        if isinstance(x, list):
            return [walk(v, key) for v in x]
        if isinstance(x, dict):
            return {k: walk(v, k) for k, v in x.items()}
        if not isinstance(x, str) or not pattern.search(x):
            return x
        if key in exact and x.split("@")[0] == old:
            y = new + x[len(old) :]
        elif key == "$title":
            y = pattern.sub(new, x)
        else:
            y = bind.sub(lambda m: m[1] + new, x)
        check(not pattern.search(y), "RENAME_AMBIGUOUS_REFERENCE")
        count += len(pattern.findall(x))
        return y

    producers = [
        key
        for key, s in flow.items()
        for _, _, a in actions(s)
        if a.get("settings", {}).get("outputVariable") == old
    ]
    check(producers == [sid], "RENAME_PRODUCER_CONFLICT")
    count = 0
    for key, s in list(flow.items()):
        for _, _, a in actions(s):
            z = a.get("settings", {})
            check(
                new
                not in [
                    z.get(k)
                    for k in (
                        "variable",
                        "outputVariable",
                        "responseStatusVariable",
                        "responseBodyVariable",
                    )
                ],
                "RENAME_COLLISION",
            )
        raw = json.dumps(s, ensure_ascii=False)
        if pattern.search(raw):
            check(key in allowed, "RENAME_OUTSIDE_SCOPE")
            flow[key] = walk(s)
    check(count == op["expectedReferences"], "RENAME_REFERENCE_COUNT")
    check(not pattern.search(json.dumps(flow, ensure_ascii=False)), "RENAME_REMAINDER")


def apply_plan(doc, args):
    from copy import deepcopy
    from uuid import uuid5, NAMESPACE_URL
    from .portable import validate_layout

    expected = args.get("baseSha256")
    actual = digest(doc)
    check(
        expected == actual or (args.get("resultSha256") == actual and expected),
        "BASE_CONFLICT",
    )
    ops = args.get("operations")
    allowed = args.get("allowedStates")
    check(
        isinstance(ops, list)
        and 0 < len(ops) <= 80
        and isinstance(allowed, list)
        and 0 < len(allowed) <= 200,
        "PLAN_INVALID",
    )
    allowed = set(allowed)
    if expected != actual:
        check(validate_layout(doc)["ok"], "PLAN_INVALID_RESULT")
        return dict(
            ok=True,
            sha256=actual,
            changed=[],
            replay=True,
            published=False,
            document=doc,
        )
    out = deepcopy(doc)
    flow = _flow(out)

    def uid(key):
        return str(uuid5(NAMESPACE_URL, actual + "/" + key))

    for i, op in enumerate(ops):
        sid = op["stateId"]
        kind = op["operation"]
        check(sid in allowed, "SCOPE_EXCEEDED")
        if kind == "clone":
            check(
                sid not in flow
                and re.fullmatch("[a-zA-Z0-9_-]{1,100}", sid)
                and op["source"] in flow,
                "CLONE_INVALID",
            )
            src = op["source"]
            s = deepcopy(flow[src])
            check(
                not s.get("root")
                and not src.startswith("ai-agent:")
                and not s.get("$localCustomActions"),
                "CLONE_UNSUPPORTED",
            )
            s.update(
                {
                    "id": sid,
                    "$title": op["title"],
                    "root": False,
                    "$position": op["position"],
                }
            )
            ids = {}

            def rekey(x, editor=False):
                if isinstance(x, list):
                    for item in x:
                        rekey(item, editor)
                if isinstance(x, dict):
                    x.pop("$$hashKey", None)
                    for k, v in list(x.items()):
                        if k in ("$id", "$contentId", "$connId") or (
                            editor and k == "id" and isinstance(v, str)
                        ):
                            x[k] = ids.setdefault(v, uid(sid + "/" + str(v)))
                        elif k == "stateId" and v == src:
                            x[k] = sid
                        elif k not in ("content", "rawContent", "body", "source"):
                            rekey(
                                v,
                                k == "document"
                                or (k == "settings" and x.get("type") == "SendMessage"),
                            )

            rekey(s)
            flow[sid] = s
            continue
        check(sid in flow, "STATE_MISSING")
        s = flow[sid]
        if kind == "renameScriptOutput":
            check(
                not re.search(
                    r"(?<!\w)" + re.escape(op["from"]) + r"(?!\w)",
                    json.dumps(out.get("globalActions", {})),
                ),
                "RENAME_GLOBAL_REFERENCE",
            )
            rename(flow, sid, op, allowed)
        elif kind == "wholeInputs":
            whole_inputs(s, op)
        elif kind == "replaceField":
            field = op["field"]
            check(
                field
                in PHASES[:2]
                + (
                    "$contentActions",
                    "$conditionOutputs",
                    "$defaultOutput",
                    "$inputSuggestions",
                    "$title",
                    "$position",
                ),
                "FIELD_FORBIDDEN",
            )
            check(digest(s.get(field)) == op["beforeSha256"], "FIELD_CONFLICT")
            s[field] = deepcopy(op["value"])
        elif kind == "setText":
            idx = op["index"]
            check(
                type(idx) == int and 0 <= idx < len(s["$contentActions"]),
                "CONTENT_INDEX",
            )
            action = s["$contentActions"][idx]["action"]
            z = action["settings"]
            check(
                z.get("type") == "text/plain"
                and z.get("content") == op["before"]
                and isinstance(op["text"], str)
                and 0 < len(op["text"]) <= 4096,
                "TEXT_CONFLICT",
            )
            z["content"] = op["text"]
            if "$cardContent" in action:
                action["$cardContent"]["document"]["content"] = op["text"]
        elif kind == "handoff":
            name = op["name"]
            target = op["target"]
            check(
                target in flow and re.fullmatch("[a-z][a-z0-9_]{0,63}", name),
                "HANDOFF_INVALID",
            )
            agents = [
                a["settings"]
                for _, _, a in actions(s)
                if a.get("type") == "ForwardToAgent"
            ]
            check(len(agents) == 1, "AGENT_REQUIRED")
            agent = agents[0]
            check(name not in [h["name"] for h in agent["handoffs"]], "HANDOFF_EXISTS")
            prompt = next(p for p in agent["prompt"] if p.get("type") == "system")
            agent["handoffs"].append(
                dict(name=name, description=op["description"], parameters={})
            )
            prompt["content"] += "\n" + name + " — " + op["description"]
            s["$conditionOutputs"].insert(
                0,
                {
                    "$id": uid("handoff/" + str(i)),
                    "stateId": target,
                    "typeOfStateId": "state",
                    "$isAgentOutput": True,
                    "$isAgentCustomOutput": True,
                    "$isAgentDefaultOutput": False,
                    "$invalid": False,
                    "conditions": [
                        dict(
                            source="context",
                            comparison="equals",
                            variable="input.content@content." + key,
                            values=[value],
                        )
                        for key, value in [
                            ("type", "application/vnd.iris.aiplatform.handoff+json"),
                            ("value.name", name),
                        ]
                    ],
                },
            )
        else:
            raise AnalysisError("BLIP_PLAN_OPERATION_UNKNOWN")
    report = review(
        doc,
        dict(
            _server_comparison=out,
            profile=args.get("profile", "default"),
            allowedStates=list(allowed),
        ),
    )
    check(report["ok"], "PLAN_VALIDATION_FAILED")
    check(
        not args.get("resultSha256") or args["resultSha256"] == report["sha256"],
        "RESULT_CONFLICT",
    )
    return dict(
        ok=True,
        base_sha256=actual,
        sha256=report["sha256"],
        document=out,
        changed=[k for k in sorted(flow) if _flow(doc).get(k) != flow[k]],
        warnings=report["counts"],
        published=False,
    )


def verify(doc, args):
    """Evidence matrix for contract requirements referencing concrete artifacts."""
    flow = _flow(doc)
    rules = args["requirements"]
    check(isinstance(rules, list) and 0 < len(rules) <= 60, "REQUIREMENTS_INVALID")
    rows = []
    seen = set()
    for r in rules:
        sid = r["stateId"]
        s = flow.get(sid, {})
        kind = r["kind"]
        key = r["id"]
        check(
            re.fullmatch("[A-Za-z0-9_-]{1,60}", key)
            and key not in seen
            and r["source"],
            "REQUIREMENT_ID",
        )
        seen.add(key)
        if kind == "http":

            def matches(z):
                path, _, q = z.get("uri", "").partition("?")
                return (
                    path == r["path"]
                    and z.get("method") == r["method"]
                    and sorted(k for k, v in parse_qsl(q, keep_blank_values=True))
                    == sorted(r.get("query", []))
                    and all(
                        z.get("headers", {}).get(k) == v
                        for k, v in r.get("headers", {}).items()
                    )
                    and ("body" not in r or r["body"] == z.get("body"))
                )

            ok = any(
                matches(a["settings"])
                for _, _, a in actions(s)
                if a["type"] == "ProcessHttp"
            )
        elif kind == "text":
            values = [
                x.get("action", {}).get("settings", {}).get("content")
                for x in s.get("$contentActions", [])
            ]
            ok = any(
                (v.get("text") if isinstance(v, dict) else v) == r["text"]
                for v in values
            )
        elif kind == "route":
            ok = any(
                e["stateId"] == r["target"]
                and ("conditions" not in r or e.get("conditions") == r["conditions"])
                for e in links(s)
            )
        elif kind == "team":
            ok = any(
                a["type"] == "MergeContact"
                and a["settings"].get("extras", {}).get("Team") == r["queue"]
                for _, _, a in actions(s)
            )
        elif kind == "output":
            ok = any(
                a["settings"].get("outputVariable") == r["variable"]
                for _, _, a in actions(s)
            )
        else:
            raise AnalysisError("BLIP_REQUIREMENT_KIND")
        rows.append(
            dict(
                id=key,
                state=sid,
                kind=kind,
                source_hash=digest(r["source"]),
                passed=bool(s and ok),
            )
        )
    return dict(
        ok=all(x["passed"] for x in rows), matrix=rows, sha256=digest(doc), live=False
    )


def suite(doc, args):
    from .journeys import journey

    cases = args["cases"]
    check(isinstance(cases, list) and 0 < len(cases) <= 40, "SUITE_INVALID")
    results = []
    for i, case in enumerate(cases):
        check(
            isinstance(case.get("expected_path"), list)
            and case["expected_path"]
            and "expected_reason" in case,
            "EXPECTATIONS_REQUIRED",
        )
        try:
            item = journey(doc, case)
            results.append(
                dict(
                    index=i,
                    passed=item["ok"],
                    reason=item["reason"],
                    trace=item["trace"],
                )
            )
        except (
            AnalysisError,
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            AttributeError,
            StopIteration,
        ) as exc:
            code = (
                str(exc)
                if isinstance(exc, AnalysisError)
                and re.fullmatch("BLIP_[A-Z0-9_]+", str(exc))
                else "INVALID_FIXTURE"
            )
            results.append(dict(index=i, passed=False, reason=code))
    return dict(
        ok=all(r["passed"] for r in results),
        cases=results,
        passed=sum(r["passed"] for r in results),
        sha256=digest(doc),
        effects_executed=False,
        simulated=True,
    )


OPERATIONS = {
    "specialist/menu": build_menu,
    "specialist/index": profile,
    "specialist/audit": review,
    "specialist/diff": review,
    "specialist/plan": apply_plan,
    "specialist/channel": channel,
    "specialist/verify": verify,
    "specialist/suite": suite,
}
