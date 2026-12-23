"""Literal search, scoped replacements and guarded structural redirects."""

from copy import deepcopy
from .delivery import digest, package
from .builder import AnalysisError
from .portable import validate_layout, _as_flow


def require(test, reason):
    if not test:
        raise AnalysisError(reason)


def leaves(value, path=()):
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for k, x in value.items():
            yield from leaves(x, path + (k,))
    elif isinstance(value, list):
        for n, x in enumerate(value):
            yield from leaves(x, path + (n,))


def message(path):
    # Keep the rendered card and its actual SendMessage payload synchronized.
    return (
        "$contentActions" in path
        and "action" in path
        and ("settings" in path or "$cardContent" in path)
        and path[-1] in ("content", "text", "title", "label", "value", "description")
        and not any(x in path for x in ("metadata", "headers", "conditions"))
    )


def pointer(path):
    return "/" + "/".join(str(k).replace("~", "~0").replace("/", "~1") for k in path)


def maintain(doc, args):
    before = digest(doc)
    action = args["action"]
    if action == "diagnose":
        from .quality import audit

        data = audit(doc)
        data.update(source=before, operation="diagnose")
        return package(
            [data],
            f"Diagnóstico estrutural. {len(data['issues'])} achados para revisão. Sem certificação funcional.",
            data,
        )
    if action == "batch":
        steps = args.get("steps")
        require(
            isinstance(steps, list)
            and 1 <= len(steps) <= 20
            and all(
                isinstance(i, dict)
                and i.get("action") in ("redirect", "set_text", "replace")
                for i in steps
            ),
            "INVALID_EDIT_BATCH",
        )
        require(args.get("expected_sha256", before) == before, "SOURCE_CHANGED")
        current = doc
        reports = []
        for step in steps:
            edit = maintain(current, step)
            current = edit["documents"][0]
            reports.append(edit["artifact_map"])
        require(digest(current) != before, "BATCH_NO_CHANGE")
        return package(
            [current],
            f"{len(steps)} correções validadas em uma cópia. Sem publicação.",
            dict(
                operation="batch", source=before, output=digest(current), steps=reports
            ),
        )
    require(
        action in ("audit", "replace", "set_text", "redirect"), "MAINTENANCE_ACTION"
    )
    require(
        not args.get("expected_sha256") or args["expected_sha256"] == before,
        "SOURCE_CHANGED",
    )
    updated = deepcopy(doc)
    flow = _as_flow(updated)
    sid = args.get("state_id")
    require(
        sid is None or sid in flow or (sid == "globalActions" and sid in updated),
        "STATE_MISSING",
    )
    changes = []
    if action == "redirect":
        state = flow.get(sid)
        key = args.get("edge", "default")
        if key == "default":
            edge = state.get("$defaultOutput") if state else None
        else:
            edges = state.get("$conditionOutputs", []) if state else []
            require(type(key) is int and 0 <= key < len(edges), "EDGE_INDEX_INVALID")
            edge = edges[key]
        require(
            edge and args.get("from") and edge.get("stateId") == args["from"],
            "EDGE_CHANGED",
        )
        to = args.get("to")
        require(to in flow and to != sid and to != args["from"], "INVALID_TARGET")
        if key == "default":
            seen = set()
            current = to
            while current in flow and current not in seen:
                require(current != sid, "REDIRECT_LOOP")
                seen.add(current)
                st = flow[current]
                if st.get("$conditionOutputs") or any(
                    "input" in c for c in st.get("$contentActions", [])
                ):
                    break
                current = (st.get("$defaultOutput") or {}).get("stateId")
        changes.append(dict(state=sid, edge=key, old=edge["stateId"], new=to, count=1))
        edge.update(stateId=to, typeOfStateId="state")
    else:
        search = args.get("find")
        require(isinstance(search, str) and 0 < len(search) <= 4096, "FIND_REQUIRED")
        scope = args.get("scope", "all" if action == "audit" else "messages")
        require(scope in ("all", "messages", "titles"), "SCOPE_INVALID")
        if action != "audit":
            replacement = args.get("to")
            require(
                isinstance(replacement, str)
                and len(replacement) <= 4096
                and replacement != search,
                "REPLACEMENT_INVALID",
            )
        if action == "set_text":
            require(sid and scope == "messages", "TEXT_STATE_REQUIRED")
        for path, value in leaves(updated):
            if search not in value or (action == "set_text" and value != search):
                continue
            node = path[1] if path[0] == "flow" and len(path) > 1 else path[0]
            if sid and node != sid:
                continue
            if scope == "messages" and not message(path):
                continue
            if scope == "titles" and path[-1] != "$title":
                continue
            count = value.count(search)
            record = dict(
                path=pointer(path), state=node, count=count, before=digest(value)
            )
            changes.append(record)
            require(len(changes) <= 8000, "TOO_MANY_MATCHES")
            if action == "audit":
                continue
            require(
                path[-1]
                not in (
                    "id",
                    "$id",
                    "$connId",
                    "stateId",
                    "typeOfStateId",
                    "type",
                    "source",
                    "comparison",
                    "variable",
                    "outputVariable",
                    "responseBodyVariable",
                    "responseStatusVariable",
                ),
                "STRUCTURAL_FIELD_USE_TARGETED_EDIT",
            )
            parent = updated
            for k in path[:-1]:
                parent = parent[k]
            new = value.replace(search, replacement)
            require(len(new) <= max(4096, len(value) * 2), "CONTENT_LIMIT")
            parent[path[-1]] = new
            record["after"] = digest(new)
    count = sum(c["count"] for c in changes)
    require(args.get("expected_count", count) == count, "MATCH_COUNT_CHANGED")
    trace = dict(operation=action, source=digest(doc), matches=count, changes=changes)
    if action == "audit" and args.get("final") is False:
        return dict(
            ok=True,
            matches=count,
            fields=changes[:40],
            source=before,
            artifact_map=trace,
        )
    if action == "audit":
        summary = f"Auditoria concluída. {count} ocorrências literais em {len(changes)} campos JSON. Original preservado."
        return package([trace], summary, trace, metrics=dict(occurrences=count))
    require(count and digest(updated) != before, "NO_MATCHES")
    from .quality import audit
    from .graph import compare

    diff = compare(doc, updated, {})
    trace.update(
        impact=diff["impact"], impact_count=diff["impact_count"], rollback_sha256=before
    )

    def issues(x):
        return {(e["node"], e["reason"]) for e in audit(x)["issues"]}

    introduced = issues(updated) - issues(doc)
    trace["new_issues"] = sorted(introduced)[:50]
    require(
        not any(
            "Variável sem" in x or "ciclo automático" in x or "Marcador técnico" in x
            for _, x in introduced
        ),
        "EDIT_REGRESSION",
    )
    validation = validate_layout(updated)
    require(validation["ok"], "EDIT_VALIDATION_FAILED")
    trace.update(
        output=digest(updated),
        warnings=validation["warnings"],
        states=validation["state_count"],
    )
    summary = f"Arquivo corrigido. {count} alterações em campos JSON, {validation['warning_count']} avisos. Original preservado. Sem publicação."
    return package([updated], summary, trace, metrics=dict(occurrences=count))
