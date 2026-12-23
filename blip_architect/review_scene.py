"""Auditable proposals derived from the local page. Never authorize a transition."""

import math
from .semantics import norm


def reaches(arcs, src, target):
    seen = set()
    while src not in seen:
        if src == target:
            return True
        seen.add(src)
        row = arcs.get(src, [])
        if len(row) != 1:
            break
        src = row[0]["to"]
    return False


def decorate(group, found, m):
    roles, arcs = m["roles"], m["arcs"]
    pools = group["pools"]
    labels = pools["nodes"]
    allowed = {
        j: v
        for j, v in labels.items()
        if roles[j] not in ("start", "wire", "bus", "redirect")
    }
    pools["destinations"] = allowed
    pools["origins"] = {j: v for j, v in pools["origins"].items() if not arcs.get(j)}
    scene = {}
    for j in labels:
        n = found[j]
        if n.get("box"):
            scene[j] = dict(
                box=n["box"],
                points=[pt[:2] for pt in n.get("vectorEnds", [])[:2]],
                edges=[e["to"] for e in arcs.get(j, [])][:24],
            )
    group["scene"] = scene

    def incoming(k):
        return [j for j in labels if any(e["to"] == k for e in arcs.get(j, []))]

    def sources(k):
        seen = {k}
        queue = incoming(k)
        result = []
        while queue and len(result) < 5:
            j = queue.pop(0)
            if j in seen:
                continue
            seen.add(j)
            if roles[j] in ("bus", "wire"):
                queue.extend(incoming(j))
            else:
                result.append(j)
        return result

    annotations = [
        (j, n)
        for j, n in found.items()
        if roles.get(j) == "reference"
        and n.get("box")
        and n.get("characters")
        and norm(n.get("name", "")).startswith(
            ("observacao", "nota", "note", "annotation", "comment", "dev note")
        )
    ]
    for item in group["items"]:
        k = item["node"]
        origin = item["basis"] == "WIRE_ORIGIN_REQUIRED"
        item["reverse"] = origin
        item["context"] = sources(k)
        if roles.get(k) == "wire":
            dest = [e["to"] for e in arcs.get(k, []) if e["to"] in labels]
            item["evidence"] = (
                "Conexão para " + labels[dest[0]]
                if origin and dest
                else (
                    "Saída de " + labels[item["context"][0]]
                    if item["context"]
                    else "Conexão com direção incompleta"
                )
            )
            item["related"] = dest
        if item.get("pool") == "nodes":
            item["pool"] = "destinations"
        if k in scene:
            xx, yy, ww, hh = scene[k]["box"]
            ends = found[k].get("vectorEnds", [])
            tx, ty = next(
                (pt[:2] for pt in ends if len(pt) > 4 and pt[4] != "NONE"),
                (xx + ww / 2, yy + hh),
            )
            nearby = []
            for j, annotation in annotations:
                u, v, c, d = annotation["box"]
                distance = math.hypot(
                    max(u - tx, 0, tx - u - c), max(v - ty, 0, ty - v - d)
                )
                if distance < 100:
                    nearby.append((distance, j))
            item["notes"] = []
            for dist, j in sorted(nearby)[:2]:
                item["notes"].append(
                    f"{j} · {round(dist)} px · " + found[j]["characters"][:300]
                )
                scene[j] = dict(
                    box=found[j]["box"],
                    points=[],
                    edges=[],
                    caption=found[j]["characters"][:70],
                )
        if not item.get("pool"):
            if item["suggestion"]:
                item["hint"] = (
                    "Extraído do conteúdo do cartão. Confira o vínculo antes de aprovar."
                )
            continue
        pool = pools[item["pool"]]
        blocked = [
            j for j in pool if (reaches(arcs, k, j) if origin else reaches(arcs, j, k))
        ]
        item["blocked"] = blocked
        if item.get("suggestion") == "@previous":
            item["hint"] = (
                "O texto indica retorno ao contexto da sessão. Confirme que existe histórico."
            )
            continue
        n = found[k]
        x, y, w, h = n.get("box") or (0, 0, 0, 0)
        px, py, dx, dy = x + w / 2, y if origin else y + h, 0, -1 if origin else 1
        for pt in n.get("vectorEnds", []):
            if len(pt) >= 5 and (pt[4] == "NONE") == origin:
                px, py, dx, dy = pt[:4]
                break
        words = {
            s
            for s in norm(n.get("characters", "")).split()
            if len(s) > 3
            and s
            not in ("para", "fluxo", "voltar", "redirecionar", "etapa", "anterior")
        }
        if origin:
            existing = {e["to"] for e in arcs.get(k, [])}
            for j in labels:
                if (
                    j == k
                    or roles[j] not in ("message", "action", "input")
                    or j not in scene
                ):
                    continue
                a, b, c, d = scene[j]["box"]
                if (
                    a <= px <= a + c
                    and b <= py <= b + d
                    and any(e["to"] in existing for e in arcs.get(j, []))
                ):
                    item.update(
                        suggestion="@ignore",
                        hint=f"A cauda coincide com {j}, que já chega ao mesmo destino. Sugestão: ignorar o conector duplicado, preservando a ligação existente.",
                        related=[j, *item.get("related", [])],
                    )
                    break
            if item["suggestion"]:
                continue
        ranked = []
        for j in pool:
            if j in blocked or j not in scene or j in item["context"]:
                continue
            a, b, c, d = scene[j]["box"]
            dist = math.hypot(max(a - px, 0, px - a - c), max(b - py, 0, py - b - d))
            dot = (a + c / 2 - px) * dx + (b + d / 2 - py) * dy
            hits = sorted(words.intersection(norm(labels[j]).split()))
            score = (
                1 / (1 + dist / 160)
                + (0.3 if dot > 0 else -0.5)
                + min(2, len(hits)) * 0.4
            )
            if item["basis"] == "REDIRECT_TARGET_REQUIRED":
                score += 2 if hits and roles[j] == "anchor" else 0
            if origin and dist > 800:
                continue
            if (
                item["basis"] == "REDIRECT_TARGET_REQUIRED"
                and len(pool) > 1
                and words
                and not hits
                and roles[j] != "anchor"
            ):
                continue
            ranked.append((score, j, dist, dot, hits))
        ranked.sort(key=lambda t: (-t[0], t[1]))
        item["suggestions"] = [t[1] for t in ranked[:4]]
        item["reasons"] = {
            j: f"{round(dist)} px da referência · "
            + ("a favor da direção" if dot > 0 else "fora da direção")
            + (" · texto comum: " + ", ".join(hits[:4]) if hits else "")
            for _, j, dist, dot, hits in ranked[:4]
        }
        if ranked:
            score, j, dist, dot, hits = ranked[0]
            clear = len(ranked) == 1 or score - ranked[1][0] > 0.12
            if (
                clear
                and not item.get("notes")
                and (
                    (hits and roles[j] == "anchor")
                    or (
                        dot > 0
                        and dist < 110
                        and item["basis"] != "REDIRECT_TARGET_REQUIRED"
                    )
                )
            ):
                item["suggestion"] = j
                item["hint"] = (
                    "Proposta espacial · " + item["reasons"][j] + ". Confira o desenho."
                )
                continue
        item["hint"] = (
            "Evidência insuficiente para pré-seleção. Confira alternativas ou peça análise à IA."
        )
    return group
