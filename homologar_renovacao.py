"""Offline, read-only Alper HML comparison. Never loads customer scripts."""

import argparse
import asyncio
import json
from pathlib import Path
from blip_architect.portable import dispatch


async def run(base, candidate):
    diff = await dispatch(
        "specialist/diff",
        {},
        {"profile": "strict", "_server_comparison": candidate},
        base,
    )
    from evaluations.legacy_case import evaluate
    diff["renewals"] = evaluate(base, candidate)
    if diff["renewals"]["failed"]:
        diff["ok"] = False
        diff["error_count"] += diff["renewals"]["failed"]
    report = {
        k: diff[k]
        for k in (
            "ok",
            "error_count",
            "added",
            "removed",
            "unchanged",
            "counts",
            "renewals",
        )
    }
    report["edited"] = len(base["flow"]) - report["unchanged"] - report["removed"]
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    docs = []
    for path in (args.base, args.candidate):
        if path.stat().st_size > 20 * 1024 * 1024:
            parser.error("Export acima de 20 MiB")
        docs.append(json.loads(path.read_text(encoding="utf-8-sig")))
    result = asyncio.run(run(*docs))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
