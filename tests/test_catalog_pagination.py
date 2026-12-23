import asyncio
import json
from pathlib import Path
import pytest
from blip_architect.portable import dispatch
from blip_architect.builder import AnalysisError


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
