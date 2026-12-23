import pytest
from blip_architect.design_pipeline import run
from blip_architect.builder import AnalysisError


def design():
    def frame(i, title, text):
        return dict(
            type="FRAME",
            name=title,
            id=i,
            children=[dict(type="TEXT", id=i + "t", characters=text)],
        )

    return dict(
        document=dict(
            type="DOCUMENT",
            id="root",
            children=[
                frame("1", "Início", "1. Comercial"),
                frame("2", "Fim", "Obrigado {{name}}"),
                frame("3", "Fim", "Inválida"),
            ],
        ),
        graph=dict(
            edges=[
                dict(kind="connector", source="1", target="2", via="x", label="1"),
                dict(
                    kind="connector", source="1", target="3", via="y", label="fallback"
                ),
            ],
            ambiguous=[],
        ),
    )


def request():
    return dict(
        pipeline="build",
        overrides={
            "1": dict(id="menu"),
            "2": dict(id="sales"),
            "3": dict(id="invalid"),
        },
        journeys=[
            dict(inputs=["1"], expected_path=["menu", "sales"]),
            dict(inputs=["9"], expected_path=["menu", "invalid"]),
        ],
    )


def test_build():
    r = run(design(), request())
    assert r["ok"] and r["metrics"]["passed"] == 2 and r["metrics"]["coverage"] == 100
    assert r["variables"] == ["name"] and r["artifact_map"]["states"][0]["texts"] == [
        "1t"
    ]
    assert not r["published"] and not r["effects_executed"]


def test_geometry_never_guesses():
    d = design()
    g = d["graph"]
    g["ambiguous"].append(g["edges"].pop())
    r = run(d, request())
    assert not r["ok"] and "documents" not in r
    assert run(
        d, {**request(), "edges": {"y": dict(source="1", target="3", fallback=True)}}
    )["ok"]


def test_catalog():
    a = request()
    a["journeys"] = []
    a["overrides"]["2"].update(
        apis=[dict(id="client", resource="clientEndpoint")],
        scripts=[dict(recipe="digits", input="input.content", output="phone")],
        variables=dict(name="Cliente"),
        desk="Comercial",
    )
    assert not run(design(), a)["ok"]
    a["_server_catalog"] = [dict(id="client", method="GET", path="/clients")]
    result = run(design(), a)
    assert result["ok"], result
    assert [
        x["type"]
        for x in result["documents"][0]["flow"]["sales"]["$enteringCustomActions"]
    ] == [
        "SetVariable",
        "ExecuteScript",
        "ProcessHttp",
        "MergeContact",
        "ForwardToAgent",
    ]
    a["_server_catalog"][0]["method"] = "POST"
    assert not run(design(), a)["ok"]


def test_bad_journey():
    a = request()
    a["journeys"][0]["expected_path"] = ["menu"]
    r = run(design(), a)
    assert not r["ok"] and "documents" not in r


def test_memory():
    a = request()
    a["_server_fragments"] = {"0": dict(overrides=a.pop("overrides"))}
    del a["journeys"]
    assert run(design(), a)["metrics"]["passed"] == 2
    with pytest.raises(AnalysisError):
        run(design(), {**a, "overrides": {"1": dict(id="different")}})


def test_multibot():
    d = design()
    a = request()
    a.update(
        roles={"main": "router", "sales": "human", "other": "exception"}, journeys=[]
    )
    a["overrides"]["1"].update(terminal=True)
    a["overrides"]["2"].update(bot="sales")
    a["overrides"]["3"].update(bot="other")
    r = run(d, a)
    assert r["ok"] and len(r["documents"]) == 3 and len(r["topology"]["routes"]) == 2


def test_delivery_requires_simulated_journeys(monkeypatch):
    assert not run(design(),request())["delivery_ready"]  # {{name}} has no producer
    complete=design()
    complete["document"]["children"][1]["children"][0]["characters"]="Obrigado"
    assert run(complete,request())["delivery_ready"] is True
    monkeypatch.setattr("blip_architect.design_pipeline.examples",lambda _: [])
    assert not run(complete,dict(request(),journeys=[]))["delivery_ready"]
    bad=request()
    bad["journeys"][0]["expected_path"]=["menu","invalid"]
    assert not run(complete,bad).get("delivery_ready")
