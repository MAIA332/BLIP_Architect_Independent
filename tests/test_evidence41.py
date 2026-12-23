import pytest
from blip_architect.evidence import (
    hours,
    clock,
    learn_first,
    group_issues,
    automate,
    mocks_for,
)
from blip_architect.runtime4 import execute
from blip_architect.builder import AnalysisError


def test_calendar():
    label = "segunda a sexta, das 08h30 às 17h30"
    rule = hours(label)
    assert rule == (1, 5, 510, 1050)
    assert hours(label + " e terça a sábado das 10h às 11h") is None

    def check(day, minute):
        return execute(
            dict(source=clock(rule, -180)),
            [],
            1704067200000 + (day * 1440 + minute + 180) * 60000,
        )

    assert not check(0, 509) and check(0, 510) and check(4, 1049)
    assert not check(4, 1050) and not check(5, 600) and not check(6, 600)


def test_unique_provenance():
    def msg(text):
        return {
            "$contentActions": [
                dict(action=dict(type="SendMessage", settings=dict(content=text)))
            ],
            "$conditionOutputs": [],
        }

    first = msg("Olá este é o atendimento inicial da loja")
    back = msg("Bem vindo de volta que bom rever você")
    entry = {
        "$defaultOutput": dict(stateId="first"),
        "$conditionOutputs": [
            dict(
                stateId="back",
                conditions=[
                    dict(comparison=c, variable="contact.extras.seen", values=["true"])
                    for c in ("exists", "equals")
                ],
            )
        ],
    }
    flow = dict(first=first, back=back, entry=entry)
    assert learn_first(flow, first, back) is None
    first["$enteringCustomActions"] = [
        dict(type="MergeContact", settings=dict(extras=dict(seen="true")))
    ]
    assert learn_first(flow, first, back) == ("entry", "seen", "true")
    assert learn_first(dict(flow, duplicate=entry), first, back) is None
    with pytest.raises(AnalysisError):
        automate({}, {}, dict(example=dict(flow={"bad": None})), [], {})


def test_mock_variants():
    row = dict(
        contract=dict(
            responses={"200": {}},
            variants={"200": dict(field="required", cases={"true": [], "false": []})},
        ),
        test_statuses=[("403", "denied")],
    )
    defaults, other = mocks_for(
        {"A": {"$enteringCustomActions": [dict(type="ProcessHttp")]}}, {"A": row}
    )
    assert defaults["A:enter:0"]["body"]["required"] is True
    assert other[0][1]["body"]["required"] is False
    assert [o["status"] for _, o in other] == ["200", "403", "timeout"]


def test_groups_complete():
    groups = group_issues(["x · IA", "a · fila", "b · API", "b · API"], {})
    assert sorted(i for g in groups.values() for i in g) == list(range(4))
