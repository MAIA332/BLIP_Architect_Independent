"""Offline, per-document quality checks. Never persist examples or reference secrets."""

from collections import Counter, defaultdict, deque
import re, json
from .graph import links, digest
from .builder import _flow, AnalysisError


def actions(s):
    yield from s.get("$enteringCustomActions", [])
    for c in s.get("$contentActions", []):
        if c.get("action"):
            yield c["action"]
    yield from s.get("$leavingCustomActions", [])


def waits(s):
    return any(
        "input" in c and not c["input"].get("bypass") for c in s["$contentActions"]
    )


def profile(doc):
    flow = _flow(doc)
    counts = Counter()
    messages = set()
    patterns = Counter()
    for s in flow.values():
        chain = []
        for a in [*actions(s), *s.get("$localCustomActions", [])]:
            t = a["type"]
            cfg = a.get("settings", {})
            if t == "SendMessage":
                t += ":" + str(cfg.get("type"))
                if isinstance(cfg.get("content"), str):
                    messages.add(digest(" ".join(cfg["content"].casefold().split())))
            chain.append(t)
            counts[t] += 1
        if chain:
            patterns[">".join(chain)[:300]] += 1
    return dict(
        states=len(flow),
        conditions=sum(len(s["$conditionOutputs"]) for s in flow.values()),
        waits=sum(map(waits, flow.values())),
        actions=dict(counts),
        patterns=patterns.most_common(30),
        text_hashes=sorted(messages),
    )


def benchmark(doc, human):
    a, b = profile(doc), profile(human)
    return dict(
        aligned=aligned_patterns(doc, human),
        candidate=a,
        reference=b,
        common_texts=len(set(a["text_hashes"]) & set(b["text_hashes"])),
        missing_actions=sorted(b["actions"].keys() - a["actions"].keys()),
        missing_patterns=[p for p, _ in b["patterns"] if p not in dict(a["patterns"])],
    )


def variables(obj):
    return set(
        re.findall(
            r"\{\{\s*([a-zA-Z0-9_@.\-]+)\s*\}\}", json.dumps(obj, ensure_ascii=False)
        )
    )


def dependencies(s):
    reads = set()
    writes = set()
    for a in actions(s):
        cfg = a.get("settings", {})
        refs = variables({k: v for k, v in cfg.items() if k != "source"}) | set(
            cfg.get("inputVariables") or []
        )
        reads.update(refs - writes)
        if a.get("conditions"):
            continue
        for key in [
            "outputVariable",
            "responseStatusVariable",
            "responseBodyVariable",
        ] + (["variable"] if a["type"] == "SetVariable" else []):
            if cfg.get(key):
                writes.add(cfg[key])
    for edge in links(s):
        reads.update(variables(edge) - writes)
        for c in edge.get("conditions", []):
            if (
                c.get("source") == "context"
                and c.get("variable")
                and c.get("comparison") not in ("exists", "notExists")
                and c["variable"] not in writes
            ):
                reads.add(c["variable"])
    return reads, writes


def audit(doc, proof=None):
    flow = _flow(doc)
    proof = proof or {}
    origin = proof.get("origin", {})
    issues = list(proof.get("issues", []))

    def add(i, msg):
        issues.append(dict(node=origin.get(i, i), reason=msg))

    root = next((k for k, v in flow.items() if v.get("root")), "onboarding")
    deps = {i: dependencies(s) for i, s in flow.items()}
    # Forward must-analysis. At joins, keep only definitions present on every path.
    available = {root: set()}
    q = deque([root])
    pred = Counter()
    nexts = {}
    if root not in flow:
        raise AnalysisError("ENTRY_MISSING")
    while q:
        i = q.popleft()
        after = available[i] | deps[i][1]
        for e in links(flow[i]):
            j = e.get("stateId")
            if j not in flow:
                continue
            update = after if j not in available else available[j] & after
            if available.get(j) != update:
                available[j] = update
                q.append(j)
    missing = defaultdict(list)
    for i, s in flow.items():
        if i not in available and i != "fallback":
            add(i, "Bloco sem caminho estático a partir da entrada.")
        for var in sorted(
            deps[i][0] - set(proof.get("optional_inputs", {}).get(i, []))
        ):
            base = var.split("@")[0]
            if base.startswith(
                ("input.", "contact.", "state.", "calendar.")
            ) or base in available.get(i, set()):
                continue
            missing[var].append(origin.get(i, i))
            if re.fullmatch("route[a-f0-9]{14}", var):
                add(
                    i,
                    "Qual regra determina “"
                    + s.get("$title", "").split(" · ")[0][:100]
                    + "”? Falta uma origem verificável.",
                )
            elif base.startswith("resource."):
                if base not in proof.get("deployment_inputs",{}).get(i,[]):
                    add(i, "Recurso externo a vincular: " + base[:100])
            else:
                add(i, "Variável sem definição garantida: " + base[:100])
        if re.match(r"^(setas?|varal|arrows?)\b", s.get("$title", ""), re.I):
            add(i, "Componente gráfico residual.")
        for a in actions(s):
            cfg = a.get("settings", {})
            if a.get("type") == "SendMessage" and re.search(
                r"\[[A-Za-z_][\w.-]*\]|\bQA_SLOT_", str(cfg.get("content", ""))
            ):
                add(i, "Marcador técnico em mensagem.")
        for e in links(s):
            if e.get("stateId") not in flow:
                add(i, "Destino dinâmico ou ausente. Verifique o ponto de retorno.")
        if not waits(s):
            nexts[i] = [e.get("stateId") for e in links(s)]
    # Remaining cycles after removing human input boundaries need a proven exit.
    for i in nexts:
        pred[i] += 0
        for j in nexts[i]:
            if j in nexts:
                pred[j] += 1
    q = deque(i for i in pred if not pred[i])
    while q:
        for j in nexts[q.popleft()]:
            if j in pred:
                pred[j] -= 1
                if not pred[j]:
                    q.append(j)
    if any(pred.values()):
        add(
            next(i for i in pred if pred[i]),
            "Possível ciclo automático sem nova entrada. Verifique a condição de saída.",
        )
    for x in proof.get("setup", []):
        if x["kind"] in ("agent", "action", "option"):
            issues.append(
                dict(node=x["node"], reason="Implementação pendente: " + x["kind"])
            )
    return dict(
        profile=profile(doc),
        missing=dict(missing),
        issues=issues,
        entry=root,
        reachable=len(available),
    )


def certify(doc, proof):
    from .journeys import journey
    from .portable import validate_layout

    data = audit(doc, proof)
    issues = data["issues"]
    flow = doc["flow"]
    exits = {proof["nodes"][k]: v for k, v in proof.get("exit_nodes", {}).items()}
    layout = validate_layout(doc, tested_exits=exits)
    if not layout["ok"]:
        issues.append(
            dict(node=data["entry"], reason="Estrutura inválida após normalização.")
        )
    # Only real input strings, never values injected into context or script outputs.
    scenarios = proof.get("scenarios", [])
    # Run each contact/calendar example at most once. No injected route values.
    mock_defaults, variants = proof.pop("mock_plan", ({}, []))
    scenarios = [{}] + scenarios
    queue = deque([([x.get("initial_input", "oi")], x) for x in scenarios[:48]])
    visited = set()
    mocked = set()
    covered = set()
    traces = []
    attempted = set()
    success = 0
    while queue and len(traces) < 320:
        inputs, scenario = queue.popleft()
        fingerprint = digest([inputs, scenario])
        if fingerprint in visited:
            continue
        visited.add(fingerprint)
        try:
            env = (
                {
                    "contact.identity": "test@example.invalid",
                    "contact.name": "Test",
                    "contact.phoneNumber": proof.get("test_area_code", "00")
                    + "9"
                    + "0" * 8,
                    "input.message.id": "example",
                    "calendar.datetime": "2024-01-01T00:00:00Z",
                }
                if mock_defaults
                else {}
            )
            if scenario.get("without_phone"):
                env.pop("contact.phoneNumber", None)
            env.update(scenario.get("contact", {}))
            res = journey(
                doc,
                dict(
                    inputs=inputs,
                    strict=True,
                    context=env,
                    epoch=scenario.get("epoch", 1704067200000),
                    mocks={**mock_defaults, **scenario.get("override", {})},
                ),
            )
            path = res["trace"]
            calls = [e["action"].split(":")[0] for e in res["events"] if "status" in e]
            reason = res["reason"]
        except (AnalysisError, KeyError, TypeError, ValueError) as exc:
            path = []
            calls = []
            reason = str(exc)[:80]
        traces.append(
            dict(
                reason=reason,
                steps=len(path),
                last=path[-1] if path else None,
                http=[proof["origin"].get(x, x) for x in calls],
                nodes=[proof["origin"].get(x, x) for x in path],
                scenario=digest(scenario),
                input_count=len(inputs),
            )
        )
        covered.update(path)
        for key, provider in variants:
            if (
                key.split(":")[0] in calls
                and (key, digest(provider), scenario.get("initial_input")) not in mocked
            ):
                mocked.add((key, digest(provider), scenario.get("initial_input")))
                queue.append(
                    (
                        inputs,
                        dict(
                            scenario,
                            override={**scenario.get("override", {}), key: provider},
                        ),
                    )
                )
        if "fallback" in path:
            continue
        if reason == "terminal" and path and exits.get(path[-1]) == "end":
            success += 1
        response_path = (
            tuple(
                (e.get("action"), str(e.get("status")))
                for e in res["events"]
                if "status" in e
            )
            if path
            else ()
        )
        attempt = (
            path[-1] if path else None,
            response_path,
            scenario.get("initial_input"),
            bool(scenario.get("without_phone")),
        )
        if reason == "abandoned" and path and attempt not in attempted:
            queue.append((inputs + ["sample"], scenario))
            if scenario.get("without_phone"):
                queue.append(
                    (
                        inputs
                        + [proof.get("test_area_code", "00") + "9" + "0" * 7 + "1"],
                        scenario,
                    )
                )
            attempted.add(attempt)
            candidates = [flow[path[-1]]]
            default = (flow[path[-1]].get("$defaultOutput") or {}).get("stateId")
            if default in flow:
                candidates.append(flow[default])
            for edge in (e for s in candidates for e in s["$conditionOutputs"]):
                for c in edge.get("conditions", []):
                    if c["comparison"] == "equals":
                        for value in c["values"][:12]:
                            queue.append((inputs + [value], scenario))

    if queue:
        issues.append(
            dict(
                node=data["entry"],
                reason="Limite de jornadas atingido. Revise as alternativas não exercitadas.",
            )
        )
    required = set(flow) - {"fallback"}
    for t in traces:
        if t["reason"] not in ("terminal", "abandoned", "handoff"):
            issues.append(
                dict(
                    node=proof["origin"].get(t["last"], data["entry"]),
                    reason="Execução interrompida: " + t["reason"],
                )
            )
    if not success or required - covered:
        issues.append(
            dict(
                node=data["entry"],
                reason=f"Jornada incompleta desde a entrada. {len(required-covered)} blocos sem execução.",
            )
        )
    data.update(
        journeys=traces,
        covered=len(covered & required),
        required=len(required),
        successful=success,
    )
    return data


def aligned_patterns(candidate, reference):
    """Match only unique visible copies, never infer permission to import code."""

    def index(doc):
        states = _flow(doc)
        lookup = defaultdict(set)
        for key, s in states.items():
            for act in actions(s):
                if act["type"] != "SendMessage":
                    continue
                val = act.get("settings", {}).get("content")
                if isinstance(val, dict):
                    val = val.get("text")
                if isinstance(val, str) and len(val.strip()) >= 12:
                    lookup[digest(" ".join(val.split()).casefold())].add(key)
        return states, lookup

    a, x = index(candidate)
    b, y = index(reference)
    matches = []
    for h in sorted(x.keys() & y.keys()):
        if len(x[h]) != 1 or len(y[h]) != 1:
            continue
        left = next(iter(x[h]))
        right = next(iter(y[h]))

        def describe(s):
            return dict(
                input=waits(s),
                branches=len(s["$conditionOutputs"]),
                actions=[i["type"] for i in actions(s)][:40],
            )

        before, after = describe(a[left]), describe(b[right])
        matches.append(
            dict(
                node=left,
                reference=right,
                evidence=h,
                differences=[k for k in before if before[k] != after[k]],
                suggested_pattern=after,
            )
        )
    return matches
