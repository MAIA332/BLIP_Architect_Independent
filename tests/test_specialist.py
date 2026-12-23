import asyncio
import copy
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from blip_architect.graph import digest
from blip_architect.portable import AnalysisError, dispatch


def call(op, doc, **args):
    return asyncio.run(dispatch("specialist/" + op, {}, args, doc))


def load(name="builder-reference"):
    return json.loads(Path("examples/" + name + ".json").read_text())


def plan(doc, op, states=None, **kw):
    return call(
        "plan",
        doc,
        baseSha256=digest(doc),
        allowedStates=states or ["onboarding"],
        operations=[{"stateId": "onboarding", **op}],
        **kw,
    )


def script(d):
    return d["flow"]["onboarding"]["$enteringCustomActions"][0]["settings"]


def sample():
    d = load()
    a = script(d)
    a.update(
        outputVariable="filtro_data",
        inputVariables=["period@startDate", "period@endDate"],
        source='function run(a,b){return a+" a "+b;}',
    )
    s = d["flow"]["onboarding"]
    c = s["$contentActions"][0]["action"]
    c["settings"]["content"] = "{{filtro_data}}"
    c["$cardContent"] = {"document": copy.deepcopy(c["settings"])}
    return d


def local(source, args):
    if not shutil.which("node"):
        pytest.skip("Node needed for bundled synthetic fixtures only")
    return json.loads(
        subprocess.check_output(
            [
                "node",
                "-e",
                source
                + "\nconsole.log(JSON.stringify(run.apply(null,"
                + json.dumps(args)
                + ")))",
            ],
            timeout=4,
        )
    )


def test_plan_repairs_and_replays():
    d = sample()
    snapshot = copy.deepcopy(d)
    meta = call("index", d, variable="filtro_data")["patterns"][0]
    data = dict(
        baseSha256=digest(d),
        allowedStates=["onboarding"],
        operations=[
            dict(
                operation="wholeInputs",
                stateId="onboarding",
                phase="$enteringCustomActions",
                index=0,
                sourceSha256=meta["scripts"][0]["sha256"],
            ),
            dict(
                operation="renameScriptOutput",
                stateId="onboarding",
                **{"from": "filtro_data"},
                to="filtroData",
                expectedReferences=3,
            ),
        ],
    )
    r = call("plan", d, **data)
    assert d == snapshot
    out = r["document"]
    z = script(out)
    assert z["inputVariables"] == ["period"] and z["outputVariable"] == "filtroData"
    assert "filtro_data" not in str(out)
    assert local(z["source"], [json.dumps(dict(startDate="A", endDate="B"))]) == "A a B"
    assert local(z["source"], ["bad"]) is False
    assert call("plan", out, **data, resultSha256=r["sha256"])["replay"]
    with pytest.raises(AnalysisError):
        call("plan", out, **data)


def test_failures_detected():
    r = call("audit", sample())
    assert (
        r["blocked"]
        and r["counts"]["SCRIPT_INPUT_PROPERTY"]
        and r["counts"]["SCRIPT_OUTPUT_CAMEL"]
    )


def test_hidden_consumer():
    d = load()
    d["flow"]["end"]["$title"] = "{{nextState}}"
    with pytest.raises(AnalysisError, match="OUTSIDE_SCOPE"):
        plan(
            d,
            {
                "operation": "renameScriptOutput",
                "from": "nextState",
                "to": "myState",
                "expectedReferences": 3,
            },
        )


def test_clone():
    d = load()
    s = d["flow"]["end"]
    s["$contentActions"] = [
        {
            "action": {
                "$id": "act",
                "type": "SendMessage",
                "settings": {"id": "msg", "type": "text/plain", "content": "OK"},
                "$cardContent": {"document": {"id": "msg", "content": "OK"}},
            }
        }
    ]
    s["$conditionOutputs"] = [
        {
            "$id": "edge",
            "$contentId": "act",
            "stateId": "end",
            "conditions": [{"source": "input", "comparison": "exists", "values": []}],
        }
    ]
    op = dict(
        operation="clone",
        stateId="extra",
        source="end",
        title="Outra",
        position={"left": "1px", "top": "1px"},
    )
    a = plan(d, op, ["extra"])
    assert a == plan(d, op, ["extra"])
    u = a["document"]["flow"]["extra"]
    c = u["$contentActions"][0]["action"]
    assert c["$id"] != "act" and c["$id"] == u["$conditionOutputs"][0]["$contentId"]
    assert c["settings"]["id"] == c["$cardContent"]["document"]["id"] != "msg"
    assert u["$defaultOutput"]["stateId"] == "extra"


def test_handoff():
    d = load()
    s = d["flow"]["onboarding"]
    s["$enteringCustomActions"] = [
        {
            "type": "ForwardToAgent",
            "settings": {
                "handoffs": [],
                "prompt": [{"type": "system", "content": "teste"}],
            },
        }
    ]
    op = dict(
        operation="handoff",
        target="end",
        name="relatorio",
        description="Solicitar documento",
    )
    out = plan(d, op)["document"]
    s = out["flow"]["onboarding"]
    assert s["$conditionOutputs"][0]["conditions"][1]["values"] == ["relatorio"]
    assert (
        s["$enteringCustomActions"][0]["settings"]["handoffs"][0]["name"] == "relatorio"
    )
    with pytest.raises(AnalysisError):
        plan(out, op)


def test_compare():
    a = load()
    b = load()
    b["globalActions"]["new"] = True
    b["flow"]["end"]["$title"] = "test"
    r = call("diff", a, _server_comparison=b, allowedStates=["onboarding"])
    assert r["blocked"] and r["counts"] == {
        "TOP_LEVEL_CHANGE": 1,
        "SCOPE_EXCEEDED": 1,
        "DEFAULT_CYCLE": 1,
    }


@pytest.mark.parametrize(
    "v,variant",
    [
        ({"optin": False}, "off"),
        ({"optin": True}, "on"),
        ({"optin": "false", "notificationsEnabled": True}, "off"),
        ({"notificationsEnabled": True}, "on"),
        ({}, "unknown"),
    ],
)
def test_menu(v, variant):
    r = call("menu", load("menu"))["document"]
    m = local(r["settings"]["source"], ["whatsapp", json.dumps(v), 200])
    assert m["messageDynamic"] == r["variants"][variant] and call("channel", m)["ok"]
    assert not call("channel", m, expected={})["ok"]


@pytest.mark.parametrize(
    "field,v",
    [("title", "a" * 25), ("description", "a" * 73), ("title", "😀" * 13), ("id", "2")],
)
def test_limits(field, v):
    d = load("menu")["payload"]
    d["interactive"]["action"]["sections"][0]["rows"][0][field] = v
    assert not call("channel", d)["ok"]


def test_suite():
    d = load()
    c = dict(
        start="onboarding",
        stop_at="end",
        expected_path=["onboarding", "end"],
        expected_reason="checkpoint",
        mocks={"onboarding:enter:0": {"value": "end"}},
    )
    r = call("suite", d, cases=[c, {**c, "mocks": {}}])
    assert r["passed"] == 1 and not r["ok"]


def test_verify():
    d = load()
    q = dict(
        kind="text",
        id="F1",
        stateId="onboarding",
        source="Figma",
        text="Escolha uma opcao",
    )
    assert call("verify", d, requirements=[q])["ok"]
    assert not call("verify", d, requirements=[{**q, "text": "outro"}])["ok"]


def test_mirror():
    d = load()
    s = d["flow"]["onboarding"]["$contentActions"][0]["action"]
    s["$cardContent"] = {"document": copy.deepcopy(s["settings"])}
    out = plan(
        d,
        dict(operation="setText", index=0, before=s["settings"]["content"], text="Olá"),
    )["document"]
    assert (
        out["flow"]["onboarding"]["$contentActions"][0]["action"]["$cardContent"][
            "document"
        ]["content"]
        == "Olá"
    )


def test_api():
    d = load()
    s = d["flow"]["onboarding"]
    s["$enteringCustomActions"].append(
        dict(
            type="ProcessHttp",
            settings={
                "uri": "{{config.apiURL}}/api/v1/blip/renewals?cnpj=1",
                "method": "GET",
                "responseStatusVariable": "status",
            },
        )
    )
    from evaluations.legacy_case import renewal
    assert not renewal(s["$enteringCustomActions"][-1]["settings"])
    with pytest.raises(AnalysisError):
        call("diff", load(), _server_comparison=d, profile="unknown")


def test_figma_order_and_filtered_annotations():
    from blip_architect.figma_generate import generate_from_figma

    node = {
        "id": "frame",
        "type": "FRAME",
        "children": [
            {"id": k, "type": "TEXT", "characters": k} for k in ["A", "B", "note"]
        ],
    }
    state = {"id": "start", "figma_node_id": "frame", "terminal": True}
    mapping = {
        "bots": [{"id": "main", "role": "main", "start": "start", "states": [state]}]
    }

    def run():
        return generate_from_figma({"document": node}, mapping)["mapping_evidence"][0][
            "text_node_ids"
        ]

    assert run() == ["A", "B", "note"]
    state["text_node_ids"] = ["B", "A"]
    assert run() == ["B", "A"]
    state["text_node_ids"] = ["missing"]
    with pytest.raises(AnalysisError):
        run()


def test_manifest_v2():
    from blip_architect.specialist import OPERATIONS
    from blip_architect.server import app

    m = json.loads(Path("manifest.json").read_text())
    assert app.version == m["version"] and m["portableVersion"] == 2
    assert set(OPERATIONS) == {
        c["adapterOperation"]
        for c in m["capabilities"]
        if c["id"].startswith("specialist.")
        and c["work"]
        and not c.get("settings")
        and c["effect"] == "compute"
    }
    assert len(m["capabilities"]) == 27


def test_no_silent_overflow():
    data = load("menu")
    data["payload"]["interactive"]["action"]["sections"][0]["rows"][0]["title"] = (
        "A" * 25
    )
    with pytest.raises(AnalysisError):
        call("menu", data)


def test_card_mismatch():
    d = load()
    s = d["flow"]["onboarding"]["$contentActions"][0]["action"]
    s["$cardContent"] = {"document": {"content": "different"}}
    assert call("audit", d, profile="strict")["counts"]["CARD_MIRROR"]


def test_preference_invalid_status():
    m = call("menu", load("menu"))["document"]
    for v in ["{", '{"optin":true}']:
        result = local(m["settings"]["source"], ["whatsapp", v, 503])
        assert result["messageDynamic"] == m["variants"]["unknown"]


def test_url_and_team():
    d = load()
    s = d["flow"]["onboarding"]
    s["$enteringCustomActions"] += [
        dict(
            type="ProcessHttp",
            settings={
                "uri": "{{config.apiURL}}/items?a={{x}}",
                "method": "GET",
                "headers": {"Authorization": "Bearer {{token}}"},
            },
        ),
        dict(type="MergeContact", settings={"extras": {"Team": "Ops"}}),
    ]
    rows = [
        dict(
            id="R1",
            kind="http",
            path="{{config.apiURL}}/items",
            method="GET",
            query=["a"],
            headers={"Authorization": "Bearer {{token}}"},
        ),
        dict(id="R2", kind="team", queue="Ops"),
    ]
    for r in rows:
        r.update(source="API", stateId="onboarding")
    assert call("verify", d, requirements=rows)["ok"]
    rows[0]["method"] = "POST"
    assert not call("verify", d, requirements=rows)["ok"]


def test_partial_references():
    d = load()
    with pytest.raises(AnalysisError, match="REFERENCE_COUNT"):
        plan(
            d,
            {
                "operation": "renameScriptOutput",
                "from": "nextState",
                "to": "myState",
                "expectedReferences": 1,
            },
        )


def test_repeat_fixture():
    d = load()
    s = d["flow"]["onboarding"]
    s["$conditionOutputs"][0]["conditions"] = [
        {"source": "context", "comparison": "exists", "variable": "nextState"}
    ]
    r = call(
        "suite",
        d,
        cases=[
            dict(
                start="onboarding",
                expected_path=["onboarding", "onboarding", "end"],
                expected_reason="checkpoint",
                stop_at="end",
                mocks={
                    "onboarding:enter:0": [{"value": "onboarding"}, {"value": "end"}]
                },
            )
        ],
    )
    assert r["ok"]
