"""BLIP Builder flow compiler/validator with deterministic, data-only IR.

Interoperability scope: a conservative subset of Builder flow JSON verified against
published state/content/transition structures. Import into a live BLIP tenant is
an EXTERNAL acceptance gate. Unsupported actions are never guessed or executed.
"""

from __future__ import annotations
import copy
import hashlib
import io
import json
import re
import zipfile
from collections import deque
from typing import Any
from uuid import uuid5, NAMESPACE_URL

MAX_BOTS = 16
MAX_STATES = 2000
MAX_MESSAGES = 16
MAX_TEXT = 4096
MAX_TRANSITIONS = 30
_ID = re.compile(r"^[a-zA-Z][a-zA-Z0-9_-]{0,79}$")
_ALLOWED_COMPARE = {
    "equals",
    "contains",
    "exists",
    "notExists",
    "notEquals",
    "matches",
    "greaterThanOrEquals",
    "lessThanOrEquals",
    "greaterThan",
    "lessThan",
}
_CUSTOM = {
    "ForwardToAgent",
    "SetVariable",
    "TrackEvent",
    "Redirect",
    "MergeContact",
    "ExecuteScript",
    "ExecuteScriptV2",
    "ExecuteBlipFunction",
}
_ALLOWED_ACTIONS = {"SendMessage", "ProcessHttp"} | _CUSTOM
_ALLOWED_HTTP_METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"}
_ALLOWED_VAR = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,79}$")


class AnalysisError(ValueError):
    pass


def _dump(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _check(value: object, code: str) -> None:
    if not value:
        raise AnalysisError(code)


def _key(name: Any, code="BLIP_IDENTIFIER_INVALID") -> str:
    _check(isinstance(name, str) and _ID.fullmatch(name), code)
    return name


def _uid(bot: str, state: str, key: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"neve-blip-v1:{bot}:{state}:{key}"))


def _message(bot: str, state: str, n: int, content: str) -> dict:
    doc = {
        "id": _uid(bot, state, f"message-{n}"),
        "type": "text/plain",
        "content": content,
    }
    return {
        "action": {
            "type": "SendMessage",
            "settings": dict(doc),
            "$cardContent": {
                "document": dict(doc),
                "editable": True,
                "deletable": True,
                "position": "left",
            },
        },
        "$invalid": False,
    }


def _input(bot: str, state: str) -> dict:
    doc = {
        "id": _uid(bot, state, "input"),
        "type": "text/plain",
        "content": "Entrada do usuário",
    }
    return {
        "input": {
            "bypass": False,
            "$cardContent": {
                "document": doc,
                "editable": False,
                "deletable": True,
                "position": "right",
            },
            "$invalid": False,
        },
        "$invalid": False,
    }


def _http_action(bot: str, state: str, index: int, action: dict) -> dict:
    settings = copy.deepcopy(action["settings"])
    if action["type"] in _CUSTOM:
        return {
            "$id": _uid(bot, state, "custom-" + str(index)),
            "type": action["type"],
            "$invalid": False,
            "$title": str(action.get("title", action["type"]))[:100],
            "settings": settings,
            "conditions": copy.deepcopy(action.get("conditions", [])),
        }
    return {
        "$id": _uid(bot, state, "http-" + str(index)),
        "$typeOfContent": "",
        "type": "ProcessHttp",
        "$title": str(action.get("title", "API " + settings["method"]))[:100],
        "$invalid": False,
        "settings": settings,
        "conditions": copy.deepcopy(action.get("conditions", [])),
    }


def _normalize_spec(spec: dict) -> dict:
    _check(
        isinstance(spec, dict)
        and spec.get("schema_version") == "1.0"
        and isinstance(spec.get("bots"), list),
        "BLIP_SPEC_INVALID",
    )
    bots = spec["bots"]
    _check(1 <= len(bots) <= MAX_BOTS, "BLIP_BOT_COUNT_INVALID")
    names = set()
    for bot in bots:
        _check(isinstance(bot, dict), "BLIP_BOT_INVALID")
        name = _key(bot.get("id"))
        _check(name not in names, "BLIP_BOT_DUPLICATE")
        names.add(name)
        _check(
            bot.get("role") in ("router", "main", "exception", "human", "custom"),
            "BLIP_BOT_ROLE_INVALID",
        )
        states = bot.get("states")
        _check(
            isinstance(states, list) and 1 <= len(states) <= MAX_STATES,
            "BLIP_STATE_COUNT_INVALID",
        )
        ids = {}
        for st in states:
            _check(isinstance(st, dict), "BLIP_STATE_INVALID")
            sid = _key(st.get("id"))
            _check(sid not in ids, "BLIP_STATE_DUPLICATE")
            ids[sid] = st
            messages = st.get("messages", [])
            _check(
                isinstance(messages, list)
                and len(messages) <= MAX_MESSAGES
                and all(
                    isinstance(s, str) and 0 < len(s) <= MAX_TEXT for s in messages
                ),
                "BLIP_MESSAGE_INVALID",
            )
            _check(st.get("input", True) in (True, False), "BLIP_INPUT_INVALID")
            actions = st.get("actions", [])
            _check(
                isinstance(actions, list)
                and all(
                    isinstance(a, dict) and a.get("type") in _ALLOWED_ACTIONS
                    for a in actions
                ),
                "BLIP_ACTION_UNSUPPORTED_REQUIRES_APPROVED_ADAPTER",
            )
            for action in actions:
                if action["type"] in _CUSTOM:
                    _check(
                        isinstance(action.get("settings"), dict),
                        "BLIP_ACTION_UNSUPPORTED_REQUIRES_SETTINGS",
                    )
                    _check(
                        action.get("when", "enter") in ("enter", "leave"),
                        "BLIP_ACTION_PHASE_INVALID",
                    )
                    _check(
                        isinstance(action.get("conditions", []), list),
                        "BLIP_ACTION_CONDITIONS_INVALID",
                    )
                    settings = action["settings"]
                    if action["type"] == "SetVariable":
                        _check(
                            _ALLOWED_VAR.fullmatch(settings.get("variable", ""))
                            and "value" in settings,
                            "BLIP_VARIABLE_INVALID",
                        )
                    if action["type"] == "Redirect":
                        _check(
                            settings.get("address"), "BLIP_REDIRECT_ADDRESS_REQUIRED"
                        )
                    if action["type"] == "MergeContact":
                        _check(
                            isinstance(settings.get("extras"), dict),
                            "BLIP_CONTACT_EXTRAS_REQUIRED",
                        )
                    if action["type"] == "TrackEvent":
                        _check(
                            settings.get("category") and settings.get("action"),
                            "BLIP_EVENT_INVALID",
                        )
                if action.get("type") == "ProcessHttp":
                    _check(
                        action.get("when", "enter") in ("enter", "leave"),
                        "BLIP_HTTP_PHASE_INVALID",
                    )
                    settings = action.get("settings")
                    _check(isinstance(settings, dict), "BLIP_HTTP_SETTINGS_REQUIRED")
                    method = settings.get("method")
                    uri = settings.get("uri")
                    _check(
                        method in _ALLOWED_HTTP_METHODS
                        and isinstance(uri, str)
                        and 4 < len(uri) <= 1024,
                        "BLIP_HTTP_ENDPOINT_INVALID",
                    )
                    # Literal URLs must be HTTPS. Builder variables may reference
                    # HTTPS resources but require manual binding before publishing.
                    _check(
                        uri.startswith("https://")
                        or (uri.startswith("{{resource.") and uri.endswith("}}"))
                        or bool(re.fullmatch(r"\{\{resource\.origin[a-f0-9]{10}\}\}/(?:[a-zA-Z0-9./_-]|\{\{encoded[a-z0-9]+\}\})+",uri) and '..' not in uri and '//' not in uri),
                        "BLIP_HTTP_ENDPOINT_MUST_BE_HTTPS_RESOURCE",
                    )
                    _check(
                        "localhost" not in uri.lower() and "127.0.0.1" not in uri,
                        "BLIP_HTTP_LOCALHOST_FORBIDDEN",
                    )
                    _check(
                        method in ("GET", "HEAD")
                        or action.get("approved_external_write") is True,
                        "BLIP_HTTP_MUTATION_REQUIRES_APPROVAL",
                    )
                    headers = settings.get("headers", {})
                    _check(
                        isinstance(headers, dict)
                        and len(headers) <= 24
                        and all(
                            isinstance(k, str)
                            and isinstance(v, str)
                            and len(k) < 128
                            and len(v) < 512
                            for k, v in headers.items()
                        ),
                        "BLIP_HTTP_HEADERS_INVALID",
                    )
                    auth = headers.get("Authorization") or headers.get("authorization")
                    _check(
                        not auth or ("{{" in auth and "}}" in auth),
                        "BLIP_LITERAL_AUTH_CREDENTIAL_FORBIDDEN",
                    )
                    body = settings.get("body", "")
                    _check(
                        isinstance(body, str) and len(body) <= 10000,
                        "BLIP_HTTP_BODY_INVALID",
                    )
                    for key in ("responseStatusVariable", "responseBodyVariable"):
                        if settings.get(key):
                            _check(
                                _ALLOWED_VAR.fullmatch(settings[key]),
                                "BLIP_HTTP_RESULT_VAR_INVALID",
                            )
            for edge in st.get("transitions", []):
                _check(
                    isinstance(edge, dict)
                    and edge.get("to")
                    and isinstance(edge.get("conditions", []), list),
                    "BLIP_EDGE_INVALID",
                )
                _check(len(edge["conditions"]) <= 10, "BLIP_CONDITION_LIMIT")
                for condition in edge["conditions"]:
                    _check(
                        isinstance(condition, dict)
                        and (
                            condition.get("source", "input") == "input"
                            or (
                                condition.get("source") == "context"
                                and condition.get("variable")
                            )
                        )
                        and condition.get("comparison") in _ALLOWED_COMPARE,
                        "BLIP_CONDITION_UNSUPPORTED",
                    )
                    vals = condition.get("values", [])
                    _check(
                        isinstance(vals, list)
                        and len(vals) <= 12
                        and all(isinstance(v, str) and len(v) <= 128 for v in vals),
                        "BLIP_CONDITION_INVALID",
                    )
                _check(
                    edge["to"] in ids or any(x.get("id") == edge["to"] for x in states),
                    "BLIP_EDGE_TARGET_MISSING",
                )
            _check(
                len(st.get("transitions", [])) <= MAX_TRANSITIONS,
                "BLIP_TRANSITION_LIMIT",
            )
        _check(bot.get("start") in ids, "BLIP_START_MISSING")
        for st in states:
            for edge in st.get("transitions", []):
                _check(edge["to"] in ids, "BLIP_EDGE_TARGET_MISSING")
            fallback = st.get("fallback")
            if fallback is not None:
                _check(fallback in ids, "BLIP_FALLBACK_TARGET_MISSING")
            _check(
                st.get("transitions") or fallback or st.get("terminal", False),
                "BLIP_DEAD_END_REQUIRES_TERMINAL",
            )
            if st.get("terminal"):
                _check(
                    not st.get("transitions") and fallback is None,
                    "BLIP_TERMINAL_WITH_EDGES",
                )
        seen = {bot["start"]}
        queue = deque(seen)
        while queue:
            st = ids[queue.popleft()]
            for nxt in [
                *([st["fallback"]] if st.get("fallback") else []),
                *(t["to"] for t in st.get("transitions", [])),
            ]:
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
        _check(
            len(seen) == len(ids),
            "BLIP_UNREACHABLE_STATE:" + ",".join(sorted(set(ids) - seen)),
        )
    routes = spec.get("routes", [])
    _check(
        isinstance(routes, list)
        and all(
            isinstance(r, dict)
            and r.get("from") in names
            and r.get("to") in names
            and isinstance(r.get("trigger"), str)
            and r["trigger"]
            for r in routes
        ),
        "BLIP_BOT_ROUTE_INVALID",
    )
    if len(bots) > 1:
        _check(
            any(b["role"] == "router" for b in bots), "BLIP_MULTIBOT_ROUTER_REQUIRED"
        )
        _check(
            any(b["role"] == "exception" for b in bots),
            "BLIP_MULTIBOT_EXCEPTION_REQUIRED",
        )
        _check(any(b["role"] == "human" for b in bots), "BLIP_MULTIBOT_HUMAN_REQUIRED")
        router = {b["id"] for b in bots if b["role"] == "router"}
        _check(any(r["from"] in router for r in routes), "BLIP_ROUTER_ROUTES_MISSING")
    return spec


def compile_solution(spec: dict) -> dict:
    """Compile typed bot state graphs into a collection of Builder-shaped flows.

    The inter-bot route map is supplied separately for MANUAL router setup: a
    navigation stateId must never be mistaken for a cross-bot transition.
    """
    spec = _normalize_spec(spec)
    exports = {}
    for bot in spec["bots"]:
        flow = {}
        for index, st in enumerate(bot["states"]):
            sid = st["id"]
            items = [
                _message(bot["id"], sid, n, msg)
                for n, msg in enumerate(st.get("messages", []))
            ]
            if st.get("input", True):
                items.append(_input(bot["id"], sid))
            for action in st.get("actions", []):
                # Type checked above; additional effects are not supported here.
                if action["type"] == "SendMessage":
                    msg = action.get("text")
                    _check(
                        isinstance(msg, str) and 0 < len(msg) <= MAX_TEXT,
                        "BLIP_SEND_ACTION_INVALID",
                    )
                    items.append(_message(bot["id"], sid, len(items), msg))
            incoming = [
                _http_action(bot["id"], sid, n, action)
                for n, action in enumerate(st.get("actions", []))
                if action["type"] != "SendMessage"
                and action.get("when", "enter") == "enter"
            ]
            outgoing = [
                _http_action(bot["id"], sid, n, action)
                for n, action in enumerate(st.get("actions", []))
                if action["type"] != "SendMessage"
                and action.get("when", "enter") == "leave"
            ]
            outputs = []
            for edge_no, edge in enumerate(st.get("transitions", [])):
                if not edge.get("conditions"):
                    raise AnalysisError("BLIP_CONDITIONAL_EDGE_NEEDS_CONDITIONS")
                outputs.append(
                    {
                        "stateId": edge["to"],
                        "$connId": "conn_" + str(edge_no + 1),
                        "conditions": [
                            {
                                "source": c.get("source", "input"),
                                **(
                                    {"variable": c["variable"]}
                                    if c.get("source") == "context"
                                    else {}
                                ),
                                "comparison": c["comparison"],
                                "values": c.get("values", []),
                            }
                            for c in edge["conditions"]
                        ],
                        "$invalid": False,
                    }
                )
            fallback = (
                {"stateId": st["fallback"], "$invalid": False}
                if st.get("fallback")
                else None
            )
            flow[sid] = {
                "id": sid,
                "root": sid == bot["start"],
                "$title": st.get("title") or sid,
                "$position": {
                    "top": str(100 + (index // 5) * 250) + "px",
                    "left": str(100 + (index % 5) * 320) + "px",
                },
                "$contentActions": items,
                "$conditionOutputs": outputs,
                "$enteringCustomActions": incoming,
                "$leavingCustomActions": outgoing,
                "$inputSuggestions": [],
                "$defaultOutput": fallback,
                "$invalidContentActions": False,
                "$invalidOutputs": False,
                "$invalidCustomActions": False,
                "$invalid": False,
            }
        from .journeys import audit

        errors = []
        audit(flow, errors, [])
        _check(not errors, "BLIP_COMPILED_ACTION_INVALID:" + ",".join(errors[:3]))
        exports[bot["id"]] = flow
    return {
        "schema_version": "1.0",
        "flows": exports,
        "topology": {
            "bots": [
                {"id": b["id"], "role": b["role"], "start": b["start"]}
                for b in spec["bots"]
            ],
            "routes": copy.deepcopy(spec.get("routes", [])),
        },
        "required_manual_setup": copy.deepcopy(spec.get("manual_setup", [])),
        "source_sha256": hashlib.sha256(_dump(spec)).hexdigest(),
    }


def _flow(document: Any, *, max_states: int = MAX_STATES) -> dict:
    if not isinstance(document, dict):
        raise AnalysisError("BLIP_FLOW_INVALID")
    # Allow one well-known envelope but never silently guess an arbitrary nested key.
    flow = document.get("flow", document)
    if not isinstance(flow, dict) or not flow or len(flow) > max_states:
        raise AnalysisError("BLIP_FLOW_INVALID")
    if not all(
        isinstance(v, dict) and "$contentActions" in v and "$conditionOutputs" in v
        for v in flow.values()
    ):
        raise AnalysisError("BLIP_FLOW_SHAPE_UNSUPPORTED")
    return flow


def validate_builder(document: dict, *, max_states: int = MAX_STATES, tested_exits=None) -> dict:
    """Static checks, not a substitute for publishing to a real BLIP Builder."""
    flow = _flow(document, max_states=max_states)
    errors = []
    warnings = []
    roots = []
    adj = {}
    for key, state in flow.items():
        if not isinstance(key, str) or not key:
            errors.append("STATE_KEY_INVALID")
        if state.get("id") != key:
            errors.append(f"STATE_ID_MISMATCH:{key}")
        if state.get("root") is True:
            roots.append(key)
        links = []
        for edge in state.get("$conditionOutputs", []):
            if not isinstance(edge, dict):
                errors.append(f"EDGE_INVALID:{key}")
                continue
            target = edge.get("stateId")
            links.append(target)
            if target not in flow:
                if isinstance(target, str) and re.fullmatch(
                    r"\{\{\s*[a-zA-Z_][a-zA-Z0-9_.@-]*\s*\}\}", target
                ):
                    warnings.append(f"DYNAMIC_TARGET_REQUIRES_RUNTIME_BINDING:{key}")
                else:
                    errors.append(f"EDGE_TARGET_MISSING:{key}:{target}")
        fallback = state.get("$defaultOutput")
        if fallback:
            if not isinstance(fallback, dict):
                errors.append(f"FALLBACK_INVALID:{key}")
            else:
                target = fallback.get("stateId")
                links.append(target)
                if target not in flow:
                    if isinstance(target, str) and re.fullmatch(
                        r"\{\{\s*[a-zA-Z_][a-zA-Z0-9_.@-]*\s*\}\}", target
                    ):
                        warnings.append(
                            f"DYNAMIC_FALLBACK_REQUIRES_RUNTIME_BINDING:{key}"
                        )
                    else:
                        errors.append(f"FALLBACK_TARGET_MISSING:{key}:{target}")
        elif not state.get("$conditionOutputs") and key not in (tested_exits or {}):
            warnings.append(f"TERMINAL_WITHOUT_FALLBACK:{key}")
        for typ in (
            "$contentActions",
            "$enteringCustomActions",
            "$leavingCustomActions",
        ):
            if not isinstance(state.get(typ), list):
                errors.append(f"ACTIONS_INVALID:{key}:{typ}")
        for actions in (
            state.get("$enteringCustomActions", []),
            state.get("$leavingCustomActions", []),
        ):
            for act in actions if isinstance(actions, list) else []:
                if not isinstance(act, dict) or act.get("type") not in (
                    "ExecuteScriptV2",
                    "ExecuteBlipFunction",
                    "MergeContact",
                    "TrackEvent",
                    "ForwardToAgent",
                    "ProcessCommand",
                    "ExecuteScript",
                    "ProcessHttp",
                    "SetVariable",
                    "Redirect",
                ):
                    warnings.append(f"UNRECOGNIZED_ACTION:{key}")
        adj[key] = [x for x in links if x in flow]
    if len(roots) != 1:
        errors.append("ROOT_COUNT_NOT_ONE")
    if len(roots) == 1:
        seen = set(roots)
        queue = deque(roots)
        while queue:
            for nxt in adj[queue.popleft()]:
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
        warnings.extend(f"UNREACHABLE:{k}" for k in sorted(set(flow) - seen))
    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "states": len(flow),
        "root": roots[0] if len(roots) == 1 else None,
        "sha256": hashlib.sha256(_dump(flow)).hexdigest(),
    }


def import_builder(document: dict) -> dict:
    flow = _flow(document)
    report = validate_builder(flow)
    if not report["valid"]:
        raise AnalysisError(
            "BLIP_IMPORT_VALIDATION_FAILED:" + ",".join(report["errors"][:5])
        )
    nodes = []
    for name, state in flow.items():
        targets = [
            {
                "to": edge.get("stateId"),
                "conditions": copy.deepcopy(edge.get("conditions", [])),
            }
            for edge in state.get("$conditionOutputs", [])
        ]
        contents = []
        for item in state.get("$contentActions", []):
            if not isinstance(item, dict):
                continue
            act = item.get("action", {})
            if isinstance(act, dict) and act.get("type") == "SendMessage":
                data = act.get("settings", {})
                if isinstance(data, dict) and data.get("type") == "text/plain":
                    contents.append(data.get("content", ""))
        nodes.append(
            {
                "id": name,
                "title": state.get("$title", name),
                "root": bool(state.get("root")),
                "messages": contents,
                "transitions": targets,
                "fallback": (state.get("$defaultOutput") or {}).get("stateId"),
                "actions": {
                    "enter": len(state.get("$enteringCustomActions", [])),
                    "leave": len(state.get("$leavingCustomActions", [])),
                },
            }
        )
    return {"states": nodes, "validation": report, "reference_sha256": report["sha256"]}


def simulate(flow: dict, inputs: list[str], *, max_steps: int = 100) -> dict:
    flow = _flow(flow)
    report = validate_builder(flow)
    if not report["valid"]:
        raise AnalysisError("BLIP_SIMULATION_INVALID_FLOW")
    if len(inputs) > max_steps or max_steps > 200:
        raise AnalysisError("BLIP_SIMULATION_LIMIT")
    current = report["root"]
    trace = []
    for index, user_input in enumerate(inputs):
        if not isinstance(user_input, str) or len(user_input) > MAX_TEXT:
            raise AnalysisError("BLIP_INPUT_INVALID")
        node = flow[current]
        destination = None
        for edge in node.get("$conditionOutputs", []):
            tests = edge.get("conditions", [])
            if any(
                not isinstance(t, dict)
                or t.get("source") != "input"
                or t.get("comparison") not in ("equals", "contains", "exists")
                for t in tests
            ):
                return {
                    "terminated": False,
                    "final_state": current,
                    "trace": trace,
                    "reason": "context_conditions_not_simulated",
                }
            if not tests:
                continue

            def matches(test):
                if test.get("source") != "input":
                    return False
                typ = test.get("comparison")
                values = test.get("values", [])
                if typ == "exists":
                    return bool(user_input.strip())
                if not isinstance(values, list):
                    return False
                if typ == "equals":
                    return user_input in values
                if typ == "contains":
                    return any(v in user_input for v in values if v)
                return False

            if all(isinstance(c, dict) and matches(c) for c in tests):
                destination = edge.get("stateId")
                break
        if destination is None:
            destination = (node.get("$defaultOutput") or {}).get("stateId")
        trace.append(
            {
                "step": index,
                "state": current,
                "input": user_input,
                "next": destination,
                "messages": [
                    act.get("action", {}).get("settings", {}).get("content")
                    for act in node.get("$contentActions", [])
                    if isinstance(act, dict)
                    and act.get("action", {}).get("type") == "SendMessage"
                ],
            }
        )
        if isinstance(destination, str) and destination not in flow:
            return {
                "terminated": False,
                "final_state": current,
                "trace": trace,
                "reason": "dynamic_target_requires_binding",
            }
        if destination is None:
            return {
                "terminated": True,
                "final_state": current,
                "trace": trace,
                "reason": "terminal",
            }
        current = destination
    return {
        "terminated": False,
        "final_state": current,
        "trace": trace,
        "reason": "inputs_exhausted",
    }


def create_package(spec: dict) -> bytes:
    result = compile_solution(spec)
    for name, flow in result["flows"].items():
        valid = validate_builder(flow)
        if not valid["valid"]:
            raise AnalysisError(
                "BLIP_GENERATED_FLOW_INVALID:" + ",".join(valid["errors"])
            )
    readme = (
        "BLIP Architect - Generated Builder flows\n\n"
        "Each JSON file is a separate bot Builder flow. Use Builder > Settings > Versions > Import flow.\n"
        "DO NOT publish without reviewing test results, API authorization, router route mappings, "
        "attendance queues and human handoff configuration.\n"
        "Import/publish compatibility MUST be validated on the target BLIP tenant.\n"
        "Bot-to-bot routing is represented in topology.json and requires explicit setup.\n"
    )
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
        for name, flow in result["flows"].items():
            z.writestr(
                "builder/" + name + ".json",
                json.dumps(flow, ensure_ascii=False, indent=2),
            )
        z.writestr(
            "topology.json",
            json.dumps(result["topology"], ensure_ascii=False, indent=2),
        )
        z.writestr(
            "manual_setup.json",
            json.dumps(result["required_manual_setup"], ensure_ascii=False, indent=2),
        )
        z.writestr(
            "validation.json",
            json.dumps(
                {
                    "files": {
                        name: validate_builder(f) for name, f in result["flows"].items()
                    },
                    "source_sha256": result["source_sha256"],
                },
                ensure_ascii=False,
                indent=2,
            ),
        )
        z.writestr("README.txt", readme)
    return bio.getvalue()
