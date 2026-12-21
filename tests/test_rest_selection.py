import asyncio
from blip_architect.portable import dispatch
import pytest
from blip_architect.builder import AnalysisError


def test_selected_document():
    doc = {
        "document": {
            "id": "10:1",
            "type": "FRAME",
            "children": [
                {"id": "11:1", "type": "TEXT", "characters": "Digite sair"},
                {"id": "11:2", "type": "TEXT", "characters": "Até logo!"},
                {
                    "id": "11:3",
                    "type": "TEXT",
                    "characters": "Nota interna",
                    "visible": False,
                },
            ],
        }
    }
    states = [
        dict(
            id="hello",
            figma_node_id="11:1",
            transitions=[
                dict(to="end", conditions=[dict(comparison="equals", values=["sair"])])
            ],
            fallback="hello",
        ),
        dict(id="end", figma_node_id="11:2", terminal=True),
    ]
    args = dict(
        mapping=dict(bots=[dict(id="main", role="main", start="hello", states=states)])
    )

    def build():
        return asyncio.run(dispatch("figma/generate", {}, args, doc))

    result = build()
    assert result["ok"] and not result["published"]
    output = result["documents"][0]
    assert "Nota interna" not in str(output)
    assert asyncio.run(dispatch("flow/validate", {}, {}, output))["ok"]
    assert asyncio.run(
        dispatch(
            "flow/simulate",
            {},
            dict(inputs=["outra", "sair"], expected_path=["hello", "hello", "end"]),
            output,
        )
    )["ok"]
    states[0]["figma_node_id"] = "11:3"
    with pytest.raises(AnalysisError):
        build()
