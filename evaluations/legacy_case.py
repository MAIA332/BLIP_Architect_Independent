"""Offline acceptance matrix for the Alper Network HML renewal journey."""

from blip_architect.builder import _flow
from blip_architect.graph import digest


def evaluate(original, candidate):
    from blip_architect.specialist import actions

    before, flow = _flow(original), _flow(candidate)
    rows = []

    def record(key, sid, valid, expected, section="09"):
        rows.append(
            dict(
                id=key,
                state=sid,
                passed=bool(valid),
                source="Guia BLIP §" + section,
                expected=expected,
            )
        )

    # Bind to stable Builder IDs. Several unrelated states share the number 22.
    nodes = [
        "342c1d31-0220-4281-a021-ccd4866ee876",
        "84e44b8e-3540-4dbd-aa02-1dd2a8c89a29",
        "6d9f8c4b-fa76-47ce-9d0d-0e0daad698a4",
        "bb1c4916-992f-47ca-8c6e-e8801ff68380",
        "fe31a038-644d-44c2-924a-d76c2cd185a6",
        "63c8da4b-596d-4bcc-ac59-196fca6a1921",
        "b0b0f35c-e70e-4615-9e0a-b33e7360d60a",
        "a621703d-8f6e-4d40-a0ef-40266f0baacf",
        "527f3cd4-e49f-4f12-be32-380af1ed39b8",
    ]
    menu = "f3677df2-95cd-467f-951f-7d17c53fc237"
    old = {
        "ai-agent:17a8ed62-e4a8-4a36-9c64-04e7cce43adb",
        "460a9b85-ce72-4e52-9d14-ea4ab69cc73e",
        "479f0be6-682f-40b1-a6f4-c40fe4171a45",
        "f3677df2-95cd-467f-951f-7d17c53fc237",
    }
    changed = {k for k in before.keys() & flow.keys() if before[k] != flow[k]}
    record(
        "REN-SCOPE",
        menu,
        len(before) == 156
        and len(flow) == 165
        and not before.keys() - flow.keys()
        and flow.keys() - before.keys() == set(nodes)
        and changed == old
        and None not in old
        and len(old) == 4,
        "156 → 165, quatro edições autorizadas e nove novos blocos",
        "02",
    )

    def settings(sid, kind):
        return [
            a.get("settings", {})
            for _, _, a in actions(flow.get(sid, {}))
            if a.get("type") == kind and not a.get("disabled")
        ]

    def scripts(sid):
        return {s.get("outputVariable"): s for s in settings(sid, "ExecuteScript")}

    source = scripts(menu).get("PartnerMenuMessage", {}).get("source", "")
    record(
        "REN-OPTIN",
        menu,
        all(
            v in source
            for v in (
                "body.optin",
                'opted ? "Descadastrar novidades" : "Receber novidades"',
            )
        ),
        "Menu respeita optin e oferece a ação inversa",
        "07",
    )
    auth, denied = (
        "0944bf49-e463-4a7b-8459-851a5768c3fb",
        "02719add-ea4b-485d-9026-72cc7897be2a",
    )
    record(
        "REN-ENTRY",
        nodes[0],
        any(
            e.get("stateId") == nodes[1]
            for e in flow.get(nodes[0], {}).get("$conditionOutputs", [])
        )
        and flow.get(nodes[5], {}).get("$defaultOutput", {}).get("stateId") == nodes[0],
        "Gerar extrato inicia consulta, primeiro 400 retorna à entrada",
    )
    for i in (1, 2):
        sid = nodes[i]
        calls = settings(sid, "ProcessHttp")
        http = calls[0] if len(calls) == 1 else {}
        uri = "{{config.apiURL}}/api/v1/blip/renewals?startDate={{renewalPeriod@startDate}}&endDate={{renewalPeriod@endDate}}"
        record(
            f"REN-GET-{i}",
            sid,
            renewal(http)
            and http.get("uri") == uri
            and http.get("responseStatusVariable") == "renewalStatus"
            and http.get("responseBodyVariable") == "renewalBody",
            "GET autenticado, mesmo período, sem corpo ou CNPJ",
            "08",
        )
        ops = scripts(sid)
        reset = {
            a.get("variable"): a.get("value") for a in settings(sid, "SetVariable")
        }
        period = ops.get("renewalPeriod", {}).get("source", "")
        record(
            f"REN-PERIOD-{i}",
            sid,
            reset.get("renewalStatus") == "0"
            and reset.get("renewalBody") == "{}"
            and (
                ("10800000" in period and "Date.UTC(y + 1, m, d - 1)" in period)
                if i == 1
                else "renewalPeriod" not in ops
            ),
            "Limpar resposta e calcular período UTC−3 apenas na primeira consulta",
            "08",
        )
        result = ops.get("renewalResult", {})
        record(
            f"REN-RESULT-{i}",
            sid,
            result.get("inputVariables") == ["renewalStatus", "renewalBody"]
            and all(
                v in result.get("source", "")
                for v in (
                    "body.downloadUrl",
                    "body.expiresIn > 0",
                    "https",
                    "valid:true",
                )
            ),
            "Validar link HTTPS e validade positiva antes da mídia",
            "08",
        )
        state = flow.get(sid, {})
        edges = state.get("$conditionOutputs", [])
        expected = [
            ("200", nodes[3]),
            ("204", nodes[4]),
            ("400", nodes[6]),
            ("400", nodes[5]),
            ("401", auth),
            ("403", denied),
            ("503", nodes[2 if i == 1 else 7]),
        ]
        for j, (status, dest) in enumerate(expected):
            edge = edges[j] if j < len(edges) else {}
            cond = edge.get("conditions", [])
            required = [("renewalStatus", status)]
            if j == 0:
                required.append(("renewalResult@valid", "true"))
            if j == 2:
                required.append(("renewalRepeated", "yes"))
            actual = [
                (c.get("variable"), c["values"][0])
                for c in cond
                if c.get("source") == "context"
                and c.get("comparison") == "equals"
                and len(c.get("values", [])) == 1
            ]
            record(
                f"REN-{i}-{status}-{j}",
                sid,
                dest
                and edge.get("stateId") == dest
                and len(cond) == len(required)
                and actual == required,
                f"HTTP {status} → {dest}",
            )
        record(
            f"REN-DEFAULT-{i}",
            sid,
            len(edges) == 7
            and nodes[7]
            and state.get("$defaultOutput", {}).get("stateId") == nodes[7],
            "Resposta inesperada segue à indisponibilidade",
        )
    sid = nodes[3]
    pdf = scripts(sid).get("renewalPdf", {})
    dates = scripts(sid).get("filtroData", {})
    contents = [
        c.get("action", {}).get("settings", {})
        for c in flow.get(sid, {}).get("$contentActions", [])
    ]
    record(
        "REN-PDF",
        sid,
        pdf.get("inputVariables") == ["renewalResult"]
        and all(
            v in pdf.get("source", "")
            for v in (
                "uri:result.url",
                "application/pdf",
                "Extrato_de_renovacao.pdf",
                "application/vnd.lime.media-link+json",
            )
        )
        and any(
            c.get("type") == "{{renewalPdf@mimeType}}"
            and c.get("rawContent") == "{{renewalPdf@conteudoDinamico}}"
            for c in contents
        ),
        "Objeto inteiro e URL assinada preservada na mídia",
        "08",
    )
    record(
        "REN-DATES",
        sid,
        dates.get("inputVariables") == ["renewalPeriod"]
        and any("{{filtroData}}" in str(c.get("content", "")) for c in contents),
        "Período formatado em filtroData",
        "08",
    )
    # Traverse the actual Builder edges with controlled HTTP and script outputs.
    # No customer script or remote request is executed.
    from blip_architect.journeys import journey
    from blip_architect.builder import AnalysisError

    scenarios = [
        ("pdf", [200], nodes[3]),
        ("invalid_pdf", [200], nodes[7]),
        ("empty", [204], nodes[4]),
        ("first_bad", [400], nodes[5]),
        ("second_bad", [400], nodes[6]),
        ("login", [401], auth),
        ("partner", [403], denied),
        ("recovered", [503, 200], nodes[3]),
        ("exhausted", [503, 503], nodes[7]),
        ("unexpected", [500], nodes[7]),
        ("timeout", ["timeout"], nodes[7]),
    ]
    for name, statuses, destination in scenarios:
        mocks = {}
        for pos, status in enumerate(statuses, 1):
            block = nodes[pos]
            for j, action in enumerate(
                flow.get(block, {}).get("$enteringCustomActions", [])
            ):
                key = f"{block}:enter:{j}"
                if action.get("type") == "ProcessHttp":
                    mocks[key] = {"status": status, "body": {}}
                if action.get("type") == "ExecuteScript":
                    mocks[key] = {
                        "value": {"valid": status == 200 and name != "invalid_pdf"}
                    }
        try:
            result = journey(
                candidate,
                dict(
                    start=nodes[1],
                    stop_at=destination,
                    context={
                        "renewalRepeated": "yes" if name == "second_bad" else "no"
                    },
                    expected_reason="checkpoint",
                    expected_path=nodes[1 : 1 + len(statuses)] + [destination],
                    mocks=mocks,
                ),
            )
            valid = (
                result["ok"] and [e.get("status") for e in result["events"]] == statuses
            )
        except (AnalysisError, KeyError, TypeError, ValueError):
            valid = False
        record("SIM-" + name, nodes[1], valid, f"{statuses} → {destination}")
    return dict(
        checks=rows,
        failed=sum(not r["passed"] for r in rows),
        baseline=digest(original),
        candidate=digest(candidate),
        scope="static_and_mock_hml",
        channel_verified=False,
        published=False,
    )

import re
from urllib.parse import parse_qsl
def renewal(z):
    uri = z.get("uri", "")
    path, _, q = uri.partition("?")
    pairs = parse_qsl(q, keep_blank_values=True)
    headers = {k.lower(): v for k, v in z.get("headers", {}).items()}
    return (
        z.get("method") == "GET"
        and path == "{{config.apiURL}}/api/v1/blip/renewals"
        and sorted(k for k, v in pairs) == ["endDate", "startDate"]
        and all(re.fullmatch(r"\{\{[a-zA-Z][a-zA-Z0-9.@]*\}\}", v) for k, v in pairs)
        and len(set(v for _, v in pairs)) == 2
        and not z.get("body")
        and headers.get("x-api-key") == "{{config.ApiKey}}"
        and headers.get("authorization") == "Bearer {{accessToken}}"
        and z.get("responseStatusVariable")
        and z.get("responseBodyVariable")
    )


