import copy, json, pytest
from blip_architect.delivery import export_entries
from blip_architect.semantics import exercise
from blip_architect.maintenance import maintain
from blip_architect.builder import AnalysisError


def sample():
    found = {k: dict(name=k, characters="texto X") for k in ("a", "b", "c")}
    m = dict(
        roles=dict(a="start", b="message", c="end"),
        starts=["a"],
        arcs={"a": [dict(to="b")], "b": [dict(to="c")]},
        pending={},
    )
    trials = exercise(found, m)
    docs, proof = export_entries(found, m, trials, [])
    return docs[0], proof[0]["nodes"]


def test_import_shape():
    doc, ids = sample()
    assert doc["flow"]["onboarding"]["root"] and "globalActions" in doc
    assert doc["flow"][ids["a"]]["$defaultOutput"]["stateId"] == ids["b"]
    assert not any(
        v in json.dumps(doc) for v in ("fixture", "QA_SLOT", "QA CHECKPOINT")
    )


def test_maintenance():
    doc, ids = sample()
    original = copy.deepcopy(doc)
    assert (
        maintain(doc, dict(action="audit", scope="messages", find="X"))["metrics"][
            "occurrences"
        ]
        == 2
    )
    edited = maintain(
        doc, dict(action="set_text", state_id=ids["b"], find="texto X", to="nova")
    )
    state = edited["documents"][0]["flow"][ids["b"]]
    card = state["$contentActions"][0]["action"]
    assert (
        card["settings"]["content"]
        == card["$cardContent"]["document"]["content"]
        == "nova"
    )
    all_changes = maintain(
        doc, dict(action="replace", scope="all", find="texto X", to="texto Y")
    )
    assert "texto X" not in json.dumps(all_changes["documents"])
    args = {
        "action": "redirect",
        "state_id": ids["a"],
        "from": ids["b"],
        "to": ids["c"],
    }
    target = maintain(doc, args)["documents"][0]["flow"][ids["a"]]["$defaultOutput"]
    assert target["stateId"] == ids["c"] and original == doc
    for bad in [
        dict(args, to="missing"),
        dict(args, to=ids["a"]),
        dict(args, expected_sha256="bad"),
        dict(action="replace", find="unknown", to="Y"),
        dict(action="replace", scope="all", find=ids["b"], to="other"),
    ]:
        with pytest.raises(AnalysisError):
            maintain(doc, bad)


def test_atomic_batch():
    doc, ids = sample()
    original = copy.deepcopy(doc)
    change = dict(action="replace", find="texto X", to="texto Y")
    move = {
        "action": "redirect",
        "state_id": ids["a"],
        "from": ids["b"],
        "to": ids["c"],
    }
    result = maintain(doc, dict(action="batch", steps=[change, move]))
    assert len(result["artifact_map"]["steps"]) == 2
    with pytest.raises(AnalysisError):
        maintain(doc, dict(action="batch", steps=[change, dict(move, to="absent")]))
    assert doc == original
