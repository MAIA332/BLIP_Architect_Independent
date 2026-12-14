import copy
import json
from pathlib import Path
import httpx
import pytest
from blip_architect import graph
from blip_architect.portable import dispatch, AnalysisError, validate_layout, _hash
from blip_architect.journeys import journey


def state(name, **fields):
    return {
        "id": name,
        "root": name == "start",
        "$title": name,
        "$conditionOutputs": [],
        "$contentActions": [],
        "$enteringCustomActions": [],
        "$leavingCustomActions": [],
        **fields,
    }


def example():
    return {
        "flow": {
            "start": state(
                "start",
                **{
                    "$contentActions": [{"input": {"bypass": False}}],
                    "$conditionOutputs": [
                        {
                            "stateId": "yes",
                            "conditions": [{"source": "input", "comparison": "exists"}],
                        }
                    ],
                    "$defaultOutput": {"stateId": "no", "custom": 12},
                },
            ),
            "yes": state("yes"),
            "no": state("no"),
        },
        "opaque": [0, False, None],
    }


@pytest.mark.parametrize(
    "value,end", [("teste", "yes"), ("", "no"), (None, "no"), ("  ", "no")]
)
def test_inputs(value, end):
    assert journey(example(), {"inputs": [value], "expected_path": ["start", end]})[
        "ok"
    ]


def test_abandonment():
    assert journey(example(), {"expected_reason": "abandoned"})["ok"]


@pytest.mark.parametrize("status,end", [(200, "yes"), (500, "no"), ("timeout", "no")])
def test_response_binding(status, end):
    doc = example()
    first = doc["flow"]["start"]
    first["$enteringCustomActions"] = [
        {
            "type": "ProcessHttp",
            "settings": {
                "method": "GET",
                "uri": "https://example.invalid",
                "responseStatusVariable": "status",
            },
        }
    ]
    first["$conditionOutputs"] = [
        {
            "stateId": "{{dest}}",
            "conditions": [
                {
                    "source": "context",
                    "variable": "status",
                    "comparison": "equals",
                    "values": ["200"],
                }
            ],
        }
    ]
    args = {
        "inputs": ["ok"],
        "expected_path": ["start", end],
        "context": {"dest": "yes"},
        "mocks": {"start:enter:0": {"status": status}},
    }
    assert journey(doc, args)["ok"]
    with pytest.raises(AnalysisError, match="MOCK_REQUIRED"):
        journey(doc, {})


@pytest.mark.parametrize("available,reason", [(False, "no_agents"), (True, "handoff")])
def test_transfer(available, reason):
    doc = example()
    first = doc["flow"]["start"]
    first["$leavingCustomActions"] = [
        {"type": "MergeContact", "settings": {"extras": {"Team": "Comercial"}}},
        {"type": "Redirect", "settings": {"address": "desk"}},
    ]
    desk = next(
        c["sample"]
        for c in json.loads(Path("manifest.json").read_text())["capabilities"]
        if c["id"] == "desk.simulate"
    )
    desk["address"] = "desk"
    if not available:
        desk["agents"] = []
    args = {"inputs": ["ok"], "desk": desk, "expected_reason": reason}
    assert journey(doc, args)["ok"]
    desk["queue"] = "Other"
    with pytest.raises(AnalysisError, match="HANDOFF"):
        journey(doc, args)


@pytest.mark.parametrize(
    "source,error",
    [
        ("function run(x) {", "SYNTAX"),
        ("function run(){return 1}", "ARGUMENTS"),
        ("function run(x){x++}", "RETURN"),
        ("function wrong(x){return x}", "ENTRY"),
    ],
)
def test_scripts(source, error):
    doc = example()
    doc["flow"]["start"]["$enteringCustomActions"] = [
        {
            "type": "ExecuteScriptV2",
            "settings": {
                "source": source,
                "inputVariables": ["x"],
                "outputVariable": "y",
            },
        }
    ]
    audit = validate_layout(doc)
    assert not audit["ok"] and error in audit["errors"][0]


@pytest.mark.parametrize("envelope", [True, False])
def test_edit_roundtrip(envelope):
    doc = example()
    if not envelope:
        doc = doc["flow"]
    original = copy.deepcopy(doc)

    def op(d, *ops):
        return graph.edit(d, {"operations": list(ops)})["document"]

    new = op(
        doc,
        dict(op="add", id="next"),
        {"op": "reconnect", "id": "start", "from": "yes", "to": "next", "index": 0},
    )
    assert doc == original
    assert graph.compare(doc, new, {})["total"] == 2
    with pytest.raises(AnalysisError, match="REDIRECT"):
        op(new, dict(op="remove", id="next"))
    with pytest.raises(AnalysisError, match="ROOT"):
        op(new, dict(op="remove", id="start"))
    assert op(new, dict(op="remove", id="next", to="yes")) == original
    edge = dict(
        op="connect",
        id="no",
        to="yes",
        conditions=[dict(source="input", comparison="exists")],
    )
    assert (
        op(op(doc, edge), {"op": "disconnect", "id": "no", "index": 0, "from": "yes"})
        == original
    )


@pytest.mark.asyncio
async def test_tenant_disposable_transport(monkeypatch):
    original = example()
    candidate = copy.deepcopy(original)
    candidate["flow"]["start"]["$title"] = "Version 2"
    storage = [original]
    target = ["demo@msging.net"]

    async def post(self, url, json, headers):
        assert url == "https://tenant.http.msging.net/commands"
        if json["method"] == "set":
            storage.append(json["resource"])
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json=dict(
                id=json["id"], status="success", to=target[0], resource=storage[-1]
            ),
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    conf = {
        "contract_id": "tenant",
        "builder_bot_id": "demo",
        "bot_key": "test-only-credential",
    }
    args = {"expected_sha256": _hash(original), "reviewed_sha256": _hash(candidate)}
    monkeypatch.setenv("BLIP_WRITE_TARGETS", "")
    with pytest.raises(AnalysisError, match="DISABLED"):
        await dispatch("publish/stage", conf, args, candidate)
    monkeypatch.setenv("BLIP_WRITE_TARGETS", "tenant/demo")
    target[0] = "wrong@msging.net"
    with pytest.raises(AnalysisError, match="IDENTITY"):
        await dispatch("publish/stage", conf, args, candidate)
    assert len(storage) == 1
    target[0] = "demo@msging.net"
    backup = await dispatch("draft/snapshot", conf, args, candidate)
    receipt = await dispatch("publish/stage", conf, args, candidate)
    assert storage[-1] == candidate
    with pytest.raises(AnalysisError, match="CONFLICT"):
        await dispatch("publish/stage", conf, args, candidate)
    restore = {
        "_server_verified_snapshot": backup["before_snapshot"],
        "_server_expected_current_sha256": receipt["after_sha256"],
    }
    storage.append({"foreign": True})
    with pytest.raises(AnalysisError, match="CONFLICT"):
        await dispatch("publish/rollback", conf, restore, None)
    assert storage.pop() == {"foreign": True}
    await dispatch("publish/rollback", conf, restore, None)
    assert storage[-1] == original


def test_typed_context_compilation():
    from blip_architect.builder import compile_solution

    bot = dict(
        id="main",
        role="main",
        start="start",
        states=[
            dict(
                id="start",
                input=False,
                actions=[
                    dict(
                        type="SetVariable",
                        settings=dict(variable="selected", value="yes"),
                    )
                ],
                transitions=[
                    dict(
                        to="final",
                        conditions=[
                            dict(
                                source="context",
                                variable="selected",
                                comparison="equals",
                                values=["yes"],
                            )
                        ],
                    )
                ],
            ),
            dict(id="final", input=False, terminal=True),
        ],
    )
    result = compile_solution(dict(schema_version="1.0", bots=[bot]))
    assert journey(result["flows"]["main"], {"expected_path": ["start", "final"]})["ok"]


def test_dynamic_destination_must_resolve():
    doc = example()
    doc["flow"]["start"]["$conditionOutputs"][0]["stateId"] = "{{next}}"
    with pytest.raises(AnalysisError, match="DYNAMIC"):
        journey(doc, dict(inputs=["go"], context={"next": "missing"}))
