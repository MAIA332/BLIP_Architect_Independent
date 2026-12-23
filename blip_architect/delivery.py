"""Create offline Builder documents. Simulation bindings never cross the export boundary."""

import re
import hashlib
import json
from copy import deepcopy
from .builder import AnalysisError, _dump, _input, _uid
from .portable import validate_layout


def digest(doc):
    return hashlib.sha256(_dump(doc)).hexdigest()


def package(documents, summary, trace, **extra):
    return dict(
        ok=True,
        documents=documents,
        delivery_ready=True,
        ready_to_compile=True,
        publication_ready=False,
        published=False,
        effects_executed=False,
        artifact_delivery=dict(
            schema="files.v1", summary=summary, hashes=[digest(x) for x in documents]
        ),
        artifact_map=trace,
        **extra,
    )


def target(sid):
    return dict(stateId=sid, typeOfStateId="state", **{"$invalid": False})


def api_routes(graph, matrix):
    """Bind only unambiguous binary results fed by a single HTTP operation."""
    from collections import Counter

    incoming = Counter(e["to"] for links in graph["arcs"].values() for e in links)
    routes = {}
    for row in matrix:
        api = row["node"]
        seen = set()
        node = api
        while node not in seen:
            seen.add(node)
            links = graph["arcs"].get(node, [])
            if len(links) != 1:
                break
            node = links[0]["to"]
            if incoming[node] != 1:
                break
            if graph["roles"][node] in ("wire", "anchor", "redirect"):
                continue
            edges = graph["arcs"].get(node, [])
            if graph["roles"][node] != "decision" or len(edges) != 2:
                break
            yes = [
                e
                for e in edges
                if re.fullmatch(
                    r"(?:sim|yes)\s*\([a-zA-Z0-9_-]+\)", e.get("case", ""), re.I
                )
            ]
            no = [e for e in edges if e.get("case", "").lower() in ("não", "nao", "no")]
            if len(yes) != 1 or len(no) != 1:
                break
            label = yes[0]["case"].split("(")[1][:-1]
            checks = [(row["outputs"][0], "success")]
            if label.startswith("2") and label in row["contract"]["responses"]:
                http = next(a for a in row["actions"] if a["type"] == "ProcessHttp")
                checks.append((http["settings"]["responseStatusVariable"], label))
            else:
                fields = [k for k in row["outputs"] if k.endswith("Status")]
                if len(fields) != 1 or not re.fullmatch(
                    "[a-zA-Z_][a-zA-Z0-9_-]*", label
                ):
                    break
                checks.append((fields[0], label))
            routes[node] = (api, yes[0]["to"], no[0]["to"], checks)
            break
    return routes


def export_entries(found, graph, trials, matrix):
    from .journeys import journey

    from .intents import interpret, lower

    ir = interpret(found, graph)
    bound = api_routes(graph, matrix)
    from .design_pipeline import slug

    lookup = {slug(k): k for k in graph["roles"]}
    docs = []
    proofs = []
    for t in trials:
        if not t["tests"] or not all(r["passed"] for r in t["tests"]):
            raise AnalysisError("JOURNEY_NOT_VERIFIED")
        root = t["root"]
        flow = deepcopy(t["document"]["flow"])
        setup = []
        api_tests = []
        ids = {k: _uid(root, k, "builder") for k in flow}
        emitted = {}
        for sid, state in flow.items():
            key = lookup[sid]
            role = graph["roles"][key]
            node = found[key]
            title = " ".join(
                (node.get("characters") or node.get("name") or role).split()
            )[:80]
            state.update(id=ids[sid], root=False)
            state["$title"] = f"{title} · {key}"
            state["$tags"] = []
            state["$localCustomActions"] = []
            for j, card in enumerate(state["$contentActions"]):
                if "action" in card:
                    card["action"]["$id"] = _uid(root, sid, str(j))
            if role == "input":
                state["$contentActions"].append(_input(root, sid))
            fallback = state["$defaultOutput"]
            if fallback:
                state["$defaultOutput"] = target(ids[fallback["stateId"]])
            edges = state["$conditionOutputs"]
            links = graph["arcs"].get(key, [])
            if edges and key in bound and slug(bound[key][0]) in ids:
                api, yes, no, checks = bound[key]
                branch = target(ids[slug(yes)])
                branch["conditions"] = [
                    dict(
                        source="context",
                        variable=v,
                        comparison="equals",
                        values=[value],
                    )
                    for v, value in checks
                ]
                branch["$id"] = _uid(root, sid, "http")
                branch["$connId"] = "con_1"
                state["$conditionOutputs"] = [branch]
                state["$defaultOutput"] = target(ids[slug(no)])
                for outcome in ["success", "invalid", "timeout", "error"]:
                    context = dict(checks)
                    context[checks[0][0]] = outcome
                    api_tests.append(
                        (
                            ids[sid],
                            ids[slug(yes if outcome == "success" else no)],
                            context,
                        )
                    )
            elif edges:
                if len(edges) != len(links):
                    raise AnalysisError("EXPORT_BRANCH_MISMATCH")
                variable = "route" + sid[2:]
                use_input = role == "bus" and all(
                    e.get("basis") != "status_label"
                    and "intenção" not in e["case"].lower()
                    and graph["roles"].get(e["to"]) in ("message", "input")
                    and not re.match(r"^\[(?!free text\])", e["case"], re.I)
                    for e in links
                )
                if role == "bus":
                    title = (
                        "Resposta do usuário"
                        if use_input
                        else "Roteamento por contexto"
                    )
                    state["$title"] = f"{title} · {key}"
                if use_input:
                    state["$contentActions"].append(_input(root, sid))
                else:
                    setup.append(
                        dict(
                            node=key,
                            kind="condition",
                            variable=variable,
                            values=[e["case"] for e in links],
                        )
                    )
                state["$defaultOutput"] = target("fallback")
                for i, (edge, link) in enumerate(zip(edges, links)):
                    literal = link.get("case")
                    if use_input:
                        literal = re.sub(
                            r"\s*\n\d{1,2}:\d{2}$", "", literal or ""
                        ).strip()
                        if re.fullmatch(r"\{\{[^{}]+\}\}", literal):
                            resource = "option" + sid[2:] + str(i)
                            setup.append(
                                dict(
                                    node=key,
                                    kind="option",
                                    resource=resource,
                                    source=literal,
                                )
                            )
                            literal = "{{resource." + resource + "}}"
                    if (
                        not literal
                        or ("{{" in literal and not literal.startswith("{{resource."))
                        or len(literal) > 240
                    ):
                        raise AnalysisError("EXPORT_BRANCH_UNRESOLVED")
                    if (
                        use_input
                        and literal.lower()
                        in ("inesperado", "unexpected", "[free text]")
                        and sum(
                            (e.get("case") or "").lower()
                            in ("inesperado", "unexpected", "[free text]")
                            for e in links
                        )
                        == 1
                    ):
                        state["$defaultOutput"] = target(ids[slug(link["to"])])
                        continue
                    condition = dict(
                        source="input" if use_input else "context",
                        comparison="equals",
                        values=[literal],
                    )
                    if not use_input:
                        condition["variable"] = variable
                    edge.update(target(ids[slug(link["to"])]))
                    edge["$id"] = _uid(root, sid, "edge" + str(i))
                    edge["$connId"] = "con_" + str(i + 1)
                    edge["conditions"] = [condition]
                state["$conditionOutputs"] = [e for e in edges if "$id" in e]
            if role in ("agent", "action", "api"):
                setup.append(dict(node=key, kind=role))
            if t["validation"]["tested_exits"].get(sid) == "return_context":
                state["$defaultOutput"] = dict(
                    stateId="{{state.previous.id}}",
                    typeOfStateId="variable",
                    **{"$invalid": False},
                )
                setup.append(dict(node=key, kind="previous_state"))
            emitted[ids[sid]] = state

        def standard(key, title):
            return {
                "id": key,
                "root": key == "onboarding",
                "$title": title,
                "$position": {
                    "top": "20px",
                    "left": "-340px" if key == "onboarding" else "-680px",
                },
                "$contentActions": [_input(root, key)],
                "$conditionOutputs": [],
                "$enteringCustomActions": [],
                "$leavingCustomActions": [],
                "$localCustomActions": [],
                "$inputSuggestions": [],
                "$invalid": False,
                "$invalidOutputs": False,
                "$invalidCustomActions": False,
                "$invalidContentActions": False,
                "$tags": [],
                "$defaultOutput": target(ids[slug(root)]),
            }

        emitted["onboarding"] = standard("onboarding", "Início")
        emitted["fallback"] = standard("fallback", "Exceções")
        global_actions = standard("global-actions", "Ações globais")
        global_actions.pop("$position")
        global_actions.pop("root")
        global_actions["$contentActions"] = []
        global_actions["$defaultOutput"] = target("fallback")
        document = dict(flow=emitted, globalActions=global_actions)
        exported = json.loads(_dump(document))
        checked = validate_layout(
            exported,
            tested_exits={
                ids[k]: v for k, v in t["validation"]["tested_exits"].items()
            },
        )
        if not checked["ok"]:
            raise AnalysisError("EXPORT_LAYOUT_INVALID")
        for sid, state in emitted.items():
            for e in state["$conditionOutputs"]:
                if any(
                    str(c.get("variable", "")).startswith("fixture")
                    for c in e["conditions"]
                ):
                    raise AnalysisError("EXPORT_FIXTURE")
        # Verify each source edge survives conversion, including fallback rewrites.
        edge_count = 0
        for old, new in ids.items():
            key = lookup[old]
            state = exported["flow"][new]
            expected = {ids[slug(e["to"])] for e in graph["arcs"].get(key, [])}
            links = state["$conditionOutputs"] + (
                [state["$defaultOutput"]] if state["$defaultOutput"] else []
            )
            actual = {
                e["stateId"]
                for e in links
                if e.get("typeOfStateId") == "state" and e["stateId"] != "fallback"
            }
            if actual != expected:
                raise AnalysisError("EXPORT_EDGE_LOST")
            edge_count += len(graph["arcs"].get(key, []))
        for start, end, context in api_tests:
            result = journey(
                exported,
                dict(
                    start=start,
                    stop_at=end,
                    context=context,
                    expected_path=[start, end],
                    expected_reason="checkpoint",
                ),
            )
            if not result["ok"]:
                raise AnalysisError("EXPORT_HTTP_PATH_FAILED")
        proofs.append(
            dict(
                entry=root,
                http_path_checks=len(api_tests),
                edge_checks=edge_count,
                sha256=digest(exported),
                states=len(emitted),
                setup=setup,
                warning_count=checked["warning_count"],
                warnings=checked["warnings"],
                nodes={lookup[k]: v for k, v in ids.items()},
            )
        )
        proofs[-1]["exit_nodes"] = {
            lookup[k]: v for k, v in t["validation"]["tested_exits"].items()
        }
        lower(exported, proofs[-1], ir, found)
        from .bindings4 import apply

        apply(exported, proofs[-1], graph.get("journey_rules", {}))
        docs.append(exported)
    return docs, proofs
