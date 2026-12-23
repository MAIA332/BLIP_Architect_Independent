import asyncio
import json
from pathlib import Path
import pytest
from blip_architect.portable import dispatch
from blip_architect.builder import AnalysisError
from evaluations.legacy_case import evaluate


def test_reference_evidence_has_no_channel_claim():
    data = json.loads(Path("evaluations/alper-hml-evidencia.json").read_text())
    assert [data[k] for k in ("unchanged", "edited", "added", "removed")] == [
        152,
        4,
        9,
        0,
    ]
    audit = data["renewals"]
    assert len(audit["checks"]) == 38 and not audit["failed"]
    assert not audit["channel_verified"] and not audit["published"]


def test_unrelated_bot_cannot_pass_reference_profile():
    bot = json.loads(Path("examples/builder-reference.json").read_text())
    assert evaluate(bot, bot)["failed"] > 0


def test_catalog_pages_keep_global_indices():
    doc = {
        "item": [
            {
                "name": str(i),
                "request": {
                    "method": "POST",
                    "header": [{"key": "Authorization", "value": "dummy-do-not-echo"}],
                },
            }
            for i in range(208)
        ]
    }

    def catalog(offset):
        return asyncio.run(dispatch("postman/catalog", {}, {"offset": offset}, doc))[
            "result"
        ]

    seen = []
    offset = 0
    while offset is not None:
        page = catalog(offset)
        assert "dummy-do-not-echo" not in str(page)
        assert page["operations"] == 208 and len(page["requests"]) <= 50
        seen.extend(r["index"] for r in page["requests"])
        offset = page["next_offset"]
    assert seen == list(range(208))
    with pytest.raises(AnalysisError):
        catalog(-1)
