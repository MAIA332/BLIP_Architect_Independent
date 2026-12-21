import asyncio
import json
from pathlib import Path
import pytest
from blip_architect.portable import dispatch, AnalysisError


def run(op, args, doc=None):
    return asyncio.run(dispatch(op, {}, args, doc))


def test_menu_from_design():
    copy = json.loads(
        (Path(__file__).parents[1] / "examples/figma-menu.json").read_text()
    )
    result = run("flow/from-design", copy)
    assert result["ok"] and result["published"] is False
    (doc,) = result["documents"]
    assert run("flow/validate", {}, doc)["ok"]
    for inputs, path in [
        (["1"], ["menu", "sales"]),
        (["2"], ["menu", "support"]),
        (["9", "2"], ["menu", "invalid", "support"]),
    ]:
        journey = run("flow/simulate", dict(inputs=inputs, expected_path=path), doc)
        assert journey["ok"] and not journey["effects_executed"], journey
    with pytest.raises(AnalysisError):
        run("flow/from-design", {**copy, "sales": "{{secret}}"})
