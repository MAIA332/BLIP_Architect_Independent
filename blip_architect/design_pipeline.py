"""Deterministic design compiler. UI labels never authorize scripts, API writes or publication."""

import hashlib, re, json
from collections import defaultdict, deque, Counter
from .builder import AnalysisError
from .figma_generate import generate_from_figma

VAR = r"[A-Za-z][A-Za-z0-9_]{0,79}"
RECIPES = {
    "digits": r'function run(value) { return String(value == null ? "" : value).replace(/\D/g, ""); }',
    "trim": 'function run(value) { return String(value == null ? "" : value).trim(); }',
    "lower": 'function run(value) { return String(value == null ? "" : value).trim().toLowerCase(); }',
    "parseJson": 'function run(value) { try { return typeof value === "string" ? JSON.parse(value) : value; } catch (e) { return null; } }',
}


def slug(uid):
    return "s_" + hashlib.sha256(uid.encode()).hexdigest()[:14]


def nodes(root):
    found = {}
    parents = {}
    groups = {}
    frames = []
    roles = {}

    def walk(n, parent, bot):
        if n.get("visible") is False:
            return
        uid = n["id"]
        if uid in found or len(found) > 18000:
            raise AnalysisError("DESIGN_NODE_INVALID")
        found[uid] = n
        parents[uid] = parent
        name = n.get("name", "")
        m = re.fullmatch(
            r"(?i)(bot|subbot|router|human|exception)[: ]+([a-z][a-z0-9_-]{0,64})",
            name.strip(),
        )
        if m:
            bot = m[2]
            roles[bot] = {"bot": "main", "subbot": "custom"}.get(
                m[1].lower(), m[1].lower()
            )
        groups[uid] = bot
        if n["type"] in ("FRAME", "GROUP", "INSTANCE", "SHAPE_WITH_TEXT", "COMPONENT"):
            frames.append(uid)
        for child in n.get("children", []):
            walk(child, uid, bot)

    walk(root, None, "main")
    return found, parents, groups, frames, roles


def actions(attrs, catalog, issues, uid, api_log):
    items = []

    def need(msg):
        issues.append(dict(node=uid, reason=msg))

    for key, value in attrs.get("variables", {}).items():
        if not re.fullmatch(VAR, key) or not isinstance(value, str) or len(value) > 512:
            raise AnalysisError("VARIABLE_INVALID")
        items.append(dict(type="SetVariable", settings=dict(variable=key, value=value)))
    for script in attrs.get("scripts", []):
        if (
            script["recipe"] not in RECIPES
            or not re.fullmatch(VAR, script["output"])
            or not re.fullmatch(r"[a-zA-Z][\w.]{0,80}", script["input"])
        ):
            raise AnalysisError("SCRIPT_RECIPE_INVALID")
        items.append(
            dict(
                type="ExecuteScript",
                settings=dict(
                    source=RECIPES[script["recipe"]],
                    function="run",
                    inputVariables=[script["input"]],
                    outputVariable=script["output"],
                ),
            )
        )
    for spec in attrs.get("apis", []):
        match = [
            r
            for r in catalog
            if (spec.get("id") and r.get("id") == spec["id"])
            or (
                not spec.get("id")
                and spec.get("path")
                and (r.get("method"), r.get("path"))
                == (spec.get("method"), spec["path"])
            )
        ]
        entry = dict(node=uid, matched=len(match) == 1)
        api_log.append(entry)
        if len(match) != 1:
            need("API_MISSING_OR_AMBIGUOUS")
            continue
        r = match[0]
        entry.update(id=r["id"], method=r.get("method"))
        if not r.get("path") or r.get("method") not in ("GET", "HEAD"):
            need("API_REQUIRES_APPROVED_CONTRACT")
            continue
        resource = spec.get("resource", "")
        if not re.fullmatch(VAR, resource):
            need("BIND_HTTPS_RESOURCE")
            continue
        suffix = hashlib.sha256(r["id"].encode()).hexdigest()[:8]
        items.append(
            dict(
                type="ProcessHttp",
                settings=dict(
                    method=r["method"],
                    uri="{{resource." + resource + "}}",
                    headers={},
                    responseStatusVariable="status" + suffix,
                    responseBodyVariable="result" + suffix,
                ),
            )
        )
        entry.update(resource=resource, compiled=True)
    if attrs.get("desk"):
        team = attrs["desk"]
        if not isinstance(team, str) or not re.fullmatch(r"[\w .-]{1,80}", team):
            raise AnalysisError("DESK_TEAM_INVALID")
        items.extend(
            [
                dict(type="MergeContact", settings=dict(extras={"Team": team})),
                dict(type="ForwardToAgent", settings={}),
            ]
        )
    return items


def merge_parts(args):
    combined = {}
    for part in list(args.get("_server_fragments", {}).values()) + [args]:
        for key in ("overrides", "roles", "edges", "ignore", "links"):
            target = combined.setdefault(key, {})
            for uid, val in part.get(key, {}).items():
                if uid in target and val != target[uid]:
                    raise AnalysisError("DESIGN_CONFLICT:" + str(uid)[:50])
                target[uid] = val
    return {**args, **combined}


def examples(spec):
    # Bounded traversal of literal choices. Unknown data and external effects require fixtures.
    cases = []
    for bot in spec:
        states = {st["id"]: st for st in bot["states"]}
        queue = deque([(bot["start"], [], [])])
        seen = set()
        while queue and len(cases) < 100 and len(seen) < 2000:
            uid, trace, inputs = queue.popleft()
            if uid in trace or len(trace) >= 58:
                continue
            st = states[uid]
            if st["actions"]:
                continue
            path = trace + [uid]
            if st["terminal"]:
                cases.append(dict(bot=bot["id"], inputs=inputs, expected_path=path))
                continue
            if uid in seen:
                continue
            seen.add(uid)
            values = set()
            for t in st["transitions"]:
                rules = t["conditions"]
                if (
                    len(rules) != 1
                    or rules[0].get("source", "input") != "input"
                    or rules[0]["comparison"] != "equals"
                    or not rules[0].get("values")
                ):
                    break
                values.update(rules[0]["values"])
                queue.append((t["to"], path, inputs + [rules[0]["values"][0]]))
            else:
                if st.get("fallback"):
                    other = "?"
                    while other in values:
                        other += "?"
                    queue.append(
                        (
                            st["fallback"],
                            path,
                            inputs + ([other] if st["input"] else []),
                        )
                    )
    return cases


def run(doc, args):
    from .portable import exports

    if args.get('_server_review'):
        from .review_choices import compile_review
        return compile_review(doc,dict(args['_server_review'],reference=args.get('_server_reference'),catalog=args.get('_server_catalog',[])))
    if 'scope_id' in args:
        from .sections import scope_snapshot
        sub=scope_snapshot(doc,args['scope_id'])
        subset=run(sub,{k:v for k,v in args.items() if k!='scope_id'})
        subset['artifact_map']['scope_id']=args['scope_id']
        for key in ('documents','document','generated'):
            subset.pop(key,None)
        subset.update(scope_id=args['scope_id'],delivery_ready=False,diagnostic_only=True)
        if sub.get('reader')=='FIG4':
            from .semantics import diagnose
            return diagnose(sub,args,subset)
        return subset
    args = merge_parts(args)
    if args["pipeline"] not in ("plan", "build"):
        raise AnalysisError("PIPELINE_STAGE_INVALID")
    found, parents, groups, frames, roles = nodes(doc["document"])
    graph = doc.get("graph")
    if not graph:
        raise AnalysisError("DEEP_SOURCE_REQUIRED")
    from .sections import examine, END
    override = args.get("overrides", {})
    ignore = args.get("ignore", {})
    if any(i not in found for i in [*override, *ignore]) or any(
        not isinstance(reason, str) or not reason.strip() for reason in ignore.values()
    ):
        raise AnalysisError("SOURCE_OVERRIDE_INVALID")
    issues = []
    mapped = {}
    api_log = []
    variables = set()
    bots = defaultdict(list)
    inbound = set()
    routes = []
    labels = defaultdict(list)

    def ancestors(uid):
        while uid:
            yield uid
            uid = parents.get(uid)

    def issue(uid, msg):
        issues.append(dict(node=uid, reason=msg))

    frame_set = set(frames)
    explicit = set(override) | {
        i
        for i in frames
        if re.match(
            r"(?i)^(estado|state|início|inicio|fim|start|terminal|menu|P\s+\d)[ :.-]|^(menu|fim|start|terminal)$",
            found[i].get("name", ""),
        )
    }
    for e in graph["edges"]:
        for uid in (e["source"], e["target"]):
            if uid in frame_set:
                explicit.add(uid)
    notes=[]
    for uid, n in found.items():
        if not n.get("characters", "").strip() or n["type"] == "CONNECTOR":
            continue
        path = list(ancestors(uid))
        if any(x in ignore for x in path):
            continue
        target = next((i for i in path if i in explicit), None)
        if not target:
            target = next(
                (
                    i
                    for i in path
                    if i in frame_set
                    and not re.match(
                        r"(?i)^(bot|subbot|router|human|exception)[: ]",
                        found[i].get("name", ""),
                    )
                ),
                None,
            )
        if not target:
            issue(uid, "UNASSIGNED_TEXT")
            continue
        # Preserve documentation as evidence, never synthesize a chat message from it.
        if target not in explicit and re.match(
                r"(?i)^(?:t[ií]tulo|subt[ií]tulo|cabeçalho|header|title|observaç[aã]o|annotation|nota|note)\b",
                found[target].get("name","")):
            notes.append(dict(node=target,text=uid))
            continue
        labels[target].append(uid)
    for uid in sorted(explicit - set(labels) - set(ignore)):
        if uid in frame_set or uid in override:
            if END.fullmatch(found[uid].get("name","").strip()) and uid not in override:
                labels[uid]=[]
            else:
                issue(uid, "STATE_WITHOUT_VISIBLE_TEXT")
    part_index = {p["id"]: idx for idx, p in enumerate(doc.get("parts", []))}
    for uid, ids in labels.items():
        n = found[uid]
        attrs = dict(override.get(uid, {}))
        chosen = attrs.get("text_node_ids", ids)
        if (not chosen and ids) or len(set(chosen)) != len(chosen) or not set(chosen) <= set(ids):
            raise AnalysisError("STATE_TEXT_INVALID")
        name = n.get("name", "")
        bot = attrs.get("bot", groups[uid])
        if bot not in roles:
            roles[bot] = "main" if bot == "main" else "custom"
        text = "\n".join(found[t]["characters"] for t in ids)
        variables.update(re.findall(r"\{\{([\w.@-]+)\}\}", text))
        if (
            re.search(
                r"(?i)atendimento humano|transferir para (?:um )?atendente|\bdesk\b",
                name + " " + text,
            )
            and not attrs.get("desk")
            and not attrs.get("message_only")
        ):
            issue(uid, "DESK_TEAM_REQUIRED")
        detected = re.findall(
            r"\b(GET|POST|PUT|PATCH|DELETE|HEAD)\s+(/[^\s?#]*)", name + "\n" + text
        )
        if detected and not attrs.get("apis") and not attrs.get("message_only"):
            attrs["apis"] = [dict(method=m, path=p) for m, p in detected]
        state = dict(
            id=attrs.get("id", slug(uid)),
            figma_node_id=uid,
            text_node_ids=chosen,
            transitions=[],
            actions=actions(
                attrs, args.get("_server_catalog", []), issues, uid, api_log
            ),
            terminal=bool(
                attrs.get("terminal", False)
                or re.match(r"(?i)^(fim|terminal|end)\b", name.strip())
            ),
            input=attrs.get("input", True),
        )
        mapped[uid] = (bot, state)
        bots[bot].append(state)
    from .spatial import resolve
    graph, spatial = resolve(graph,found,parents,mapped,args)
    proof = []
    extra = []
    for via, binding in args.get("links", {}).items():
        if (
            via not in found
            or binding.get("source") not in found
            or binding.get("target") not in found
        ):
            raise AnalysisError("LINK_EVIDENCE_MISSING")
        extra.append(
            dict(
                kind="reviewed",
                via=via,
                source=binding["source"],
                target=binding["target"],
                label=binding.get("value", ""),
            )
        )
    unsure = {id(e) for e in graph["ambiguous"]}
    for edge in graph["edges"] + graph["ambiguous"] + extra:
        via = edge["via"]
        if via in ignore:
            continue
        fix = (
            args.get("edges", {}).get(via, {})
            if edge["kind"] != "reviewed"
            else args["links"][via]
        )
        if (
            id(edge) in unsure
            or edge.get("kind") == "geometry"
            or edge.get("target") not in found
            or edge.get("source") not in found
        ) and not (fix.get("source") and fix.get("target")):
            issue(via, "AMBIGUOUS_DIRECTION")
            continue
        a, b = [
            next((p for p in ancestors(fix.get(k, edge.get(k))) if p in mapped), None)
            for k in ("source", "target")
        ]
        if not a or not b:
            issue(via, "UNMAPPED_ENDPOINT")
            continue
        bot, st = mapped[a]
        other, end = mapped[b]
        label = str(fix.get("value", edge.get("label") or "")).strip()
        if not label and edge["kind"] == "interaction" and via != a:
            label = found[via].get("characters", "").strip()
        proof.append(
            dict(
                via=via,
                source=a,
                target=b,
                kind=edge["kind"],
                resolved=bool(fix),
                rule_sha256=hashlib.sha256(
                    json.dumps([label, fix], sort_keys=True).encode()
                ).hexdigest(),
            )
        )
        if bot != other:
            if not label:
                issue(via, "BOT_TRIGGER_REQUIRED")
                continue
            routes.append({"from": bot, "to": other, "trigger": label})
            continue
        inbound.add(b)
        if fix.get("conditions"):
            st["transitions"].append(dict(to=end["id"], conditions=fix["conditions"]))
        elif label.casefold() in (
            "fallback",
            "inválida",
            "invalida",
            "default",
            "else",
        ) or fix.get("fallback"):
            if "fallback" in st:
                issue(via, "DUPLICATE_FALLBACK")
            st["fallback"] = end["id"]
        elif label:
            st["transitions"].append(
                dict(
                    to=end["id"], conditions=[dict(comparison="equals", values=[label])]
                )
            )
        elif fix.get("automatic") or (edge.get("sequential") and not fix and not st.get("terminal")):
            if "fallback" in st:
                issue(via,"DUPLICATE_FALLBACK")
                continue
            st.update(input=False, fallback=end["id"])
        else:
            issue(via, "CONDITION_REQUIRED")
    spec = []
    for bot, states in bots.items():
        starts = [
            st
            for st in states
            if override.get(st["figma_node_id"], {}).get("start")
            or re.match(
                r"(?i)^(start|início|inicio)\b",
                found[st["figma_node_id"]].get("name", ""),
            )
        ]
        starts = starts or [st for st in states if st["figma_node_id"] not in inbound]
        if len(starts) != 1:
            issue(bot, "START_REQUIRED")
        for st in states:
            uid = st["figma_node_id"]
            if not st["terminal"] and not st["transitions"] and not st.get("fallback"):
                issue(uid, "TERMINAL_OR_EXIT_REQUIRED")
            if st["terminal"]:
                st["input"] = False
            keys = [
                json.dumps(t["conditions"], sort_keys=True) for t in st["transitions"]
            ]
            if len(set(keys)) != len(keys):
                issue(uid, "DUPLICATE_CONDITION")
        spec.append(
            dict(
                id=bot,
                role=args.get("roles", {}).get(bot, roles[bot]),
                start=starts[0]["id"] if starts else "",
                states=states,
            )
        )
    if len(spec) > 1:
        for role in ("router", "human", "exception"):
            if not any(bot["role"] == role for bot in spec):
                issue("root", "ROLE_REQUIRED_" + role.upper())
    if not spec:
        issue("root", "NO_STATES")
    mapping = dict(bots=spec, routes=routes)
    index = [
        dict(
            node=i,
            bot=b,
            state=s["id"],
            texts=s["text_node_ids"],
            actions=[a["type"] for a in s["actions"]],
        )
        for i, (b, s) in mapped.items()
    ]
    for i in index + issues:
        i["part"] = next(
            (part_index[p] for p in ancestors(i["node"]) if p in part_index), None
        )
    metrics = dict(
        frames=len(frames),
        states=len(index),
        bots=len(spec),
        transitions=len(proof),
        ambiguous=len(issues),
        apis=len(api_log),
        matched=sum(x["matched"] for x in api_log),
        compiled=0,
        validated=0,
        journeys=0,
        passed=0,
        coverage=0,
    )
    offset = args.get("offset", 0)
    if type(offset) != int or offset < 0:
        raise AnalysisError("OFFSET_INVALID")
    metrics["text_nodes"] = sum(len(x["texts"]) for x in index)
    metrics["excluded"] = len(ignore)
    metrics["visible_texts"] = sum(
        1
        for n in found.values()
        if n.get("characters", "").strip() and n["type"] != "CONNECTOR"
    )
    metrics["text_coverage"] = round(
        100 * metrics["text_nodes"] / max(1, metrics["visible_texts"]), 2
    )
    metrics["visual_failures"] = sum(
        1 for v in doc.get("visual", {}).values() if v.get("error")
    )
    metrics["spatial_elements"]=len(spatial)
    metrics["spatial_contacts"]=sum("target" in x for x in spatial)
    metrics["spatial_segments"]=sum(x["status"]=="segment" for x in spatial)
    metrics["spatial_resolved"]=sum(x["status"]=="inferred" for x in spatial)
    metrics["spatial_review"]=sum(x["status"]=="review" for x in spatial)
    metrics["spatial_transitions"]=sum(x["kind"]=="spatial" for x in proof)
    metrics["context_notes"]=len(notes)
    metrics["scanned_parts"] = len(doc.get("parts", []))
    # Partition findings by page. A heading is never a bot selection policy.
    sections=examine(doc,found,parents,spatial,args["pipeline"]=="build") if spatial else []
    pages={x["id"]:dict(id=x["id"],name=x.get("name","")[:100],states=0,issues=0)
           for x in doc["document"].get("children",[]) if x["type"] in ("CANVAS","PAGE")}
    for label,rows in (("states",index),("issues",issues)):
        for item in rows:
            page=next((key for key in ancestors(item["node"]) if key in pages),None)
            if page:
                pages[page][label]+=1
    tested=[s for s in sections if s.get("validated")]
    metrics.update(section_routes=len(sections), section_passed=len(tested),
                   section_states=sum(s["states"] for s in tested))
    active_pages=[x["id"] for x in pages.values() if x["states"]]
    if len(active_pages)>1 and any(r.get("kind")=="geometry" for r in doc["graph"]["ambiguous"]):
        if not all(i in override and override[i].get("bot") for i in mapped):
            issue("root","PAGE_SCOPE_REQUIRED")
    metrics["ambiguous"]=len(issues)
    blockers=dict(Counter(x["reason"] for x in issues))
    result = dict(
        ok=True,
        metrics=metrics,
        ready_to_compile=not issues,
        delivery_ready=False,
        blockers=blockers,
        pages=list(pages.values())[:30],
        independent_tests=sections[:24],
        issues=issues[offset : offset + 30],
        index=index[offset : offset + 30],
        spatial=spatial[offset:offset+30],
        next_offset=offset + 30 if offset + 30 < max(len(issues), len(index),len(spatial)) else None,
        variables=sorted(variables),
        apis=api_log,
        publication_ready=False,
        effects_executed=False,
        artifact_map=dict(
            spatial=spatial,
            context_notes=notes, independent_tests=sections, pages=list(pages.values()), blockers=blockers,
            states=index,
            edges=proof,
            apis=api_log,
            issues=issues,
            excluded=list(ignore),
            version=doc.get("version"),
        ),
    )
    if args["pipeline"] == "plan":
        result.pop("delivery_ready", None)
        if args.get("audit_pages") is True and doc.get("reader") and doc.get("graph"):
            from .source_review import review
            return review(doc,result,args)
        return result
    if issues:
        return {**result, "ok": False, "error": "DESIGN_RESOLUTION_REQUIRED",
                "next":"Revisar os grupos em blockers por página. Os testes independentes não representam o fluxo integral."}
    try:
        built = generate_from_figma(doc, mapping)["generated"]
        out = exports(built["flows"])
    except AnalysisError as exc:
        return {**result, "ok": False, "error": str(exc)[:250]}
    metrics.update(
        compiled=sum(len(f) for f in built["flows"].values()),
        validated=len(proof) - len(routes),
    )
    metrics["coverage"] = round(100 * metrics["compiled"] / max(1, len(index)), 2)
    checks = []
    from .journeys import journey
    cases = args.get("journeys") or examples(spec)
    if len(cases) > 100:
        raise AnalysisError("JOURNEY_LIMIT")
    for case in cases:
        try:
            if not case.get("expected_path"):
                raise AnalysisError("EXPECTED_PATH_REQUIRED")
            test = journey(
                {"flow": built["flows"][case.get("bot", spec[0]["id"])]}, case
            )
            checks.append({k: test[k] for k in ("ok", "reason", "trace")})
        except (KeyError, ValueError, TypeError) as exc:
            checks.append(dict(ok=False, reason=str(exc)[:120]))
    metrics.update(journeys=len(checks), passed=sum(x["ok"] for x in checks))
    result["artifact_map"].update(
        checks=checks, metrics=metrics, topology=built["topology"]
    )
    result.update(
        checks=checks,
        topology=built["topology"],
        manual_setup=["Conferir bindings HTTPS, Desk, roteador e canal no tenant."],
    )
    if metrics["passed"] != len(checks):
        return {**result, "ok": False, "error": "JOURNEY_FAILED"}
    tested_bots={case.get("bot", spec[0]["id"]) for case in cases}
    result["untested_bots"]=sorted(set(built["flows"])-tested_bots)
    result["simulation_pending"] = bool(result["untested_bots"])
    result["delivery_ready"] = bool(checks and not result["simulation_pending"] and not issues and metrics["compiled"] == len(index) > 0 and metrics["passed"] == metrics["journeys"])
    from .quality import audit
    checks4=[audit({"flow":flow}) for flow in built["flows"].values()]
    result["artifact_map"]["quality"]=checks4
    if any(x["issues"] for x in checks4):
        result["delivery_ready"]=False
    return {**result, **out}
