"""Isolated compilation service, bearer-protected and safe by default.

Never point it at a public interface without TLS termination + caller isolation.
"""

import hmac
import os
import hashlib
from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel, Field
from .builder import (
    compile_solution,
    validate_builder,
    simulate,
    create_package,
    AnalysisError,
)
from .figma import interpret_file, FigmaAnalysisError
from .reference import analyze_builder_reference
from .postman_catalog import catalog_postman
from .portable import dispatch

app = FastAPI(
    title="BLIP Architect Adapter",
    version="2.4.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


class Document(BaseModel):
    document: dict


class Simulate(BaseModel):
    document: dict
    inputs: list[str] = Field(max_length=100)


def _auth(token: str | None):
    secret = os.environ.get("BLIP_ADAPTER_KEY", "")
    if len(secret) < 32:
        raise HTTPException(503, "ADAPTER_CREDENTIAL_NOT_CONFIGURED")
    if not token or not hmac.compare_digest(token, "Bearer " + secret):
        raise HTTPException(401, "ADAPTER_AUTH_REQUIRED")


def _fail(exc):
    raise HTTPException(422, str(exc)) from exc


@app.get("/health")
async def health():
    return {"status": "ok", "adapter": "blip-architect", "version": "2.4.0"}


@app.post("/v1/compile")
async def compile_api(body: Document, authorization: str | None = Header(None)):
    _auth(authorization)
    try:
        result = compile_solution(body.document)
        checks = {key: validate_builder(flow) for key, flow in result["flows"].items()}
        if not all(x["valid"] for x in checks.values()):
            raise AnalysisError("COMPILED_GRAPH_FAILED")
        return {
            "result": result,
            "validations": checks,
            "package_sha256": hashlib.sha256(create_package(body.document)).hexdigest(),
        }
    except AnalysisError as exc:
        _fail(exc)
    except (
        ValueError,
        AttributeError,
        IndexError,
        KeyError,
        TypeError,
        StopIteration,
        OverflowError,
        RecursionError,
    ) as exc:
        raise HTTPException(422, "BLIP_INVALID_INPUT") from exc


@app.post("/v1/validate")
async def validate_api(body: Document, authorization: str | None = Header(None)):
    _auth(authorization)
    try:
        return validate_builder(body.document)
    except AnalysisError as exc:
        _fail(exc)
    except (
        ValueError,
        AttributeError,
        IndexError,
        KeyError,
        TypeError,
        StopIteration,
        OverflowError,
        RecursionError,
    ) as exc:
        raise HTTPException(422, "BLIP_INVALID_INPUT") from exc


@app.post("/v1/simulate")
async def simulate_api(body: Simulate, authorization: str | None = Header(None)):
    _auth(authorization)
    try:
        return simulate(body.document, body.inputs)
    except AnalysisError as exc:
        _fail(exc)
    except (
        ValueError,
        AttributeError,
        IndexError,
        KeyError,
        TypeError,
        StopIteration,
        OverflowError,
        RecursionError,
    ) as exc:
        raise HTTPException(422, "BLIP_INVALID_INPUT") from exc


@app.post("/v1/figma/interpret")
async def interpret_figma_api(body: Document, authorization: str | None = Header(None)):
    _auth(authorization)
    try:
        return interpret_file(body.document)
    except FigmaAnalysisError as exc:
        _fail(exc)


@app.post("/v1/reference/analyze")
async def reference_analyze_api(
    body: Document, authorization: str | None = Header(None)
):
    """Privacy-preserving static audit; the incoming JSON stays inside the adapter."""
    _auth(authorization)
    try:
        return analyze_builder_reference(body.document)
    except AnalysisError as exc:
        _fail(exc)
    except (
        ValueError,
        AttributeError,
        IndexError,
        KeyError,
        TypeError,
        StopIteration,
        OverflowError,
        RecursionError,
    ) as exc:
        raise HTTPException(422, "BLIP_INVALID_INPUT") from exc


@app.post("/v1/postman/catalog")
async def postman_catalog_api(body: Document, authorization: str | None = Header(None)):
    """Return a sanitized command inventory; no HTTP requests are dispatched."""
    _auth(authorization)
    try:
        return catalog_postman(body.document)
    except AnalysisError as exc:
        _fail(exc)
    except (
        ValueError,
        AttributeError,
        IndexError,
        KeyError,
        TypeError,
        StopIteration,
        OverflowError,
        RecursionError,
    ) as exc:
        raise HTTPException(422, "BLIP_INVALID_INPUT") from exc


class PortableRequest(BaseModel):
    operation: str = Field(min_length=2, max_length=100)
    configuration: dict = Field(default_factory=dict)
    args: dict = Field(default_factory=dict)
    document: dict | None = None


@app.post("/v1/portable/execute")
async def portable_execute(
    body: PortableRequest, authorization: str | None = Header(None)
):
    _auth(authorization)
    try:
        return await dispatch(
            body.operation, body.configuration, body.args, body.document
        )
    except AnalysisError as exc:
        _fail(exc)
    except (
        ValueError,
        AttributeError,
        IndexError,
        KeyError,
        TypeError,
        StopIteration,
        OverflowError,
        RecursionError,
    ) as exc:
        raise HTTPException(422, "BLIP_INVALID_INPUT") from exc
