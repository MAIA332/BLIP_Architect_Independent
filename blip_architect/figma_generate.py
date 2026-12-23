"""Evidence-bound Figma node -> BLIP compilation. Never invent navigation.
Requires an explicit designer-provided node mapping and state topology.
"""

from __future__ import annotations
from typing import Any
from .builder import compile_solution, AnalysisError, MAX_MESSAGES, MAX_TEXT


def collect_nodes(file: dict) -> dict:
    root = file.get("document", {})
    if not isinstance(root, dict):
        raise AnalysisError("FIGMA_FILE_DOCUMENT_REQUIRED")
    result = {}
    stack = [root]
    while stack:
        node = stack.pop()
        if not isinstance(node, dict):
            continue
        if node.get("visible") is False:
            continue
        key = node.get("id")
        if isinstance(key, str) and len(key) < 150:
            if key in result:
                raise AnalysisError("FIGMA_DUPLICATE_ID")
            result[key] = node
        children = node.get("children", [])
        if isinstance(children, list):
            stack.extend(children)
        if len(result) > (18001 if root.get("id")=="linked-root" else 18000):
            raise AnalysisError("FIGMA_NODE_LIMIT")
    return result


def generate_from_figma(file: dict, mapping: dict) -> dict:
    if not isinstance(mapping, dict):
        raise AnalysisError("FIGMA_MAPPING_REQUIRED")
    from .sections import END
    nodes = collect_nodes(file)
    bots = mapping.get("bots", [])
    if not isinstance(bots, list) or not bots:
        raise AnalysisError("FIGMA_BOT_MAPPING_REQUIRED")
    spec = {
        "schema_version": "1.0",
        "bots": [],
        "routes": mapping.get("routes", []),
        "manual_setup": [
            "Conferir cada frame e reação com o Figma; validar canais e Desk no BLIP antes de publicar"
        ],
    }
    coverage = []
    for bot in bots:
        states = []
        for item in bot.get("states", []):
            node_id = item.get("figma_node_id")
            node = nodes.get(node_id)
            if node is None:
                raise AnalysisError("FIGMA_MAPPED_NODE_NOT_FOUND")
            labels = []
            evidence = []
            to_scan = [node]
            while to_scan:
                child = to_scan.pop()
                if child.get("visible") is False:
                    continue
                selected_ids = item.get("text_node_ids", [])
                inline = (child.get("type") in ("INSTANCE", "SHAPE_WITH_TEXT")
                          and isinstance(selected_ids,list) and child.get("id") in selected_ids)
                if (child.get("type")=="TEXT" or inline) and isinstance(child.get("characters"),str):
                    labels.append(child["characters"])
                    evidence.append(child.get("id"))
                to_scan.extend(
                    x
                    for x in reversed(child.get("children", []))
                    if isinstance(x, dict)
                )
            if "text_node_ids" in item:
                selected = item["text_node_ids"]
                if not isinstance(selected, list) or not all(
                    isinstance(x, str) and x in evidence for x in selected
                ):
                    raise AnalysisError("FIGMA_TEXT_MAPPING_INVALID")
                labels = [labels[evidence.index(x)] for x in selected]
                evidence = selected
            if len(labels) > MAX_MESSAGES or any(len(s) > MAX_TEXT for s in labels):
                raise AnalysisError("FIGMA_TEXT_LIMIT_REVIEW_REQUIRED")
            if not labels and not (item.get("terminal") and END.fullmatch(node.get("name","").strip())
                                   and not node.get("characters") and not node.get("children")):
                raise AnalysisError("FIGMA_MAPPED_FRAME_NO_TEXT_REVIEW_REQUIRED")
            coverage.append(
                {
                    "figma_node_id": node_id,
                    "state_id": item["id"],
                    "text_nodes": len(labels),
                    "text_node_ids": evidence,
                }
            )
            states.append(
                {
                    "id": item["id"],
                    "title": node.get("name", item["id"]),
                    "messages": labels,
                    "terminal": item.get("terminal", False),
                    "input": False if item.get("terminal") else item.get("input",True),
                    "actions": item.get("actions",[]),
                    "transitions": item.get("transitions", []),
                    **({"fallback": item["fallback"]} if item.get("fallback") else {}),
                }
            )
        spec["bots"].append(
            {
                "id": bot["id"],
                "role": bot["role"],
                "start": bot["start"],
                "states": states,
            }
        )
    compiled = compile_solution(spec)
    return {
        "ok": True,
        "generated": compiled,
        "mapping_evidence": coverage,
        "figma_node_count": len(nodes),
        "publication_ready": False,
        "unverified": [
            "visual_parity",
            "interactive_behaviors",
            "channel_rendering",
            "desk_routing",
            "tenant_e2e",
        ],
        "notes": "Lossless fidelity is possible only for Builder roundtrips; Figma requires explicit interaction mapping.",
    }
