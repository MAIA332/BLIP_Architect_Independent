"""Immutable Builder transformations. No script, URL or template evaluation."""

from copy import deepcopy
import re
from collections import defaultdict, deque
from hashlib import sha256
from .builder import AnalysisError, _flow, _dump


def check(value, code):
    if not value:
        raise AnalysisError("BLIP_" + code)


def digest(value):
    return sha256(_dump(value)).hexdigest()


def links(state):
    yield from state.get("$conditionOutputs", [])
    if state.get("$defaultOutput"):
        yield state["$defaultOutput"]


def node(key, state):
    return dict(
        id=key,
        label=state.get("$title", key),
        root=bool(state.get("root")),
        targets=[x.get("stateId") for x in links(state)],
        sha256=digest(state),
        actions=[
            a.get("type")
            for phase in ("$enteringCustomActions", "$leavingCustomActions")
            for a in state.get(phase, [])
        ],
    )


def page(items, args):
    start = args.get("offset", 0)
    check(type(start) is int and start >= 0, "OFFSET_INVALID")
    return dict(
        offset=start,
        total=len(items),
        next_offset=start + 40 if start + 40 < len(items) else None,
    )


def index(doc, args):
    flow = _flow(doc)
    ids = list(flow)
    meta = page(ids, args)
    pos = meta["offset"]
    result = dict(
        ok=True,
        sha256=digest(doc),
        nodes=[node(k, flow[k]) for k in ids[pos : pos + 40]],
        **meta,
    )
    if "state_id" in args:
        k = args["state_id"]
        check(k in flow, "STATE_MISSING")
        state = flow[k]
        result["fields"] = [
            dict(name=f, sha256=digest(v), length=len(_dump(v).decode()))
            for f, v in state.items()
        ]
        if "field" in args:
            name = args["field"]
            check(name in state, "FIELD_MISSING")
            # Field contents are delivered only as an encrypted download.
            result["document"] = {"state_id": k, "field": name, "value": state[name]}
    return result


def compare(doc, other, args):
    a, b = _flow(doc), _flow(other)
    incoming = defaultdict(set)
    for g in (a, b):
        for k, s in g.items():
            for link in links(s):
                incoming[link["stateId"]].add(k)
    changed = [
        k for k in sorted(a.keys() | b.keys()) if digest(a.get(k)) != digest(b.get(k))
    ]
    seen = set(changed)
    q = deque(changed)
    while q:
        for k in incoming[q.popleft()] - seen:
            seen.add(k)
            q.append(k)
    meta = page(changed, args)
    changes = []
    for k in changed[meta["offset"] : meta["offset"] + 40]:
        x, y = a.get(k, {}), b.get(k, {})
        changes.append(
            dict(
                id=k,
                kind="added" if not x else "removed" if not y else "changed",
                fields=[
                    f
                    for f in sorted(x.keys() | y.keys())
                    if f not in x or f not in y or digest(x[f]) != digest(y[f])
                ],
                before=node(k, x) if x else None,
                after=node(k, y) if y else None,
            )
        )
    indirect = sorted(seen - set(changed))
    return dict(
        ok=True,
        changes=changes,
        impact=indirect[:50],
        impact_count=len(indirect),
        metadata_changed=digest(
            {k: v for k, v in doc.items() if k != "flow"} if "flow" in doc else {}
        )
        != digest(
            {k: v for k, v in other.items() if k != "flow"} if "flow" in other else {}
        ),
        dynamic_paths_unknown=any(str(k).startswith("{{") for k in incoming),
        **meta,
    )


def edit(doc, args):
    from .portable import validate_layout

    out = deepcopy(doc)
    flow = _flow(out)
    ops = args.get("operations")
    check(isinstance(ops, list) and 0 < len(ops) <= 150, "OPERATIONS_INVALID")
    for item in ops:
        op, k, target = item["op"], item["id"], item.get("to")
        check(k in flow or op == "add", "STATE_MISSING")
        if op == "add":
            check(
                k not in flow and re.fullmatch(r"[A-Za-z0-9_-]{1,100}", k),
                "STATE_DUPLICATE_OR_INVALID",
            )
            state = deepcopy(item.get("state", {}))
            check(
                not state.get("root") and state.get("id", k) == k, "ROOT_OR_ID_INVALID"
            )
            flow[k] = {
                "id": k,
                "root": False,
                "$title": k,
                "$contentActions": [],
                "$conditionOutputs": [],
                "$defaultOutput": None,
                "$enteringCustomActions": [],
                "$leavingCustomActions": [],
                **state,
            }
        elif op == "remove":
            check(not flow[k].get("root"), "ROOT_PROTECTED")
            del flow[k]
            for state in flow.values():
                for edge in links(state):
                    if edge.get("stateId") == k:
                        check(target in flow, "REDIRECT_REQUIRED")
                        edge["stateId"] = target
        elif op == "default":
            check("to" in item and (target is None or target in flow), "TARGET_INVALID")
            flow[k]["$defaultOutput"] = (
                {**(flow[k].get("$defaultOutput") or {}), "stateId": target}
                if target
                else None
            )
        elif op == "connect":
            check(target in flow and item.get("conditions"), "EDGE_INVALID")
            edges = flow[k]["$conditionOutputs"]
            n = 1
            while any(e.get("$connId") == "conn_" + str(n) for e in edges):
                n += 1
            edges.append(
                {
                    "stateId": target,
                    "conditions": item["conditions"],
                    "$connId": "conn_" + str(n),
                    "$invalid": False,
                }
            )
        elif op in ("disconnect", "reconnect"):
            edges = flow[k]["$conditionOutputs"]
            n = item["index"]
            check(
                type(n) is int
                and 0 <= n < len(edges)
                and edges[n]["stateId"] == item["from"],
                "EDGE_CONFLICT",
            )
            if op == "disconnect":
                edges.pop(n)
            else:
                check(target in flow, "TARGET_INVALID")
                edges[n]["stateId"] = target
        else:
            raise AnalysisError("BLIP_OPERATION_INVALID")
    report = validate_layout(out)
    check(report["ok"], "EDIT_VALIDATION_FAILED")
    return dict(document=out, sha256=digest(out), **compare(doc, out, {}))
