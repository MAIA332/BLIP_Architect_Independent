"""BLIP-specific extension of the domain-agnostic Neve portable runtime.
No imported JavaScript or Postman test script is run. External commands use a
validated BLIP contract host and per-installation credentials, not arbitrary URLs.
"""

from __future__ import annotations
import os
import copy
import hashlib
import json
import re
import uuid
from datetime import datetime, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from typing import Any
from .builder import AnalysisError, validate_builder
from .reference import analyze_builder_reference
from .postman_catalog import catalog_postman
from .figma import interpret_file
from .figma_generate import generate_from_figma
from .api_blueprint import postman_to_action

MAX_BYTES = 20 * 1024 * 1024
KEY = re.compile(r"^[a-z0-9][a-z0-9-]{1,80}$")
ALLOWED_TO = {
    "postmaster@msging.net",
    "postmaster@builder.msging.net",
    "postmaster@desk.msging.net",
    "postmaster@analytics.msging.net",
}
CMD_RE = re.compile(r"^/[a-zA-Z0-9_@:/.$?&=%-]{1,1000}$")
SUBFLOW_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,79}$")


def _hash(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def _as_flow(document: dict) -> dict:
    if not isinstance(document, dict):
        raise AnalysisError("BLIP_DOCUMENT_OBJECT_REQUIRED")
    flow = document.get("flow", document)
    if not isinstance(flow, dict) or not flow:
        raise AnalysisError("BLIP_FLOW_MISSING")
    return flow


def faithful_edit(document: dict, patches: list[dict] | None = None) -> dict:
    """Lossless patch: copy every Builder metadata entry and change only named
    state fields. No shape conversion or guessed Figma routes."""
    patches = patches or []
    if len(patches) > 150:
        raise AnalysisError("BLIP_PATCH_TOO_LARGE")
    clean = copy.deepcopy(document)
    flow = _as_flow(clean)
    allowed = {
        "$title",
        "$position",
        "$defaultOutput",
        "$conditionOutputs",
        "$contentActions",
        "$enteringCustomActions",
        "$leavingCustomActions",
        "$inputSuggestions",
    }
    changed = []
    for entry in patches:
        if not isinstance(entry, dict):
            raise AnalysisError("BLIP_PATCH_INVALID")
        sid = entry.get("state_id")
        field = entry.get("field")
        if sid not in flow or field not in allowed:
            raise AnalysisError("BLIP_PATCH_STATE_OR_FIELD_FORBIDDEN")
        before = _hash(flow[sid].get(field))
        flow[sid][field] = copy.deepcopy(entry.get("value"))
        changed.append(
            {
                "state_id": sid,
                "field": field,
                "before": before,
                "after": _hash(flow[sid][field]),
            }
        )
    result = validate_layout(clean)
    if not result.get("ok", False):
        raise AnalysisError("BLIP_EDIT_VALIDATION_FAILED")
    return {
        "ok": True,
        "document": clean,
        "sha256": _hash(clean),
        "changed": changed,
        "lossless": True,
        "published": False,
        "validation": result,
    }


def validate_layout(document: dict, *, include_specialist=True, tested_exits=None) -> dict:
    flow = _as_flow(document)
    audit = analyze_builder_reference(document)
    validation = validate_builder(document,tested_exits=tested_exits)
    errors = list(validation.get("errors", []))
    for key, state in flow.items():
        if not isinstance(state, dict):
            errors.append("STATE_INVALID")
            continue
        for edge in state.get("$conditionOutputs", []):
            target = edge.get("stateId")
            if (
                isinstance(target, str)
                and not target.startswith("{{")
                and target not in flow
            ):
                errors.append("EDGE_TARGET_MISSING:" + str(key))
    from .journeys import audit as inspect

    scripts = inspect(flow, errors, validation["warnings"])
    from .specialist import findings

    for item in findings(document) if include_specialist else []:
        bucket = errors if item["severity"] == "error" else validation["warnings"]
        bucket.append(item["code"] + ":" + item["state"] + ":" + item["path"])
    return {
        "external_functions": sum(
            w.startswith("EXTERNAL_FUNCTION_REVIEW:") for w in validation["warnings"]
        ),
        "scripts_checked": scripts,
        "error_count": len(errors),
        "warning_count": len(validation["warnings"]),
        "ok": not errors,
        "state_count": len(flow),
        "errors": errors[:80],
        "warnings": validation.get("warnings", [])[:80],
        "audit": audit,
        "sha256": _hash(document),
        "published": False,
    }


def _day(dt: datetime) -> str:
    return (
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
    )[dt.weekday()]


def simulate_desk(fixtures: dict) -> dict:
    """Deterministic; uses only explicitly supplied schedule/agent fixtures."""
    if not isinstance(fixtures, dict):
        raise AnalysisError("BLIP_DESK_FIXTURES_INVALID")
    tz_name = fixtures.get("timezone", "America/Sao_Paulo")
    try:
        tz = ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError):
        raise AnalysisError("BLIP_TIMEZONE_INVALID")
    when = fixtures.get("at")
    if not isinstance(when, str):
        raise AnalysisError("BLIP_DESK_CLOCK_REQUIRED")
    try:
        dt = datetime.fromisoformat(when.replace("Z", "+00:00"))
    except ValueError:
        raise AnalysisError("BLIP_DESK_CLOCK_INVALID")
    if dt.tzinfo is None:
        raise AnalysisError("BLIP_DESK_CLOCK_TIMEZONE_REQUIRED")
    local = dt.astimezone(tz)
    queue = fixtures.get("queue")
    if not isinstance(queue, str) or not queue:
        raise AnalysisError("BLIP_QUEUE_REQUIRED")
    dates = fixtures.get("closures", [])
    closed = False
    for entry in dates:
        if (
            isinstance(entry, dict)
            and isinstance(entry.get("start"), str)
            and isinstance(entry.get("end"), str)
        ):
            start = datetime.fromisoformat(entry["start"].replace("Z", "+00:00"))
            end = datetime.fromisoformat(entry["end"].replace("Z", "+00:00"))
            if start.tzinfo is None or end.tzinfo is None:
                raise AnalysisError("BLIP_CLOSURE_TIMEZONE_REQUIRED")
            if start <= dt <= end:
                closed = True
    scheduled = False
    previous_day = (
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
    )[(local.weekday() - 1) % 7]
    for entry in fixtures.get("schedule", []):
        if not isinstance(entry, dict) or entry.get("day", "").lower() not in (
            _day(local),
            previous_day,
        ):
            continue
        try:
            start = time.fromisoformat(entry["start"])
            end = time.fromisoformat(entry["end"])
        except (KeyError, ValueError):
            raise AnalysisError("BLIP_DESK_HOURS_INVALID")
        current = local.timetz().replace(tzinfo=None)
        today = entry.get("day", "").lower() == _day(local)
        valid = (
            start <= current < end
            if start < end
            else (current >= start if today else current < end)
        )
        scheduled = scheduled or (valid and (today or start > end))
    agents = fixtures.get("agents", [])
    eligible = [
        a
        for a in agents
        if isinstance(a, dict)
        and a.get("status") == "Online"
        and queue in a.get("teams", [])
    ]
    eligible.sort(key=lambda a: str(a.get("id", "")))
    state = (
        "closed_holiday"
        if closed
        else (
            "closed_schedule"
            if not scheduled
            else ("no_agents" if not eligible else "available")
        )
    )
    return {
        "ok": True,
        "simulated": True,
        "state": state,
        "can_handoff": state == "available",
        "queue": queue,
        "at": local.isoformat(),
        "eligible_count": len(eligible),
        "effects_executed": False,
        "live_e2e": False,
    }


def figma_to_blueprint(document: dict) -> dict:
    info = interpret_file(document)
    return {
        "ok": True,
        "figma_interpretation": info,
        "publication_ready": False,
        "requires_review": [
            "frames",
            "text",
            "component_properties",
            "interaction_routes",
            "accessibility",
            "responsive_behavior",
            "blip_channel_constraints",
        ],
        "note": "Read-only Figma interpretation does not establish 1:1 Builder fidelity.",
    }


def _auth_headers(conf: dict) -> dict:
    key = conf.get("bot_key", "")
    if not isinstance(key, str) or len(key) < 10 or "\r" in key or "\n" in key:
        raise AnalysisError("BLIP_TENANT_KEY_MISSING")
    return {
        "Authorization": key if key.startswith("Key ") else "Key " + key,
        "Content-Type": "application/json",
    }


def command_host(conf: dict) -> str:
    contract = conf.get("contract_id", "")
    if not isinstance(contract, str) or not KEY.fullmatch(contract):
        raise AnalysisError("BLIP_TENANT_CONTRACT_ID_INVALID")
    return "https://" + contract + ".http.msging.net/commands"


def validate_command(command: dict, write: bool) -> dict:
    if not isinstance(command, dict):
        raise AnalysisError("BLIP_COMMAND_OBJECT_REQUIRED")
    source_method = command.get("method")
    if not isinstance(source_method, str):
        raise AnalysisError("BLIP_COMMAND_METHOD_INVALID")
    method = source_method.lower()
    if method not in (("set", "delete") if write else ("get",)):
        raise AnalysisError("BLIP_COMMAND_EFFECT_FORBIDDEN")
    recipient = command.get("to", "postmaster@msging.net")
    if recipient not in ALLOWED_TO:
        raise AnalysisError("BLIP_COMMAND_DESTINATION_FORBIDDEN")
    uri = command.get("uri", "")
    if not isinstance(uri, str) or not CMD_RE.fullmatch(uri) or ".." in uri:
        raise AnalysisError("BLIP_COMMAND_URI_FORBIDDEN")
    payload = {"id": str(uuid.uuid4()), "method": method, "to": recipient, "uri": uri}
    if write:
        if "type" not in command or "resource" not in command:
            raise AnalysisError("BLIP_COMMAND_RESOURCE_REQUIRED")
        payload["type"] = command["type"]
        payload["resource"] = command["resource"]
    return payload


def exports(flows):
    documents = [{"flow": flow} for flow in flows.values()]
    if not all(validate_layout(doc)["ok"] for doc in documents):
        raise AnalysisError("BLIP_COMPILE_INVALID")
    return {"ok": True, "bots": list(flows), "documents": documents, "published": False}


def destination(conf, write=False):
    bot = conf.get("builder_bot_id", "")
    command_host(conf)
    if not KEY.fullmatch(bot):
        raise AnalysisError("BLIP_BOT_ID_REQUIRED")
    if write and conf["contract_id"] + "/" + bot not in os.getenv(
        "BLIP_WRITE_TARGETS", ""
    ).split(","):
        raise AnalysisError("BLIP_WRITE_TARGET_DISABLED")
    return bot + "@msging.net"


async def _send(conf: dict, command: dict) -> dict:
    expected = destination(conf, command["method"] != "get")
    import httpx

    try:
        async with httpx.AsyncClient(
            trust_env=False, follow_redirects=False, timeout=35
        ) as client:
            response = await client.post(
                command_host(conf), json=command, headers=_auth_headers(conf)
            )
            response.raise_for_status()
            if len(response.content) > MAX_BYTES:
                raise AnalysisError("BLIP_COMMAND_RESPONSE_TOO_LARGE")
            result = response.json()
            if (
                not isinstance(result, dict)
                or str(result.get("status", "")).lower() != "success"
            ):
                raise AnalysisError("BLIP_COMMAND_NOT_SUCCESSFUL")
            if (
                result.get("id") != command["id"]
                or str(result.get("to", "")).split("/")[0] != expected
            ):
                raise AnalysisError("BLIP_COMMAND_IDENTITY_MISMATCH")
            return result
    except AnalysisError:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        # A timed-out mutating request may have completed remotely: do not
        # report rollback or success; caller records indeterminate state.
        raise AnalysisError("BLIP_REMOTE_RESULT_UNCONFIRMED") from exc


async def _bucket_get(conf):
    result = await _send(
        conf,
        validate_command(
            {"method": "get", "uri": "/buckets/blip_portal:builder_working_flow"}, False
        ),
    )
    if "resource" not in result:
        raise AnalysisError("BLIP_DRAFT_SNAPSHOT_UNAVAILABLE")
    data = result["resource"]
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            raise AnalysisError("BLIP_SNAPSHOT_INVALID")
    if not isinstance(data, dict):
        raise AnalysisError("BLIP_SNAPSHOT_INVALID")
    return data


async def stage_working_flow(
    conf: dict, document: dict, expected=None, reviewed=None
) -> dict:
    checked = validate_layout(document)
    if not checked["ok"]:
        raise AnalysisError("BLIP_STAGE_INVALID_FLOW")
    if reviewed != checked["sha256"]:
        raise AnalysisError("BLIP_CANDIDATE_REVIEW_REQUIRED")
    destination(conf, True)
    before = await _bucket_get(conf)
    if _hash(before) != expected:
        raise AnalysisError("BLIP_STAGE_CONFLICT")
    from .specialist import findings

    if any(item["severity"] == "error" for item in findings(document, before, True)):
        raise AnalysisError("BLIP_STAGE_REVIEW_BLOCKED")
    command = {
        "method": "set",
        "uri": "/buckets/blip_portal:builder_working_flow",
        "type": "application/json",
        "resource": document,
    }
    await _send(conf, validate_command(command, True))
    try:
        after = await _bucket_get(conf)
        if _hash(after) != _hash(document):
            raise AnalysisError("BLIP_STAGE_READBACK_MISMATCH")
    except Exception as exc:
        # Best effort restore only if current draft still matches the attempted write.
        # If current cannot be read, don't blindly overwrite another operator's edits.
        try:
            current = await _bucket_get(conf)
            if _hash(current) == _hash(document):
                await _send(
                    conf,
                    validate_command(
                        {
                            "method": "set",
                            "uri": "/buckets/blip_portal:builder_working_flow",
                            "type": "application/json",
                            "resource": before,
                        },
                        True,
                    ),
                )
        except Exception:
            pass
        raise AnalysisError("BLIP_STAGE_UNVERIFIED_REVIEW_DRAFT_MANUALLY") from exc
    return {
        "ok": True,
        "stage": "builder_working_draft",
        "published": False,
        "requires_manual_builder_publish": True,
        "before_snapshot": before,
        "before_sha256": _hash(before),
        "after_sha256": _hash(after),
        "document_verified": True,
        "live_e2e": False,
    }


async def rollback_working_flow(conf: dict, args: dict) -> dict:
    snapshot = args.get("_server_verified_snapshot")
    expected = args.get("_server_expected_current_sha256")
    if not isinstance(snapshot, dict) or not re.fullmatch(
        "[0-9a-f]{64}", str(expected)
    ):
        raise AnalysisError("BLIP_ROLLBACK_SNAPSHOT_REQUIRED")
    destination(conf, True)
    current = await _bucket_get(conf)
    if _hash(current) != expected:
        raise AnalysisError("BLIP_ROLLBACK_CONFLICT_DRAFT_CHANGED")
    await _send(
        conf,
        validate_command(
            {
                "method": "set",
                "uri": "/buckets/blip_portal:builder_working_flow",
                "type": "application/json",
                "resource": snapshot,
            },
            True,
        ),
    )
    verified = await _bucket_get(conf)
    if _hash(verified) != _hash(snapshot):
        raise AnalysisError("BLIP_ROLLBACK_READBACK_FAILED")
    return {
        "ok": True,
        "rolled_back": "builder_working_draft",
        "published_live_rollback": False,
        "sha256": _hash(verified),
        "live_e2e": False,
    }


async def dispatch(
    operation: str, configuration: dict, args: dict, document: dict | None
) -> dict:
    args = args if isinstance(args, dict) else {}
    doc = document or {}
    from . import graph
    from .builder import compile_solution

    from .specialist import OPERATIONS

    if operation in OPERATIONS:
        if operation == "specialist/diff" and not args.get("_server_comparison"):
            raise AnalysisError("BLIP_COMPARISON_REQUIRED")
        return OPERATIONS[operation](doc, args)
    if operation == "graph/index":
        return graph.index(doc, args)
    if operation == "graph/edit":
        return graph.edit(doc, args)
    if operation == "graph/compare":
        from .quality import benchmark
        other=args["_server_comparison"]
        if args.get("action")=="rollback":
            from .delivery import package,digest
            if args.get("expected_sha256")!=digest(doc) or args.get("restore_sha256")!=digest(other) or not validate_layout(other)["ok"]:
                raise AnalysisError("ROLLBACK_REFERENCE_CHANGED_OR_INVALID")
            return package([other],"Cópia anterior recuperada. Sem publicação.",dict(source=digest(doc),restored=digest(other),operation="rollback"))
        return dict(graph.compare(doc,other,args),benchmark=benchmark(doc,other))
    if operation == "flow/simulate":
        from .journeys import journey
        return journey(doc, args)
    if operation == "flow/from-design":
        # A small, explicit text-only template. No code, URLs or actions from the design.
        if set(args) != {"menu", "sales", "support", "invalid"} or any(
            not isinstance(v, str) or not v.strip() or len(v)>800 or
            any(mark in v for mark in ("{{", "}}", "<script", "://"))
            for v in args.values()
        ):
            raise AnalysisError("BLIP_DESIGN_COPY_INVALID")
        edges=[{"to":target,"conditions":[{"comparison":"equals","values":[value]}]}
               for value,target in (("1","sales"),("2","support"))]
        states=[{"id":key,"messages":[args[key]],"transitions":edges,"fallback":"invalid"}
                for key in ("menu","invalid")]
        states.extend({"id":key,"messages":[args[key]],"input":False,"terminal":True}
                      for key in ("sales","support"))
        doc={"schema_version":"1.0","bots":[{"id":"main","role":"main","start":"menu","states":states}]}
        return exports(compile_solution(doc)["flows"])
    if operation == "flow/compile":
        flows = compile_solution(doc)["flows"]
        return {
            **exports(flows),
            "manual_setup": doc.get("manual_setup", []),
            "routes": doc.get("routes", []),
        }
    if operation == "reference/analyze":
        return {"ok": True, "result": analyze_builder_reference(doc)}
    if operation == "postman/catalog":
        inventory = catalog_postman(doc)
        offset = args.get("offset", 0)
        if type(offset) is not int or not 0 <= offset <= inventory["operations"]:
            raise AnalysisError("POSTMAN_OFFSET_INVALID")
        inventory["requests"] = inventory["requests"][offset:offset+50]
        inventory["offset"] = offset
        inventory["next_offset"] = offset+50 if offset+50 < inventory["operations"] else None
        return {"ok": True, "result": inventory}
    if operation == "api/blueprint":
        return postman_to_action(doc, args.get("request_index", -1))
    if operation == "flow/validate":
        from .quality import audit
        report=validate_layout(doc)
        if report["ok"]:
            details=audit(doc)
            report.update(functional_issues=len(details["issues"]),functional_preview=details["issues"][:15],functional_certified=False)
        return report
    if operation == "flow/edit":
        if "action" in args:
            from .maintenance import maintain
            return maintain(doc,args)
        return faithful_edit(doc, args.get("patches", []))
    if operation == "desk/simulate":
        return simulate_desk(args)
    if operation == "figma/interpret":
        return figma_to_blueprint(doc)
    if operation == "figma/generate":
        if args.get("pipeline") or args.get("_server_review"):
            from .design_pipeline import run
            return run(doc,args)
        result = generate_from_figma(doc, args.get("mapping", {}))
        flows = result.pop("generated")["flows"]
        return {**result, **exports(flows)}
    if operation == "commands/read":
        response = await _send(
            configuration, validate_command(args.get("command", {}), False)
        )
        return {"ok": True, "document": response, "remote_effect": "read"}
    if operation == "commands/write":
        destination(configuration, True)
        command = validate_command(args.get("command", {}), True)
        if (
            command["uri"] != "/event-track"
            or command["to"] != "postmaster@analytics.msging.net"
            or command["method"] != "set"
        ):
            raise AnalysisError("BLIP_WRITE_ROUTE_DISABLED")
        await _bucket_get(configuration)
        response = await _send(configuration, command)
        return {"ok": True, "document": response, "remote_effect": "external_write"}
    if operation == "publish/stage":
        return await stage_working_flow(
            configuration, doc, args.get("expected_sha256"), args.get("reviewed_sha256")
        )
    if operation == "publish/rollback":
        return await rollback_working_flow(configuration, args)
    if operation == "publish/live":
        raise AnalysisError(
            "BLIP_MAIN_FLOW_PROGRAMMATIC_PUBLISH_NOT_DOCUMENTED_MANUAL_BUILDER_PUBLISH_REQUIRED"
        )
    if operation == "draft/snapshot":
        destination(configuration, True)
        draft = await _bucket_get(configuration)
        if args.get("expected_sha256") != _hash(draft):
            raise AnalysisError("BLIP_STAGE_CONFLICT")
        if args.get("reviewed_sha256") != _hash(doc):
            raise AnalysisError("BLIP_CANDIDATE_REVIEW_REQUIRED")
        return {"ok": True, "before_snapshot": draft, "before_sha256": _hash(draft)}
    if operation == "e2e/connectivity":
        # Documented Builder bucket read, not an undocumented /ping command.
        # A successful response verifies tenant key, contract routing and read
        # permission ONLY; it does not validate real chat/Desk behavior.
        draft = await _bucket_get(configuration)
        return {
            "ok": True,
            "builder_draft_readable": True,
            "draft_sha256": _hash(draft),
            "scope": "builder_read_only_connectivity",
            "end_to_end_conversation_tested": False,
        }
    raise AnalysisError("BLIP_PORTABLE_OPERATION_UNSUPPORTED")
