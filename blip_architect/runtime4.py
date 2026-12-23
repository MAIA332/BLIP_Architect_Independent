"""Bounded, offline interpreter. No host objects, callbacks, network or filesystem."""

import re, json
from .builder import AnalysisError


def execute(settings, values, epoch=None):
    import quickjs

    fn = settings.get("function", "run")
    src = settings.get("source", "")
    raw = json.dumps(values, ensure_ascii=True, allow_nan=False)
    if (
        not re.fullmatch("[A-Za-z_$][A-Za-z0-9_$]*", fn)
        or len(src) > 64000
        or len(raw) > 128000
    ):
        raise AnalysisError("SCRIPT_LIMIT")
    ctx = quickjs.Context()
    ctx.set_memory_limit(8388608)
    ctx.set_max_stack_size(262144)
    ctx.set_time_limit(0.03)
    try:
        if type(epoch) is int:
            ctx.eval("Date.now=function(){return " + str(epoch) + ";}")
        out = ctx.eval(
            src
            + "\n;JSON.stringify("
            + fn
            + ".apply(null,JSON.parse("
            + json.dumps(raw)
            + ")))"
        )
        if not isinstance(out, str) or len(out) > 128000:
            raise ValueError()
        return json.loads(out)
    except (ValueError, quickjs.JSException, RecursionError, OverflowError) as exc:
        raise AnalysisError("SCRIPT_RUNTIME_FAILED") from exc


def sample(field):
    return dict(
        string="sample", integer=1, number=1.5, boolean=True, object={}, array=[]
    ).get(field.get("type"), "sample")


def verify_contract(actions, op, code, body, expected, variable):
    env = {k: sample(v) for k, v in op["body"].items()}
    env.update({k: "sample" for _, k in op["params"]})
    for k, rule in op.get("constraints", {}).items():
        if rule.get("date"):
            env[k] = "2025-01-01"
        if rule.get("enum"):
            env[k] = rule["enum"][0]
    for act in actions:
        s = act["settings"]
        if act["type"] == "ProcessHttp":
            if s.get("body"):
                data = json.loads(env[s["body"][2:-2]])
                if any(
                    v.get("required") and k not in data for k, v in op["body"].items()
                ):
                    raise AnalysisError("REQUEST_FIELD_MISSING")
            env[s["responseStatusVariable"]] = code
            env[s["responseBodyVariable"]] = body
        else:
            env[s["outputVariable"]] = execute(
                s, [env.get(k) for k in s["inputVariables"]]
            )
    if env.get(variable) != expected:
        raise AnalysisError("SCRIPT_CONTRACT_OUTCOME_" + str(code))
