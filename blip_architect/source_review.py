"""Read-only, page-local analysis. Never promote inferred links to approved rules."""

from collections import Counter
from .builder import AnalysisError
from .semantics import analyze, reconcile
from .design_pipeline import nodes
from .sections import scope_snapshot


def review(doc, result, args=None):
    from .integration import inventory

    args = args or {}
    ref = args.get("_server_reference") or {}
    ops = inventory(ref, args.get("_server_catalog", []))
    import json

    trace = result["artifact_map"]
    trace["reference"] = {k: ref[k] for k in ("kind", "digest", "revision") if k in ref}
    trace["contracts_indexed"] = len(ops)
    trace["contracts_structured"] = sum("body" in op for op in ops)
    pages = []
    groups = []
    from .review_choices import form

    raw = trace["issues"]
    indexed = 0
    complete = 0
    for page in doc["document"].get("children", []):
        uid = page["id"]
        row = dict(id=uid, name=page.get("name", "")[:100])
        pages.append(row)
        if not page.get("children"):
            row.update(status="empty")
            continue
        if doc.get("reader") != "FIG4":
            row.update(status="reindex_required")
            continue
        if len(pages) > 64:
            row.update(status="page_limit")
            continue
        try:
            sub = scope_snapshot(doc, uid)
            found, parents, *_ = nodes(sub["document"])
            m = analyze(found, parents, sub["graph"])
        except AnalysisError as error:
            row.update(status="review", reason=str(error)[:100])
            continue
        complete += 1
        edges = [
            dict(source=k, **edge) for k, links in m["arcs"].items() for edge in links
        ]
        indexed += len(edges)
        audit = reconcile(m, [i for i in raw if i["node"] in found])
        group = form(page, found, m, audit, ops)
        if group:
            groups.append(group)
        row.update(
            status="analyzed",
            entries=m["starts"],
            transitions=len(edges),
            cases=sum(bool(e.get("case")) for e in edges),
            review=dict(Counter(i["status"] for i in audit)),
            pending=dict(Counter(m["pending"].values())),
            roles=dict(Counter(m["roles"].values())),
        )
        proof = dict(
            edges=edges,
            questions=m["pending"],
            aliases=m["aliases"],
            bindings=m["bindings"],
        )
        row["evidence"] = proof
    # Preserve the primary map when a large design exceeds the host's trace budget.
    if (
        len(json.dumps(pages, ensure_ascii=False).encode())
        + len(json.dumps(trace, ensure_ascii=False).encode())
        > 2850000
    ):
        for row in pages:
            row.pop("evidence", None)
        trace["page_evidence_omitted"] = True
    trace["page_analysis"] = pages
    # Validate only unique, exact bindings. No user approval, action or remote access.
    from .integration import compile_bindings, signature

    checked = {}
    for group in groups:
        for item in group["items"]:
            if item["basis"] != "VERIFY_API_BINDING":
                continue
            target = item.get("suggestion")
            if not target:
                continue
            if target not in checked and len(checked) < 24:
                exact = [op for op in ops if signature(op) == target]
                if len(exact) != 1 or "body" not in exact[0]:
                    continue
                rows, _, errors = compile_bindings({"probe": exact[0]}, exact)
                checked[target] = dict(
                    valid=not errors,
                    source=exact[0]["source"],
                    line=exact[0].get("line"),
                    cases=len(rows[0].get("cases", [])),
                )
            if target in checked:
                proof = checked[target]
                if proof["valid"]:
                    item["hint"] = (
                        f"Ensaio local · {proof['cases']} cenários validados. "
                        + item["hint"]
                    )
                else:
                    item["conflict"] = (
                        "O contrato não passou no ensaio local. Confira a referência."
                    )
    trace["contract_preflight"] = checked
    if (
        groups
        and len(json.dumps([trace, groups], ensure_ascii=False).encode()) < 2850000
    ):
        trace["review_groups"] = groups
    metrics = result["metrics"]
    metrics.update(
        pages_total=len(pages),
        pages_analyzed=complete,
        inferred_edges=indexed,
        pages_empty=sum(p["status"] == "empty" for p in pages),
    )
    if result.get("ready_to_compile") is not False or not result.get("blockers"):
        return result
    blockers = [f"{key} × {value}" for key, value in result["blockers"].items()]
    lines = [
        f"Análise de {len(pages)} páginas e {metrics['scanned_parts']} partes. "
        f"{metrics['pages_empty']} páginas vazias. {metrics['spatial_transitions']} transições espaciais. "
        f"{indexed} ligações candidatas em {complete} páginas com análise semântica. "
        "As contagens se sobrepõem e incluem conectores. Compilação e publicação não executadas."
    ]
    if any(r["status"] == "reindex_required" for r in pages):
        lines.append(
            "Reimporte a cópia local com o leitor FIG4 para analisar os componentes."
        )
    for row in pages:
        if row["status"] == "analyzed":
            lines.append(
                f"{row['id']} · {row['name']} — {row['transitions']} ligações, {row['cases']} rotuladas, "
                f"{sum(row['pending'].values())} questões de grafo."
            )
        elif row["status"] != "empty":
            lines.append(f"{row['id']} · {row['status']}")
    lines.insert(
        1, "Alertas geométricos antes das inferências — " + ", ".join(blockers)
    )
    lines.insert(
        2,
        "Confira page_analysis no Beholder. Confirme página, destinos, condições e integrações antes do build.",
    )
    return dict(
        analysis_report=dict(
            status="needs_input",
            summary="\n".join(lines)[:2950],
            blockers=blockers[:20],
        ),
        **result,
    )
