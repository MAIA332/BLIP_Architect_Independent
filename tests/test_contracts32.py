import json
import pytest
from blip_architect.integration import inventory, compile_bindings


def test_document_contract_and_union():
    text = """1. POST /sessions
2. GET /orders
1. POST /sessions
POST /sessions
CABEÇALHOS
x-key Sim Chave
CORPO DA REQUISIÇÃO
input string Sim Código de 6 caracteres
userId string Não Identificador
{"input":"xxxxxx"}
RESPOSTAS POSSÍVEIS
200 first
{"status":"ready","token":"private","ttl":60}
200 second
{"status":"challenge","hints":["private"]}
401 Rejeitada
2. GET /orders
HEADERS
Authorization: Bearer secret
Query parameters
day Yes yyyy-MM-dd
Response 200
{"ready": true}
"""
    ops = inventory(dict(data=text), [])
    post = next(o for o in ops if o["method"] == "POST")
    assert post["auth"] == {"x-key": ""}
    assert not post["body"]["userId"]["required"]
    assert post["body"]["input"]["maxLength"] == 6
    assert post["variants"]["200"]["cases"] == {
        "ready": ["token", "ttl"],
        "challenge": ["hints"],
    }
    assert "private" not in str(ops) and "secret" not in str(ops)
    get = next(o for o in ops if o["method"] == "GET")
    assert get["constraints"]["day"]["date"]
    assert get["auth"] == {"Authorization": "Bearer "}
    rows, plans, errors = compile_bindings(dict(first=post, second=get), ops)
    assert not errors and len(plans) == 2 and all(r["contract"]["line"] for r in rows)


def test_nested_postman():
    request = dict(method="GET", url="{{base}}/orders/:id?q={{customer}}")
    row = dict(
        request=request,
        response=[
            dict(code=200, body=json.dumps(v))
            for v in [dict(ok=True, id=23), dict(ok=False, reason="private")]
        ],
    )
    data = dict(
        item=[
            dict(
                item=[row, row],
                auth=dict(
                    type="apikey",
                    apikey=[
                        dict(key="key", value="X-Key"),
                        dict(key="value", value="secret"),
                    ],
                ),
            )
        ]
    )
    (op,) = inventory(dict(data=data), [])
    assert op["auth"] == {"X-Key": ""} and op["params"] == [
        ["path", "id"],
        ["query", "q"],
    ]
    assert op["variants"]["200"]["cases"] == {"true": ["id"], "false": ["reason"]}
    assert "secret" not in str(op) and "private" not in str(op)
    assert not compile_bindings({"test": op}, [op])[2]


@pytest.mark.parametrize(
    "doc",
    [
        'GET /sample\nResponse 200\n{"a":null}',
        'GET /sample\nResponse 200\n{"a":1}\n200\n{"a":"one"}',
        'GET /sample\n200\n{"a":1}\n200\n{"b":1}',
        'GET /sample\n200\n{"a":1}\nGET /sample\n200\n{"x":1}',
        'GET /sample\n401\n{"error":"denied"}',
        dict(item=[dict(request=dict(method="GET", url="/sample"), response=[])]),
    ],
)
def test_missing_or_conflicting_evidence_is_not_executable(doc):
    rows, plans, errors = compile_bindings(
        {"x": dict(method="GET", path="/sample")}, inventory(dict(data=doc), [])
    )
    assert errors and not plans and rows[0]["state"] == "incomplete"
