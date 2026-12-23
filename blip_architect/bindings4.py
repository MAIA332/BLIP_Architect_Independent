"""Only declarative, installation-scoped evidence. No external code is copied."""

import re
from .builder import AnalysisError, _uid
from .integration import valid
from .semantics import norm
from .graph import digest


def rules_for(ref, found):
    data = (ref or {}).get("data")
    if not isinstance(data, dict):
        return {}
    policy = data.get("x-journey", {})
    if not isinstance(policy, dict) or len(policy) > 1500:
        raise AnalysisError("JOURNEY_POLICY_INVALID")
    selected = {}
    for key, row in policy.items():
        if key not in found:
            continue
        if (
            not isinstance(row, dict)
            or not row
            or set(row) - {"evidence", "capture", "branch", "event", "speaker"}
        ):
            raise AnalysisError("JOURNEY_RULE_INVALID")
        label = found[key].get("characters", "")
        if not label or row.get("evidence") != label:
            raise AnalysisError("JOURNEY_EVIDENCE_CHANGED")
        if "capture" in row and not valid(row["capture"]):
            raise AnalysisError("CAPTURE_INVALID")
        if "branch" in row and (
            not isinstance(row["branch"], str)
            or not re.fullmatch(
                r"(?:contact\.extras\.)?[a-zA-Z][\w]{0,62}", row["branch"]
            )
        ):
            raise AnalysisError("BRANCH_INVALID")
        if "event" in row and (
            not isinstance(row["event"], str)
            or not re.fullmatch(r"[\w .-]{1,80}", row["event"])
        ):
            raise AnalysisError("TRACKING_INVALID")
        if row.get("speaker", "bot") not in ("user", "bot"):
            raise AnalysisError("SPEAKER_INVALID")
        selected[key] = row
    return selected


def apply(doc, proof, rules):
    from .quality import waits

    for k, row in rules.items():
        if k not in proof["nodes"]:
            continue
        i = proof["nodes"][k]
        s = doc["flow"][i]
        if proof["origin"].get(i) != k:
            raise AnalysisError("RULE_ON_GRAPHIC")

        def action(phase, kind, settings):
            s[phase].append(
                {
                    "type": kind,
                    "settings": settings,
                    "$id": _uid(k, phase, kind),
                    "$invalid": False,
                }
            )

        if "event" in row:
            action(
                "$enteringCustomActions",
                "TrackEvent",
                dict(category="Journey", action=row["event"]),
            )
        if "capture" in row:
            if not waits(s):
                raise AnalysisError("CAPTURE_WITHOUT_INPUT")
            action(
                "$leavingCustomActions",
                "SetVariable",
                dict(variable=row["capture"], value="{{input.content}}"),
            )
        if "branch" in row:
            cases = [c for e in s["$conditionOutputs"] for c in e.get("conditions", [])]
            if not cases or not all(
                re.fullmatch("route[a-f0-9]{14}", c.get("variable", "")) for c in cases
            ):
                raise AnalysisError("NON_DECLARATIVE_BRANCH")
            for c in cases:
                c["variable"] = row["branch"]
            proof["setup"] = [
                r
                for r in proof["setup"]
                if not (r["node"] == k and r["kind"] == "condition")
            ]
        proof.setdefault("bindings", {})[k] = digest(row)
    proof["sha256"] = digest(doc)
