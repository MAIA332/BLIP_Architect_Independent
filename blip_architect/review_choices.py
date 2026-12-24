"""Human adjudication for a single snapshot. No external effects."""

import re
from collections import Counter
from .semantics import analyze, exercise, norm
from .builder import AnalysisError

LABELS = {
    "VERIFY_QUEUE_BINDING": ("Filas", "Confirme a equipe de destino."),
    "VERIFY_API_BINDING": ("APIs", "Confira método e rota. Não inclua credenciais."),
    "VERIFY_RETURN_CONTEXT": (
        "Retornos",
        "Confirme como retomar o contexto de origem.",
    ),
    "CHECK_HANDOFF_INTENT": (
        "Atendimento",
        "O texto oferece ou encaminha ao atendimento?",
    ),
    "WIRE_ORIGIN_REQUIRED": (
        "Trajetos",
        "Escolha a origem desta seta ou descarte a seta sobreposta.",
    ),
    "REDIRECT_TARGET_REQUIRED": (
        "Trajetos",
        "Selecione o destino do redirecionamento.",
    ),
    "SUCCESSOR_REQUIRED": (
        "Trajetos",
        "Selecione a etapa seguinte ou confirme o encerramento.",
    ),
    "DIRECTION_REVIEW": ("Trajetos", "Confirme o destino da seta."),
}
TARGETS = {
    "SUCCESSOR_REQUIRED",
    "DIRECTION_REVIEW",
    "REDIRECT_TARGET_REQUIRED",
    "WIRE_ORIGIN_REQUIRED",
}


def form(page, found, m, audit, ops=()):
    rows = [i for i in audit if i["status"] == "review" and i.get("role") != "api"]
    for node, kind in m["roles"].items():
        if kind == "api" and node not in m["aliases"]:
            rows.append(
                dict(
                    node=node,
                    basis="VERIFY_API_BINDING",
                    reason="API_MISSING_OR_AMBIGUOUS",
                )
            )
    if (
        not rows
        or not m["starts"]
        or len(rows) > 150
        or any(i["basis"] not in LABELS for i in rows)
    ):
        return
    roles = m["roles"]

    def label(k):
        n = found[k]
        return " ".join((n.get("name", "") + " · " + n.get("characters", "")).split())[
            :125
        ]

    nodes = {
        k: label(k)
        for k, v in roles.items()
        if v not in ("reference", "documentation") and k not in m["aliases"]
    }
    items = []
    for r in rows:
        k, code = r["node"], r["basis"]
        category, prompt = LABELS[code]
        n = found[k]
        evidence = " ".join((n.get("characters") or n.get("name", "")).split())[:500]
        before = [j for j, row in m["arcs"].items() if any(e["to"] == k for e in row)]
        binding = m["bindings"].get(k, {})
        item = dict(
            id=k + "|" + r["reason"],
            node=k,
            category=category,
            title=prompt,
            evidence=evidence,
            basis=code,
            context=[j for j in before if j in nodes][:6],
            options={},
            suggestion="",
        )
        if code in TARGETS:
            item["pool"] = "nodes"
            item["exclude"] = k
            if code == "SUCCESSOR_REQUIRED":
                item["options"]["@end"] = "Encerrar o fluxo"
            if code == "WIRE_ORIGIN_REQUIRED":
                item["options"]["@ignore"] = "Ignorar seta sem origem"
                item["pool"] = "origins"
        elif code == "VERIFY_RETURN_CONTEXT":
            item.update(
                pool="nodes",
                exclude=k,
                options={"@previous": "Retomar a etapa anterior da sessão"},
                suggestion="@previous",
            )
        elif code == "CHECK_HANDOFF_INTENT":
            item.update(
                options={
                    "offer": "Oferecer atendimento sem transferir",
                    "transfer": "Encaminhar ao atendimento humano",
                },
                suggestion="offer" if "ofere" in norm(evidence) else "",
            )
        else:
            item.update(
                text=True,
                suggestion=binding.get("queue")
                or (
                    binding["method"] + " " + binding["path"]
                    if binding.get("method")
                    else ""
                ),
            )
        if code == "VERIFY_API_BINDING":
            from .integration import suggest

            suggest(item, ops)
        items.append(item)
    if len({i["id"] for i in items}) != len(items):
        return
    from .review_scene import decorate

    group = dict(
        id=page["id"],
        preview=True,
        label=page["name"][:140],
        items=items,
        pools=dict(
            nodes=nodes,
            origins={
                k: v
                for k, v in nodes.items()
                if roles[k] in ("message", "input", "anchor", "agent", "action")
            },
        ),
    )

    return decorate(group, found, m)


def compile_review(doc, payload):
    from .design_pipeline import run, nodes
    from .sections import scope_snapshot
    from .semantics import reconcile
    from .integration import inventory, compile_bindings

    ref = payload.get("reference") or {}
    ops = inventory(ref, payload.get("catalog", []))
    uid = payload["group"]
    scoped = scope_snapshot(doc, uid)
    found, parents, *_ = nodes(scoped["document"])
    m = analyze(found, parents, scoped["graph"])
    raw = run(scoped, dict(pipeline="plan"))["artifact_map"]["issues"]
    schema = form(scoped["document"]["children"][0], found, m, reconcile(m, raw), ops)
    answers = payload["answers"]
    preview = payload.get("preview") is True
    allowed = {i["id"] for i in schema["items"]} if schema else set()
    if (
        not schema
        or not answers.keys() <= allowed
        or (not preview and answers.keys() != allowed)
    ):
        raise AnalysisError("REVIEW_CHANGED")
    changes = {}
    config = {}
    ignored = set()
    ends = set()
    errors = []
    for item in schema["items"]:
        k, code = item["node"], item["basis"]
        answer = answers.get(item["id"], {})
        if preview and answer.get("status") != "approved":
            continue
        value = answer["value"]
        if answer.get("status") != "approved" or not value or value == k:
            raise AnalysisError("REVIEW_INCOMPLETE")
        if value in item.get("blocked", []):
            raise AnalysisError("REVIEW_CYCLE")
        if (
            not item.get("text")
            and value not in item["options"]
            and value not in schema["pools"].get(item.get("pool"), {})
        ):
            raise AnalysisError("REVIEW_INVALID_CHOICE")
        if code == "VERIFY_API_BINDING":
            if (
                not re.fullmatch(
                    r"(GET|POST|HEAD|PATCH|PUT|DELETE) /[a-zA-Z0-9._/{}/:-]+", value
                )
                or ".." in value
                or "//" in value
            ):
                errors.append(k + " · Use MÉTODO /rota sem parâmetros.")
            else:
                method, path = value.split(" ", 1)
                config[k] = dict(method=method, path=path)
        elif code == "VERIFY_QUEUE_BINDING":
            if len(value) > 120:
                errors.append(k + " · Nome de fila longo demais.")
            config[k] = dict(queue=value)
        elif code == "CHECK_HANDOFF_INTENT":
            config[k] = dict(intent=value)
            if value == "transfer":
                ends.add(k)
        elif value == "@previous":
            config[k] = {"return": "previous"}
        elif value == "@end":
            ends.add(k)
        elif value == "@ignore":
            ignored.add(k)
        else:
            src, dst = (value, k) if code == "WIRE_ORIGIN_REQUIRED" else (k, value)
            if src in changes or (src != k and len(m["arcs"].get(src, [])) > 1):
                errors.append(src + " · Origem com saídas conflitantes.")
            changes[src] = [dict(to=dst)]
    if set(changes) & (ends | ignored) or any(
        e[0]["to"] in ignored for e in changes.values()
    ):
        errors.append("Conflito entre etapas encerradas, descartadas e conectadas.")
    checked = analyze(found, parents, scoped["graph"], changes)
    for k in ends | ignored:
        checked["arcs"].pop(k, None)
        checked["pending"].pop(k, None)
        checked["roles"][k] = "end" if k in ends and k not in config else "checkpoint"
    checked["bindings"].update(config)
    for k in config:
        if checked["pending"].get(k) in ("API_UNDEFINED", "QUEUE_UNNAMED"):
            checked["pending"].pop(k)
    matrix, plans, faults = compile_bindings(config, ops)
    errors.extend(faults)
    checked["actions"] = plans
    for k, reason in checked["pending"].items():
        errors.append(k + " · " + reason)
    for start in changes:
        seen = set()
        current = start
        while len(checked["arcs"].get(current, [])) == 1:
            if current in seen:
                errors.append(
                    start
                    + " · Ciclo sem saída na etapa "
                    + current
                    + ". Escolha um destino diferente."
                )
                break
            seen.add(current)
            current = checked["arcs"][current][0]["to"]
    trials = []
    if not errors and not preview:
        try:
            trials = exercise(found, checked)
            if not trials or len(trials) != len(checked["starts"]):
                errors.append("Entrada sem trajeto verificável.")
        except AnalysisError as exc:
            errors.append(str(exc)[:160])
    for item in schema["items"]:
        issues = [e for e in errors if e.startswith(item["node"] + " ·")]
        if issues:
            item["conflict"] = issues[0]
    results = [
        dict(
            root=t["root"],
            states=t["validation"]["state_count"],
            warnings=t["validation"]["warning_count"],
            warning_details=t["validation"]["warnings"],
            tested_exits=t["validation"]["tested_exits"],
            sha256=t["validation"]["audit"]["source_sha256"],
            tests=dict(Counter(x["kind"] for x in t["tests"])),
        )
        for t in trials
    ]
    summary = f"{schema['label']} · {len(answers)} decisões. " + (
        "Revise os conflitos antes de recompilar."
        if errors
        else f"Compilação de ensaio validada. {len(results)} entradas, {sum(i['states'] for i in results)} estados, "
        f"{sum(len(t['tests']) for t in trials)} testes e {sum(i['warnings'] for i in results)} avisos. "
        "Integrações simuladas. Não houve publicação."
    )
    if preview:
        count = sum(a.get("status") == "approved" for a in answers.values())
        summary = f"Ensaio parcial · {count}/{len(allowed)} aprovadas. {len(faults)} falhas de integração. Sem compilação ou publicação."
    result = dict(
        ok=True,
        ready_to_compile=False,
        delivery_ready=False,
        diagnostic_only=True,
        effects_executed=False,
        publication_ready=False,
        metrics=dict(
            decisions=len(answers),
            review_errors=len(errors),
            tested_entries=len(results),
        ),
        analysis_report=dict(
            status="needs_input",
            summary=summary,
            blockers=errors[:20]
            or (["Conclua as decisões para compilar."] if preview else [])
            or [
                "Homologue os vínculos e o comportamento real antes de gerar uma entrega de produção."
            ],
        ),
        artifact_map=dict(
            integrations=matrix,
            reference={k: ref[k] for k in ("revision", "digest", "kind") if k in ref},
            review_groups=[schema],
            reviewed=answers,
            scope_id=uid,
            semantic=checked,
            qa=results,
            errors=errors,
        ),
    )

    if trials and not errors and not preview:
        from .delivery import export_entries, package

        try:
            from .bindings4 import rules_for

            checked["journey_rules"] = rules_for(ref, found)
            documents, proofs = export_entries(found, checked, trials, matrix)
            from .evidence import automate

            try:
                for candidate, proof in zip(documents, proofs):
                    automate(candidate, proof, ref, matrix, found)
            except (
                TypeError,
                ValueError,
                KeyError,
                IndexError,
                AttributeError,
                RecursionError,
            ) as err:
                raise AnalysisError("EVIDENCE_SCHEMA_INCOMPATIBLE") from err
        except AnalysisError as exc:
            result["artifact_map"]["errors"] = [str(exc)]
            result["analysis_report"].update(
                summary="Falha na validação final do arquivo.", blockers=[str(exc)]
            )
            result["metrics"]["review_errors"] = 1
            return result
        trace = result["artifact_map"]
        trace["exports"] = proofs
        from .quality import certify

        audits = [certify(doc, p) for doc, p in zip(documents, proofs)]
        trace["quality"] = audits
        from .repair import triage
        stops = trace["execution_stops"] = triage(audits, proofs)
        config_keys = sorted({v for proof in proofs for names in proof.get("deployment_inputs",{}).values() for v in names})
        trace["deployment_required"] = config_keys
        failures = list(
            dict.fromkeys(
                str(e["node"]) + " · " + e["reason"]
                for a in audits
                for e in a["issues"]
            )
        )
        failures.sort(
            key=lambda s: (
                "Execução interrompida" not in s,
                "Jornada" not in s,
                "Qual regra" not in s,
                s,
            )
        )
        gate = dict(
            schema="quality.v1",
            status="blocked" if failures else "passed",
            issues=len(failures),
            checks=sum(len(a["journeys"]) for a in audits),
            covered=sum(a["covered"] for a in audits),
            total=sum(a["required"] for a in audits),
        )
        trace["gate"] = gate
        if failures:
            from .evidence import group_issues

            priority = {v["node"]:i for i,v in enumerate(stops)}
            failures.sort(key=lambda x:(priority.get(x.split(" · ")[0],len(priority)),
                                        "Execução interrompida" in x))
            groups = group_issues(failures, found)
            trace["issue_groups"] = groups
            trace["errors"] = failures
            result["metrics"]["review_errors"] = len(failures)
            result["quality_gate"] = gate
            result["analysis_report"].update(
                summary=f"Validação funcional bloqueada. {len(stops)} pontos de interrupção. {len(failures)} achados em {len(groups)} temas. {len(config_keys)} recursos para implantação. {sum(len(p.get('inferred',[])) for p in proofs)} vínculos automáticos. Consulte a revisão para ver os detalhes.",
                blockers=[
                    f"{label} ({len(ids)}) · {failures[ids[0]][:240]}"
                    for label, ids in groups.items()
                ],
            )
            return result
        summary = (
            f"{len(config_keys)} recursos a configurar antes de ativar. " +
            f"{len(documents)} arquivos Builder gerados e validados para importação. "
            f"{sum(len(t['tests']) for t in trials)} testes no grafo. "
            f"{sum(len(p['setup']) for p in proofs)} configurações para conferir no Beholder em exports → setup. "
            "Homologue condições, integrações e atendimento antes de publicar."
        )
        return package(
            documents, summary, trace, metrics=result["metrics"], quality_gate=gate
        )
    return result
