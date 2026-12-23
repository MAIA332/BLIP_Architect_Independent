import json
from pathlib import Path
import pytest
from blip_architect.evidence import operation_actions, input_field, array_field
from blip_architect.patterns import build_menu
from blip_architect.runtime4 import execute


def state(*actions):
    return {"$enteringCustomActions": list(actions)}


def http(url):
    return dict(type="ProcessHttp", settings=dict(method="POST", uri=url))


def test_same_suffix_or_multiple_domains_never_selects_a_source():
    one = http("https://a.invalid/reservations?lang=pt")
    other = http("https://b.invalid/reservations")
    collision = http("https://a.invalid/legacy/reservations")
    op = "POST /reservations"
    assert operation_actions({"a": state(one, collision)}, op) == [one]
    assert not operation_actions({"a": state(one, other)}, op)
    assert not operation_actions({"a": state(one)}, "GET /reservations")


@pytest.mark.parametrize(
    "key,local",
    [
        ("studentNumber", "enrollment"),
        ("bookingKey", "reservation"),
        ("parcel_id", "tracking"),
    ],
)
def test_dynamic_binding(key, local):
    def capture(v):
        return dict(type="SetVariable", settings=dict(variable=local, value=v))

    form = {"inputs": [key]}
    evidence = {key: {"{{" + local + "}}"}}
    first = capture("{{input.content}}")
    assert input_field({"a": state(first)}, form, evidence) == key
    assert input_field({"a": state(first, capture("fixed"))}, form, evidence) is None
    assert input_field({}, form, evidence) is None


@pytest.mark.parametrize(
    "label,field",
    [
        ("apenas uma unidade", "unidades"),
        ("only one invoice", "openInvoices"),
        ("somente um item", "items"),
    ],
)
def test_unique_array(label, field):
    row = {"contract": {"responses": {"200": {field: {"type": "array"}}}}}
    assert array_field(label, {"a": row}) == ("a", field)
    assert array_field(label, {"a": row, "b": row}) is None
    assert array_field("apenas um telefone", {"a": row}) is None


def test_custom_menu_is_local():
    doc = json.loads(Path("examples/menu.json").read_text())
    doc["communication"].update(
        fields=["hasReservation"], output="bookingMenu", section="Reservas"
    )
    doc["communication"]["on"]["title"] = "Cancelar reserva"
    doc["communication"]["off"]["title"] = "Fazer reserva"
    result = build_menu(doc, {})["document"]
    cfg = result["settings"]
    assert cfg["outputVariable"] == "bookingMenu"
    assert (
        execute(cfg, ["whatsapp", {"hasReservation": True}, 200])["messageDynamic"]
        == result["variants"]["on"]
    )
    assert (
        execute(cfg, ["whatsapp", {"enabled": True}, 200])["messageDynamic"]
        == result["variants"]["unknown"]
    )
