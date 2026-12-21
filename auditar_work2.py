"""Conferência local do caso de menu. Não abre URLs nem imprime a transcrição."""

import json
import re
import sys
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify(rows):
    header = next(rows, {})
    require(
        header.get("schema") == "vg.work2.trace.v1" and header.get("run_id"),
        "Cabeçalho inválido",
    )
    require(
        header.get("state") == "completed"
        and re.fullmatch("[a-f0-9]{64}", header.get("verified_sha256") or ""),
        "Snapshot sem verificação final",
    )
    steps = [
        "figma_metadata",
        "figma_design_context",
        "flow.from_design",
        "flow.validate",
    ] + ["flow.simulate"] * 3
    paths = {("menu", "sales"), ("menu", "support"), ("menu", "invalid", "support")}
    calls = []
    for row in rows:
        data = row.get("data") or {}
        if (
            row.get("kind") == "tool"
            and data.get("tool") == "plugin.call"
            and data.get("outcome") != "planned"
        ):
            calls.append(data)
    require(len(calls) == len(steps), "Esperadas sete chamadas concluídas no piloto")
    release = None
    for i, (event, expected) in enumerate(zip(calls, steps)):
        proof = event.get("plugin_receipt") or {}
        args = event.get("arguments") or {}
        release = release or proof.get("release_id")
        require(
            release
            and proof.get("release_id") == release
            and proof.get("plugin") == "blip-architect"
            and proof.get("version") == "2.1.2",
            "Release incorreta ou alterada",
        )
        require(
            proof.get("tool_id") == expected == args.get("tool_id")
            and proof.get("ok") is True
            and event.get("outcome") == "observed",
            "Falha ou ordem incorreta em " + expected,
        )
        require(
            all(
                re.fullmatch("[a-f0-9]{64}", v or "")
                for v in (proof.get("result_sha256"), args.get("input_sha256"))
            ),
            "Hashes ausentes",
        )
        if i < 2:
            require(
                proof.get("kind") == "mcp"
                and proof.get("host") == "mcp.figma.com"
                and proof.get("remote") == ["get_metadata", "get_design_context"][i],
                "Origem MCP incorreta",
            )
            source = proof["result_sha256"]
            continue
        require(
            proof.get("receipt_id") and proof.get("kind") == "operation",
            "Recibo de operação ausente",
        )
        if i == 2:
            require(
                args.get("source_sha256") == source and not args.get("artifact_id"),
                "Origem do design não comprovada",
            )
            outputs = proof.get("outputs", [])
            require(
                len(outputs) == 1
                and outputs[0].get("id")
                and re.fullmatch("[a-f0-9]{64}", outputs[0].get("sha256", "")),
                "Saída inválida",
            )
            artifact = outputs[0]
        else:
            require(args.get("artifact_id") == artifact["id"], "Artefato trocado")
            if i >= 4:
                route = tuple(proof.get("trace", []))
                require(
                    route in paths
                    and proof.get("simulated") is True
                    and proof.get("effects_executed") is False
                    and proof.get("reason") == "terminal",
                    "Jornada repetida ou inválida",
                )
                paths.remove(route)
    return dict(missao=header["run_id"], release=release, artefato=artifact, jornadas=3)


if __name__ == "__main__":
    try:
        with Path(sys.argv[1]).open(encoding="utf-8") as stream:
            print(
                json.dumps(
                    verify(json.loads(line) for line in stream if line.strip()),
                    indent=2,
                )
            )
    except (
        OSError,
        IndexError,
        TypeError,
        KeyError,
        AttributeError,
        ValueError,
    ) as exc:
        raise SystemExit("Evidência insuficiente ou inválida. " + str(exc))
