"""Normalize a reviewed design before lowering its behaviour into Builder states."""

import re
from collections import defaultdict, Counter, deque
from .builder import _message, _uid, AnalysisError
from .semantics import norm


def interpret(found, graph):
    inbound = defaultdict(list)
    for src, links in graph["arcs"].items():
        for edge in links:
            inbound[edge["to"]].append((src, edge.get("case", "")))
    roles = graph["roles"]

    # Learn user-side component variants only from labelled choice endpoints.
    def signature(k):
        return tuple(
            r.get("slot")
            for r in found[k].get("textRuns", [])
            if r.get("explicit") and "time" != norm(r["name"])
        )

    def choice(k):
        return bool(inbound[k]) and all(
            roles.get(src) == "bus"
            and case
            and norm(case) == norm(found[k].get("characters", ""))
            for src, case in inbound[k]
        )

    votes = Counter(
        signature(k) for k, v in roles.items() if v == "message" and choice(k)
    )
    ir = {}
    for k, role in roles.items():
        n = found[k]
        label = n.get("characters", "").strip()
        reason = "component"
        kind = role
        runs = [r for r in n.get("textRuns", []) if r.get("explicit")]
        options = [
            r["text"].strip()
            for r in runs
            if re.search("button (title|titile)|option title", norm(r["name"]))
        ]
        if role == "message":
            sig = signature(k)
            if (
                choice(k)
                and not options
                and all(
                    not any(
                        e.get("basis") == "status_label" for e in graph["arcs"][src]
                    )
                    for src, _ in inbound[k]
                )
            ):
                kind = "answer"
                reason = "incoming_choice"
            elif options:
                kind = "menu"
                reason = "explicit_options"
            elif norm(label) in ("message", "mensagem"):
                kind = "unknown"
                reason = "template_text"
            elif (
                len(sig) == 1
                and sig[0]
                and votes[sig] >= 2
                and "input" in norm(runs[0]["name"])
            ):
                if (
                    (
                        label.endswith("?")
                        and len(label) > 15
                        and len(graph["arcs"].get(k, [])) == 1
                        and roles.get(graph["arcs"][k][0]["to"]) == "input"
                    )
                    or (
                        len(label) > 55
                        and len(n.get("textRuns", [])) >= 3
                        and n["textRuns"][0].get("name") == "Time"
                    )
                    or (
                        len(label) > 24
                        and re.search(
                            r"\b(?:transferir|atendimento|ajudar|atendente|te orientar|me explique|aguarde)\b",
                            norm(label),
                        )
                        and re.search(
                            r"\b(?:vou|posso|nosso|nossa|favor|para te)\b", norm(label)
                        )
                    )
                ):
                    kind = "message"
                    reason = "assistant_speech_and_layout"
                elif norm(label) in ("opcao",) or re.fullmatch(
                    r"\{\{[^{}]+\}\}\s*\d{1,2}:\d{2}", label
                ):
                    kind = "input"
                    reason = "explicit_answer_slot"
                elif re.fullmatch(r"oi|ola|hello|hi", norm(label)) and all(
                    roles.get(src) in ("anchor", "start", "wire")
                    for src, _ in inbound[k]
                ):
                    kind = "answer"
                    reason = "greeting_at_entry"
                else:
                    kind = "user"
                    reason = "input_slot_matches_choices"
        speaker = graph.get("journey_rules", {}).get(k, {}).get("speaker")
        if speaker:
            if role != "message" or kind in ("answer", "menu", "unknown"):
                raise AnalysisError("SPEAKER_CONFLICT")
            kind = "user" if speaker == "user" else "message"
            reason = "reference"
        ir[k] = dict(kind=kind, basis=reason, options=options)
    return ir


def lower(doc, proof, ir, found):
    flow = doc["flow"]
    ids = proof["nodes"]
    reverse = {v: k for k, v in ids.items()}
    faults = []
    bypass = {}
    menus = {}

    def issue(k, msg):
        faults.append(dict(node=k, reason=msg))

    def nextid(s):
        return (s.get("$defaultOutput") or {}).get("stateId")

    for k, i in ids.items():
        s = flow[i]
        kind = ir[k]["kind"]
        cards = s["$contentActions"]
        if kind == "input" and ir[k]["basis"] == "explicit_answer_slot":
            from .builder import _input

            cards[:] = [_input(i, "answer")]
        if kind in ("answer", "user", "unknown"):
            cards.clear()
            if kind == "unknown":
                issue(
                    k, "Texto genérico no componente. Informe o conteúdo ou a função."
                )
            if kind == "user":
                if ir[k]["basis"] != "reference":
                    issue(
                        k,
                        "Entrada inferida por padrão de componente. Confirme o sentido da mensagem.",
                    )
                from .builder import _input

                cards.append(_input(i, "capture"))
        if kind == "menu":
            opts = ir[k]["options"]
            runs = found[k]["textRuns"]
            text = next(
                (
                    r["text"]
                    for r in runs
                    if r["explicit"]
                    and norm(r["name"])
                    in ("fex input message", "fex list picker title", "message")
                ),
                "",
            )
            if not text or len(set(opts)) != len(opts) or not all(opts):
                issue(k, "Menu sem título ou opções únicas.")
                continue
            card = _message(i, "select", 0, text)
            act = card["action"]
            act["$id"] = _uid(i, "select", "card")
            for part in (act["settings"], act["$cardContent"]["document"]):
                part.update(
                    type="application/vnd.lime.select+json",
                    content=dict(
                        text=text,
                        scope="immediate",
                        options=[dict(order=j + 1, text=t) for j, t in enumerate(opts)],
                    ),
                )
            cards[:] = [card]
            menus[i] = opts
        if (
            kind in ("wire", "anchor", "redirect", "bus", "answer", "reference")
            and not any(
                s.get(x)
                for x in (
                    "$conditionOutputs",
                    "$contentActions",
                    "$enteringCustomActions",
                    "$leavingCustomActions",
                    "$localCustomActions",
                )
            )
            and nextid(s) in flow
        ):
            bypass[i] = nextid(s)

    def collapse(i):
        seen = set()
        while i in bypass:
            if i in seen:
                raise AnalysisError("SEMANTIC_PASSAGE_CYCLE")
            seen.add(i)
            i = bypass[i]
        return i

    for s in flow.values():
        for edge in s["$conditionOutputs"] + [s.get("$defaultOutput")]:
            if edge:
                edge["stateId"] = collapse(edge["stateId"])
    for i in bypass:
        del flow[i]
    proof["nodes"] = {k: collapse(i) for k, i in ids.items()}
    for i, opts in menus.items():
        dst = flow.get(nextid(flow[i]), {})
        choices = {
            v
            for e in dst.get("$conditionOutputs", [])
            for c in e["conditions"]
            if c["source"] == "input"
            for v in c["values"]
        }
        if not set(opts) <= choices:
            issue(
                reverse[i],
                "Opções sem saída correspondente. Confira textos e destinos.",
            )
    # Reuse the incoming message at entry. Do not ask the user twice.
    first = flow[nextid(flow["onboarding"])]
    if ir[reverse[first["id"]]]["kind"] == "start" and nextid(first) in reverse:
        first = flow[nextid(first)]
    if ir[reverse[first["id"]]]["kind"] == "user":
        first["$contentActions"] = []

    # Stable breadth-first layout, with short columns for large diagrams.
    queue = deque([("onboarding", 0)])
    seen = set()
    rows = Counter()
    while queue:
        i, depth = queue.popleft()
        if i in seen or i not in flow:
            continue
        seen.add(i)
        s = flow[i]
        s["$position"] = dict(
            left=str(depth * 420) + "px", top=str(rows[depth] * 420) + "px"
        )
        rows[depth] += 1
        for edge in s["$conditionOutputs"] + [s.get("$defaultOutput")]:
            if edge:
                queue.append((edge["stateId"], depth + 1))
    proof.update(
        removed=len(bypass),
        states=len(flow),
        menus=len(menus),
        issues=faults,
        intent={k: ir[k] for k in ids},
        origin=reverse,
    )
    from .delivery import digest

    proof["sha256"] = digest(doc)
