"""Interactive acceptance gate. Uses an authenticated Core, never raw bot keys."""

import argparse
import getpass
import re
from urllib.parse import urlsplit
from uuid import UUID
import httpx


def run(client, client_key, bot, artifact):
    def post(path, data):
        r = client.post(path, json=data)
        r.raise_for_status()
        return r.json()

    def execute(operation, args=None, file=None, write=False):
        action = {"operation_id": operation, "args": args or {}, "artifact_id": file}
        if write:
            prepared = post("approvals/prepare", action)
            if prepared["client_key"] != client_key:
                raise RuntimeError("Instalação alterada")
            print(
                operation,
                bot,
                client_key,
                action["args"],
                prepared["artifact_sha256"],
                prepared["config_sha256"],
            )
            confirmation = input(
                "Confirme com "
                + prepared["confirmation_required"]
                + " ou cancele com Enter\n"
            )
            if confirmation != prepared["confirmation_required"]:
                raise RuntimeError("Operação cancelada")
            action["approval_id"] = prepared["approval_id"]
            post(
                "approvals/" + action["approval_id"] + "/confirm",
                {"confirmation": confirmation},
            )
        result = post("execute", action)
        print(operation, result["receipt_id"], result["status"])
        if result["status"] != "succeeded":
            raise RuntimeError(
                "Resultado não confirmado. Inspecione o rascunho e o recibo."
            )
        return result

    meta = client.get(str(client.base_url).rstrip("/")).raise_for_status().json()
    actual = "/".join(
        str(meta["values"][k]["value"]) for k in ("contract_id", "builder_bot_id")
    )
    if (
        meta["plugin"] != "blip-architect"
        or meta["client_key"] != client_key
        or actual != bot
    ):
        raise RuntimeError("Destino diferente do esperado")
    if client.get("health").raise_for_status().json()["version"] != "2.2.0":
        raise RuntimeError("Versão incorreta")
    report = execute("flow.validate", file=artifact)["result"]

    def current():
        return execute("e2e.connectivity")["result"]["draft_sha256"]

    before = current()
    if before == report["sha256"]:
        raise RuntimeError("Escolha um candidato diferente")
    print(
        "Avisos",
        report["warning_count"],
        "Funções externas",
        report["external_functions"],
    )
    if (
        input("Revise o candidato e o backup. Digite BOT DESCARTAVEL " + bot + "\n")
        != "BOT DESCARTAVEL " + bot
    ):
        return
    receipt = execute(
        "publish.stage",
        dict(expected_sha256=before, reviewed_sha256=report["sha256"]),
        artifact,
        True,
    )
    print("Para recuperação pelo painel guarde o recibo", receipt["receipt_id"])
    if current() != report["sha256"]:
        raise RuntimeError("Conflito após gravação. Revisão manual obrigatória")
    execute(
        "publish.rollback", dict(source_receipt_id=receipt["receipt_id"]), write=True
    )
    if current() != before:
        raise RuntimeError("Restauração não confirmada")
    print("Rascunho restaurado e verificado", before)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for field in ("origin", "installation", "artifact", "client", "bot"):
        p.add_argument("--" + field, required=True)
    a = p.parse_args()
    u = urlsplit(a.origin)
    if (
        u.scheme != "https"
        or not u.hostname
        or u.username
        or u.password
        or u.path
        or u.query
        or u.fragment
    ):
        p.error("Origem HTTPS sem caminho")
    if not re.fullmatch("[a-z0-9-]+/[a-z0-9-]+", a.bot):
        p.error("Use contrato/bot")
    base = (
        f"{a.origin}/api/vg/specialists/installations/{UUID(a.installation)}/portable/"
    )
    with httpx.Client(
        base_url=base,
        headers={"Origin": a.origin},
        cookies={
            "vg_session": getpass.getpass("Sessão temporária do operador no Van Gogh: ")
        },
        timeout=125,
        follow_redirects=False,
        trust_env=False,
    ) as client:
        run(client, a.client, a.bot, str(UUID(a.artifact)))
