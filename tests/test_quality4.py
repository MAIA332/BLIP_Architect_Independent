import pytest
from blip_architect.quality import audit, certify, benchmark
from blip_architect.runtime4 import execute
from blip_architect.delivery import export_entries
from blip_architect.semantics import exercise
from blip_architect.builder import AnalysisError
from blip_architect.bindings4 import rules_for
from blip_architect.maintenance import maintain


def build(roles, arcs, rules=None):
    found = {k: dict(name=k, characters="texto " + k) for k in roles}
    graph = dict(
        roles=roles,
        arcs={
            k: [dict(to=x[0], case=x[1]) for x in items] for k, items in arcs.items()
        },
        starts=["a"],
        pending={},
        journey_rules=rules or {},
    )
    docs, proofs = export_entries(found, graph, exercise(found, graph), [])
    return docs[0], proofs[0]


def test_valid_entry_and_elision():
    d, p = build(
        dict(a="start", b="wire", c="message", d="end"),
        dict(a=[("b", "")], b=[("c", "")], c=[("d", "")]),
    )
    assert p["nodes"]["b"] == p["nodes"]["c"] and p["removed"] == 1
    check = certify(d, p)
    assert not check["issues"] and check["successful"] == 1
    assert benchmark(d, d)["common_texts"] == 1
    assert (
        maintain(d, dict(action="diagnose"))["documents"][0]["profile"]["states"] == 5
    )


def test_contract_bindings():
    roles = dict(a="start", b="input", c="decision", d="end", e="end")
    arcs = dict(a=[("b", "")], b=[("c", "")], c=[("d", "sim"), ("e", "não")])
    doc, p = build(roles, arcs)
    assert certify(doc, p)["issues"]
    rules = dict(b=dict(capture="answer", event="Reply"), c=dict(branch="answer"))
    doc, p = build(roles, arcs, rules)
    report = certify(doc, p)
    assert not report["issues"] and report["successful"] == 2
    assert report["profile"]["actions"]["TrackEvent"] == 1
    with pytest.raises(AnalysisError):
        rules_for(
            dict(data={"x-journey": {"c": dict(evidence="old", branch="answer")}}),
            dict(c=dict(characters="new")),
        )


def test_runtime():
    assert execute(dict(source="function run(v){return v+1}"), [1]) == 2
    for src in ["function run(){while(true){}}", "function run(){return process.env}"]:
        with pytest.raises(AnalysisError):
            execute(dict(source=src), [])


def test_join_requires_all_paths():
    d, p = build(
        dict(a="start", b="bus", c="message", d="message", e="end"),
        dict(a=[("b", "")], b=[("c", "X"), ("d", "Y")], c=[("e", "")], d=[("e", "")]),
    )
    states = {k: d["flow"][i] for k, i in p["nodes"].items()}
    states["e"]["$enteringCustomActions"] = [
        dict(type="SetVariable", settings=dict(variable="z", value="{{v}}"))
    ]
    for i in ["c", "d"]:
        states[i]["$enteringCustomActions"] = [
            dict(type="SetVariable", settings=dict(variable="v", value="1"))
        ]
        assert ("v" in audit(d)["missing"]) == (i == "c")


def test_rollback_by_hash_and_regression():
    import asyncio
    from blip_architect.delivery import digest
    from blip_architect.portable import dispatch

    doc, p = build(
        dict(a="start", b="message", c="end"), dict(a=[("b", "")], b=[("c", "")])
    )
    with pytest.raises(AnalysisError):
        maintain(
            doc,
            dict(action="replace", scope="messages", find="texto", to="{{missing}}"),
        )
    new = maintain(
        doc, dict(action="replace", scope="messages", find="texto", to="Olá")
    )["documents"][0]
    args = dict(
        action="rollback",
        _server_comparison=doc,
        expected_sha256=digest(new),
        restore_sha256=digest(doc),
    )
    assert asyncio.run(dispatch("graph/compare", {}, args, new))["documents"] == [doc]
    args["restore_sha256"] = "other"
    with pytest.raises(AnalysisError):
        asyncio.run(dispatch("graph/compare", {}, args, new))
