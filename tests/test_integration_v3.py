"""Offline regression including JS execution exclusively on fixed test fixtures."""

import json
import shutil
import subprocess
import pytest
from blip_architect.integration import inventory, compile_bindings
from blip_architect.review_scene import decorate


def fixture(method):
    schema = dict(
        type="object",
        properties={"active": {"type": "boolean"}, "count": {"type": "integer"}},
        required=["active"],
    )
    body = {"application/json": {"schema": schema}}
    entry = {
        "security": [{"session": []}],
        "responses": {"200": {"content": body}, "403": {}},
    }
    if method not in ("GET", "HEAD"):
        entry["requestBody"] = {"content": body}
    return dict(
        openapi="3.0.3",
        paths={"/sample": {method.lower(): entry}},
        components=dict(
            securitySchemes=dict(session=dict(type="http", scheme="bearer"))
        ),
    )


@pytest.mark.parametrize("method", ["GET", "POST", "HEAD", "PUT", "DELETE", "PATCH"])
def test_contract(method):
    ops = inventory(dict(data=fixture(method)), [])
    row, plans, errors = compile_bindings(
        {"item": dict(method=method, path="/sample")}, ops
    )
    assert not errors and row[0]["state"] == "mock_validated"
    assert row[0]["cases"][-1] == ["malformed", "invalid"]
    http = next(a["settings"] for a in plans["item"] if a["type"] == "ProcessHttp")
    assert http["headers"]["Authorization"].startswith("Bearer {{resource.")
    if method in ("GET", "HEAD"):
        assert "body" not in http
    else:
        assert len(row[0]["repairs"]) == 2
    if not shutil.which("node"):
        pytest.skip("optional JS replay requires Node")
    scripts = [
        a["settings"]["source"] for a in plans["item"] if a["type"] == "ExecuteScript"
    ]
    args = ["true", "4"]
    if len(scripts) == 4:
        payload = subprocess.check_output(
            ["node", "-e", scripts.pop(0) + ';console.log(run("true","4"))']
        )
        assert json.loads(payload) == dict(active=True, count=4)
    out = subprocess.check_output(
        [
            "node",
            "-e",
            scripts[0] + """
    console.log(JSON.stringify([run(200,'{"active":false}'),run(200,"{}"),run(200,"{"),run(401,"{}"),run("timeout","")]))
    """,
        ]
    )
    assert json.loads(out) == ["success", "invalid", "invalid", "error", "timeout"]


def test_no_unsafe_inference():
    cfg = {"n": dict(method="POST", path="/sample")}
    ref = dict(data="POST /sample")
    assert compile_bindings(cfg, inventory(ref, []))[2]
    ops = inventory(dict(data=fixture("POST")), [])
    assert compile_bindings(cfg, ops + ops)[2]
    data = fixture("POST")
    data["paths"]["/sample"]["post"]["requestBody"] = {
        "$ref": "https://invalid.example/file.json"
    }
    assert compile_bindings(cfg, inventory(dict(data=data), []))[2]


def test_postman_no_script_or_example_values():
    data = dict(
        item=[
            dict(
                name="List",
                request=dict(
                    method="POST",
                    url="{{base}}/sample",
                    body=dict(mode="raw", raw='{"user":"private"}'),
                    auth=dict(type="bearer"),
                ),
                event=[dict(script="throw Error()")],
                response=[dict(code=200, body='{"ok":true}')],
            )
        ]
    )
    operations = inventory(dict(data=data), [])
    assert operations[0]["body"]["user"]["type"] == "string"
    assert "private" not in str(operations) and "throw" not in str(operations)


def test_protect_existing_edge_and_cycle():
    f = {i: dict(box=[20, 10 * n, 8, 8]) for n, i in enumerate("abcde")}
    m = dict(
        roles=dict(a="message", b="wire", c="wire", d="redirect", e="bus"),
        arcs={"a": [dict(to="b")], "b": [dict(to="d")]},
    )
    g = dict(
        items=[
            dict(node="c", basis="WIRE_ORIGIN_REQUIRED", pool="origins", suggestion=""),
            dict(
                node="d", basis="REDIRECT_TARGET_REQUIRED", pool="nodes", suggestion=""
            ),
        ],
        pools=dict(nodes={k: k for k in f}, origins={"a": "Source"}),
    )
    result = decorate(g, f, m)
    assert "a" not in result["pools"]["origins"]
    assert "a" in result["items"][1]["blocked"]
    assert not {"b", "c", "e"}.intersection(result["pools"]["destinations"])


def test_path_and_query_escaping():
    doc = fixture("GET")
    path = "/items/{id}/details"
    doc["paths"][path] = doc["paths"].pop("/sample")
    op = doc["paths"][path]["get"]
    op["parameters"] = [{"in": "path", "name": "id"}, {"in": "query", "name": "filter"}]
    for count in [2, 1]:
        op["parameters"] = op["parameters"][:count]
        matrix, plans, errors = compile_bindings(
            {"i": dict(method="GET", path=path)}, inventory(dict(data=doc), [])
        )
        assert not errors, errors
        http = plans["i"][count]["settings"]
        assert "{{encoded" in http["uri"] and "/details" in http["uri"]
        assert ("?filter=" in http["uri"]) == (count == 2)


@pytest.mark.skipif(not shutil.which("node"), reason="requires Node for generated JS")
def test_variants_and_array_types():
    from blip_architect.integration import build
    doc = fixture("POST")
    schema = doc["paths"]["/sample"]["post"]["responses"]["200"]["content"]["application/json"]["schema"]
    schema["properties"]["labels"] = dict(type="array", items=dict(type="string"))
    schema["x-variants"] = dict(field="active", cases={"true": ["labels"], "false": []})
    op, = inventory(dict(data=doc), [])
    actions, _ = build("a", op)
    source = next(a["settings"]["source"] for a in actions
                  if a["settings"].get("outputVariable", "").startswith("outcome"))
    cases = [{"active":False}, {"active":True}, {"active":True,"labels":[1]}, {"active":True,"labels":["ok"]}]
    result = subprocess.check_output(["node","-e",source+"\nconsole.log(JSON.stringify("+json.dumps(cases)+".map(v=>run(200,v))))"],text=True)
    assert json.loads(result)==["success","invalid","invalid","success"]
    schema["x-variants"]["cases"]={}
    invalid, = inventory(dict(data=doc), [])
    assert "body" not in invalid
