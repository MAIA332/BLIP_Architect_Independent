"""Deterministic transformations for compatible Builder scripts and menus."""

import json, re
from .graph import check, digest


def whole_inputs(state, op):
    phase = op["phase"]
    check(phase in ("$enteringCustomActions", "$leavingCustomActions"), "PHASE_INVALID")
    idx = op["index"]
    check(type(idx) == int and 0 <= idx < len(state[phase]), "SCRIPT_INDEX")
    a = state[phase][idx]
    z = a["settings"]
    check(
        a["type"] == "ExecuteScript"
        and z.get("function", "run") == "run"
        and digest(z["source"]) == op["sourceSha256"],
        "SCRIPT_CONFLICT",
    )
    variables = z["inputVariables"]
    check(
        any("@" in v for v in variables) and len(variables) <= 40,
        "INPUTS_NOT_PROJECTED",
    )
    roots = []
    values = []
    for var in variables:
        name, _, prop = var.partition("@")
        check(
            re.fullmatch(r"[A-Za-z_][\w.]*", name)
            and (not _ or re.fullmatch(r"[a-zA-Z_]\w*(?:\.\w+)*", prop)),
            "INPUT_UNSUPPORTED",
        )
        if name not in roots:
            roots.append(name)
        value = "v" + str(roots.index(name))
        if prop:
            value = "readField(" + value + ", " + json.dumps(prop) + ")"
        values.append(value)
    source = z["source"]
    check(
        len(re.findall(r"\bfunction\s+run\s*\(", source)) == 1
        and not re.search(r"\bblipOriginalRun\b", source),
        "SCRIPT_ENTRY_UNSUPPORTED",
    )
    source = re.sub(
        r"\bfunction\s+run\s*\(", "function blipOriginalRun(", source, count=1
    )
    z["source"] = """function run(%s) {
    function readField(raw, path) {
        var obj = typeof raw === "string" ? JSON.parse(raw) : raw;
        var parts = path.split(".");
        for (var i=0; i<parts.length; i++) {
            if (!obj || typeof obj !== "object" ||
                !Object.prototype.hasOwnProperty.call(obj, parts[i])) throw Error("field");
            obj = obj[parts[i]];
        }
        return obj;
    }
    try { return blipOriginalRun(%s); }
    catch (e) { return false; }
}
""" % (", ".join("v" + str(i) for i in range(len(roots))), ", ".join(values)) + source
    z["inputVariables"] = roots


def build_menu(doc, args):
    """Produce validated menu variants and a self-contained classic Builder script."""
    from .specialist import wa
    from copy import deepcopy

    pref = doc["communication"]
    fields = pref.get("fields", ["enabled"])
    check(
        isinstance(fields, list)
        and 1 <= len(fields) <= 12
        and all(
            isinstance(v, str) and re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,63}", v)
            for v in fields
        ),
        "PREFERENCE_FIELDS",
    )
    output = pref.get("output", "menuMessage")
    check(
        isinstance(output, str) and re.fullmatch("[a-zA-Z][a-zA-Z0-9_]{0,63}", output),
        "PREFERENCE_OUTPUT",
    )
    check(
        pref["on"]["title"].strip()
        and pref["off"]["title"].strip()
        and pref["on"]["title"] != pref["off"]["title"],
        "PREFERENCE_LABEL",
    )
    variants = {}
    for flag in ("on", "off", "unknown"):
        payload = deepcopy(doc["payload"])
        act = payload["interactive"]["action"]
        sections = act["sections"]
        check(
            payload["interactive"]["type"] == "list" and isinstance(sections, list),
            "LIST_REQUIRED",
        )
        if flag != "unknown":
            row = deepcopy(doc["communication"][flag])
            sections.append(
                {"title": pref.get("section", "Preferências"), "rows": [row]}
            )
        check(not wa(payload), "WHATSAPP_INVALID")
        variants[flag] = payload
    code = """function run(contactSource, raw, status) {
    var menus = %s;
    var chosen = "unknown";
    try {
        var p = typeof raw === "string" ? JSON.parse(raw) : raw;
        if (String(status) === "200" && p && typeof p === "object") {
            var keys = %s, v;
            for (var n=0;n<keys.length;n++) {
                if (Object.prototype.hasOwnProperty.call(p,keys[n]) && p[keys[n]]!=null) {
                    v=p[keys[n]];break;
                }
            }
            if (typeof v === "string") v = v.trim().toLowerCase();
            if (v === true || v === "true") chosen = "on";
            if (v === false || v === "false") chosen = "off";
        }
    } catch (e) { chosen = "unknown"; }
    var menu = menus[chosen];
    if (contactSource === "whatsapp")
        return {messageDynamic: menu, mimeType: "application/json"};
    var options = [], sections = menu.interactive.action.sections;
    for (var i=0; i<sections.length; i++) {
        for (var j=0; j<sections[i].rows.length; j++) {
            var row = sections[i].rows[j];
            options.push({index:String(options.length+1), text:row.title, previewText:row.title});
        }
    }
    return {mimeType:"application/vnd.lime.select+json", messageDynamic:{
        text:menu.interactive.body.text, scope:"immediate", options:options, limitMenu:false}};
}""" % (
        json.dumps(variants, ensure_ascii=True, separators=(",", ":")),
        json.dumps(fields),
    )
    check(len(code) <= 100000, "MENU_TOO_LARGE")
    settings = {
        "function": "run",
        "source": code,
        "inputVariables": ["contactSource", "menuPreferenceBody", "menuPreferenceCode"],
        "outputVariable": output,
        "LocalTimeZoneEnabled": False,
    }
    return dict(
        ok=True,
        document=dict(variants=variants, settings=settings),
        variant_hashes={k: digest(v) for k, v in variants.items()},
        published=False,
    )
