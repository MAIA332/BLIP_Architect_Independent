"""Static syntax and contract checks, deterministic fixture-driven journeys."""

import re
import json
import regex
import tree_sitter_javascript
from tree_sitter import Language, Parser
from .builder import AnalysisError, _flow, _ALLOWED_COMPARE, _ALLOWED_HTTP_METHODS
from .graph import check, links

JS = Language(tree_sitter_javascript.language())
SCRIPT = {"ExecuteScript", "ExecuteScriptV2", "ExecuteBlipFunction"}
PHASES = {"enter": "$enteringCustomActions", "leave": "$leavingCustomActions"}


def audit(flow, errors, warnings):
    parser = Parser(JS)
    count = 0
    for sid, state in flow.items():
        groups = list(links(state))
        for edge in groups:
            if str(edge.get("stateId", "")).startswith("{{"):
                warnings.append("DYNAMIC_REVIEW:" + sid)
        for phase, field in PHASES.items():
            for i, a in enumerate(state.get(field, [])):
                groups.append(a)
                tag = f":{sid}:{phase}:{i}"
                kind = a.get("type")
                s = a.get("settings", {})
                if kind in SCRIPT:
                    count += 1
                    source = s.get("source", "")
                    if kind == "ExecuteBlipFunction" and re.fullmatch(
                        "[a-fA-F0-9-]{36}", source
                    ):
                        warnings.append("EXTERNAL_FUNCTION_REVIEW" + tag)
                        continue
                    if (
                        not isinstance(source, str)
                        or not source.strip()
                        or len(source) > 512000
                    ):
                        errors.append("SCRIPT_SIZE_OR_MISSING" + tag)
                        continue
                    tree = parser.parse(source.encode()).root_node
                    if tree.has_error:
                        errors.append("SCRIPT_SYNTAX" + tag)
                        continue
                    funcs = [
                        n
                        for n in tree.named_children
                        if n.type == "function_declaration"
                        and n.child_by_field_name("name").text.decode()
                        == s.get("function", "run")
                    ]
                    if len(funcs) != 1:
                        errors.append("SCRIPT_ENTRY" + tag)
                        continue
                    params = [
                        p.text
                        for p in funcs[0]
                        .child_by_field_name("parameters")
                        .named_children
                        if p.type != "comment"
                    ]
                    args = s.get("inputVariables", [])
                    if (
                        len(set(params)) != len(params)
                        or not isinstance(args, list)
                        or len(params) != len(args)
                        or not all(isinstance(x, str) and x.strip() for x in args)
                    ):
                        errors.append("SCRIPT_ARGUMENTS" + tag)
                    if s.get("outputVariable"):
                        queue = [funcs[0].child_by_field_name("body")]
                        while queue:
                            n = queue.pop()
                            if n.type == "return_statement" and n.named_child_count:
                                break
                            if n.type not in (
                                "function_declaration",
                                "arrow_function",
                                "function_expression",
                            ):
                                queue.extend(n.named_children)
                        else:
                            errors.append("SCRIPT_RETURN_MISSING" + tag)
                if kind == "ProcessHttp":
                    uri = s.get("uri", "")
                    if s.get("method") not in _ALLOWED_HTTP_METHODS or not re.match(
                        r"^(https://[^/\s]+|\{\{[^{}]+\}\})", uri
                    ):
                        errors.append("HTTP_ENDPOINT" + tag)
                    if not s.get("responseStatusVariable"):
                        warnings.append("HTTP_STATUS_NOT_CAPTURED" + tag)
                    if any(
                        str(k).lower() in ("authorization", "x-api-key")
                        and "{{" not in str(v)
                        for k, v in (s.get("headers") or {}).items()
                    ):
                        warnings.append("LITERAL_CREDENTIAL" + tag)
        for group in groups:
            for c in group.get("conditions", []) or []:
                if (
                    c.get("source") not in ("input", "context")
                    or c.get("comparison") not in _ALLOWED_COMPARE
                ):
                    warnings.append("UNSUPPORTED_CONDITION:" + sid)
                elif c["source"] == "context" and not c.get("variable"):
                    errors.append("CONTEXT_VARIABLE_REQUIRED:" + sid)
                elif c["comparison"] not in ("exists", "notExists") and not c.get(
                    "values"
                ):
                    errors.append("CONDITION_VALUES_REQUIRED:" + sid)
    return count


def journey(doc, args):
    from .portable import simulate_desk

    flow = _flow(doc)
    current = args.get("start") or next(k for k, v in flow.items() if v.get("root"))
    ctx = dict(args.get("context", {}))
    inputs = iter(args.get("inputs", []))
    mocks = args.get("mocks", {})
    trace = []
    events = []
    user = None

    counters = {}

    def lookup(key):
        if key in ctx or "@" not in key:
            return ctx.get(key)
        root, prop = key.split("@", 1)
        value = ctx.get(root)
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                return None
        for part in prop.split("."):
            if not isinstance(value, dict):
                return None
            value = value.get(part)
        return value

    def as_text(value):
        return str(value).lower() if isinstance(value, bool) else str(value)

    def resolve(x):
        if not isinstance(x, str):
            return x
        m = re.fullmatch(r"\{\{\s*([^{}]+?)\s*\}\}", x)
        if m:
            check(lookup(m[1]) is not None, "BINDING_MISSING")
            return lookup(m[1])
        if args.get("strict") and re.fullmatch(
            r"\+\d{1,3}\{\{contact.phoneNumber\}\}", x
        ):
            return x.split("{")[0] + str(resolve("{{contact.phoneNumber}}"))
        check("{{" not in x, "COMPOSITE_BINDING_UNSUPPORTED")
        return x

    def matches(c):
        name = c["comparison"]
        check(
            name in _ALLOWED_COMPARE and c["source"] in ("input", "context"),
            "CONDITION_UNSUPPORTED",
        )
        x = user if c["source"] == "input" else lookup(c["variable"])
        if name in ("exists", "notExists"):
            return (x is not None and bool(str(x).strip())) == (name == "exists")
        values = [resolve(v) for v in c["values"]]
        check(values and len(values) <= 100, "VALUES_INVALID")
        if x is None:
            if args.get("strict"):
                check(False, "CONDITION_MISSING")
            return False
        if name == "notEquals":
            return all(as_text(x) != as_text(y) for y in values)
        for y in values:
            if name == "equals" and as_text(x) == as_text(y):
                return True
            if name == "contains" and str(y) in str(x):
                return True
            if name == "matches":
                check(len(str(y)) <= 512, "PATTERN_TOO_LONG")
                try:
                    if regex.search(str(y), str(x), timeout=0.01):
                        return True
                except (regex.error, TimeoutError):
                    check(False, "PATTERN_INVALID_OR_TIMEOUT")
            if name in (
                "greaterThanOrEquals",
                "lessThanOrEquals",
                "greaterThan",
                "lessThan",
            ):
                a, b = float(x), float(y)
                if {
                    "greaterThanOrEquals": a >= b,
                    "lessThanOrEquals": a <= b,
                    "greaterThan": a > b,
                    "lessThan": a < b,
                }[name]:
                    return True
        return False

    def active(group):
        check(
            group.get("conditionType", "and") in ("and", "or"),
            "CONDITION_GROUP_UNSUPPORTED",
        )
        tests = group.get("conditions") or []
        return not tests or (any if group.get("conditionType") == "or" else all)(
            matches(c) for c in tests
        )

    def finish(reason):
        expected = args.get("expected_path", trace)
        return dict(
            ok=trace == expected and reason == args.get("expected_reason", "terminal"),
            reason=reason,
            trace=trace,
            events=events,
            effects_executed=False,
            simulated=True,
        )

    for step in range(256 if args.get("strict") else 60):
        check(current in flow, "DYNAMIC_DESTINATION_INVALID")
        if trace:
            ctx["state.previous.id"] = trace[-1]
        ctx["state.id"] = current
        trace.append(current)
        if current == args.get("stop_at"):
            return finish("checkpoint")
        state = flow[current]
        check(not state.get("$localCustomActions"), "LOCAL_ACTIONS_REQUIRE_REVIEW")
        check(
            all(
                not item.get("action")
                or item["action"].get("type") in ("SendMessage", "SendRawMessage")
                for item in state.get("$contentActions", [])
            ),
            "CONTENT_ACTION_UNSUPPORTED",
        )
        for phase, field in PHASES.items():
            if phase == "leave" and any(
                "input" in a and not a["input"].get("bypass")
                for a in state["$contentActions"]
            ):
                try:
                    user = next(inputs)
                    ctx["input.content"] = user
                except StopIteration:
                    return finish("abandoned")
            for i, a in enumerate(state.get(field, [])):
                if not active(a):
                    continue
                kind, s = a["type"], a.get("settings", {})
                key = f"{current}:{phase}:{i}"
                if args.get("strict") and kind == "ExecuteScript":
                    from .runtime4 import execute

                    try:
                        ctx[s["outputVariable"]] = execute(
                            s,
                            [lookup(v) for v in s.get("inputVariables", [])],
                            args.get("epoch"),
                        )
                    except AnalysisError as err:
                        return finish(str(err))
                    events.append(dict(action=key, output=s["outputVariable"]))
                    continue
                if kind in SCRIPT | {"ProcessHttp", "ProcessCommand"} or (
                    kind == "ForwardToAgent" and key in mocks
                ):
                    if args.get("strict") and key not in mocks:
                        return finish("MOCK_REQUIRED")
                    check(key in mocks, "MOCK_REQUIRED")
                    mock = mocks[key]
                    if isinstance(mock, list):
                        pos = counters.get(key, 0)
                        check(pos < len(mock), "MOCK_EXHAUSTED")
                        counters[key] = pos + 1
                        mock = mock[pos]
                    if kind == "ProcessHttp":
                        status = mock["status"]
                        check(
                            status == "timeout"
                            or (str(status).isdigit() and 100 <= int(status) <= 599),
                            "MOCK_STATUS",
                        )
                        events.append(dict(action=key, status=status))
                        if s.get("responseStatusVariable"):
                            ctx[s["responseStatusVariable"]] = status
                        if s.get("responseBodyVariable"):
                            ctx[s["responseBodyVariable"]] = mock.get("body")
                    elif s.get("outputVariable"):
                        ctx[s["outputVariable"]] = mock["value"]
                    else:
                        ctx.update(mock["context"])
                elif kind == "SetVariable":
                    try:
                        ctx[s["variable"]] = resolve(s["value"])
                    except AnalysisError as err:
                        if args.get("strict"):
                            return finish(str(err))
                        raise
                elif kind == "MergeContact":
                    if "phoneNumber" in s:
                        ctx["contact.phoneNumber"] = resolve(s["phoneNumber"])
                    for k, v in s.get("extras", {}).items():
                        ctx["contact.extras." + k] = resolve(v)
                elif kind in ("Redirect", "ForwardToAgent"):
                    desk = args.get("desk")
                    if not desk:
                        return finish(
                            "redirect" if kind == "Redirect" else "handoff_pending"
                        )
                    team = ctx.get("contact.extras.Team", ctx.get("Team"))
                    check(
                        team
                        and team == desk.get("queue")
                        and (
                            kind == "ForwardToAgent"
                            or resolve(s.get("address")) == desk.get("address")
                        )
                        and desk.get("address"),
                        "HANDOFF_MISMATCH",
                    )
                    report = simulate_desk(desk)
                    events.append(dict(action=key, team=team, state=report["state"]))
                    return finish(
                        "handoff" if report["can_handoff"] else report["state"]
                    )
                else:
                    check(kind in ("TrackEvent", "SendMessage"), "ACTION_UNSUPPORTED")
        try:
            edge = next(
                (e for e in state["$conditionOutputs"] if active(e)),
                state.get("$defaultOutput"),
            )
        except AnalysisError as error:
            if args.get("strict"):
                return finish(str(error))
            raise
        if not edge:
            if "session_return" in args and state.get("$title", "").startswith(
                "QA CHECKPOINT redirect "
            ):
                destination = args["session_return"]
                if not destination:
                    return finish("context_required")
                check(
                    destination in flow and destination != current,
                    "RETURN_TARGET_INVALID",
                )
                events.append(dict(return_to=destination))
                return finish("return_to_caller")
            return finish("terminal")
        current = resolve(edge["stateId"])
        check(current in flow, "DYNAMIC_DESTINATION_INVALID")
    return finish("limit")
