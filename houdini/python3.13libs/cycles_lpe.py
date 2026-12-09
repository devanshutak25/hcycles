"""Extra Render Vars of the Cycles Render Settings LOP: preset packs, menus, callbacks and the light
path expression check.

A pack is a JSON file in a `lpe_presets` folder of any HOUDINI_PATH entry:

    {"name": "Lighting Breakdown", "description": "...",
     "lpes": [{"name": "diffuse_direct", "expr": "C<RD>[LO]", "type": "color3f", "split": false}]}

`type` (color3f, color4f, float or float3) and `split` (Split per LPE Tag) are optional, and so is
`source_type` (lpe, the default, aov, primvar or pass: `expr` is then the AOV, primvar or Cycles
pass name). A pack found earlier on HOUDINI_PATH replaces a later one of the same name, so a user
or studio pack can replace a built-in one. Save as Preset writes
`$HOUDINI_USER_PREF_DIR/lpe_presets/<name>.json`.

The check is the delegate's own (hydra/session.cpp HdCyclesCheckLpe, the parser and compiler the
render uses), called through ctypes, so the LOP and the render never disagree.
"""

import ctypes
import json
import os
import re

import hou

FOLDER = "lpe_presets"
TYPES = ("color3f", "color4f", "float", "float3")
SOURCE_TYPES = ("lpe", "aov", "primvar", "pass")
# Parameters of an Extra Render Vars row (multiparm instance index in place of #), Karma's names
ROW_PARMS = ("enable#", "name#", "sourceType#", "sourceName#", "dataType#", "split#")
# The Cycles passes of the Cycles Pass menu (scene/pass.cpp names) and their data type: Blender's
# view layer passes, including the light passes the AOV toggles hold as light path expressions.
PASSES = [(name, "color3f") for name in (
    "diffuse_direct", "diffuse_indirect", "diffuse_color", "glossy_direct", "glossy_indirect",
    "glossy_color", "transmission_direct", "transmission_indirect", "transmission_color",
    "volume_direct", "volume_indirect", "emission", "background", "ao", "shadow_catcher",
    "visible_lights", "denoising_albedo")] + [(name, "float") for name in (
    "depth", "mist", "roughness", "object_id", "material_id", "denoising_depth", "sample_count",
    "render_time", "ray_count", "indirect_ray_count", "volume_scatter", "volume_transmit",
    "volume_majorant")] + [(name, "float3") for name in (
    "position", "normal", "uv", "denoising_normal")]


def packs():
    """{pack name: pack} of every pack on HOUDINI_PATH, in name order."""
    found = {}
    folders = list(hou.findDirectories(FOLDER) or ())
    # A folder Save as Pack created in this session may not be on the cached path yet
    user = os.path.normcase(os.path.abspath(os.path.join(hou.homeHoudiniDirectory(), FOLDER)))
    if os.path.isdir(user) and user not in (os.path.normcase(os.path.abspath(f)) for f in folders):
        folders.insert(0, user)
    for folder in reversed(folders):
        for file_name in sorted(os.listdir(folder)):
            if not file_name.endswith(".json"):
                continue
            path = os.path.join(folder, file_name)
            try:
                with open(path, encoding="utf-8") as f:
                    pack = json.load(f)
                rows = [normalize_row(row) for row in pack["lpes"]]
            except (OSError, ValueError, KeyError, TypeError) as error:
                print("Cycles LPE presets: %s skipped: %s" % (path, error))
                continue
            found[pack.get("name") or file_name[:-5]] = dict(pack, lpes=rows, path=path)
    return dict(sorted(found.items()))


def normalize_row(row):
    """A pack row with its defaults; ValueError for a row without a name or expression."""
    if not row.get("name") or not row.get("expr"):
        raise ValueError("a row needs a name and an expr")
    data_type = row.get("type", "color3f")
    if data_type not in TYPES:
        raise ValueError("type %s is not one of %s" % (data_type, ", ".join(TYPES)))
    source_type = row.get("source_type", "lpe")
    if source_type not in SOURCE_TYPES:
        raise ValueError("source_type %s is not one of %s" % (source_type, ", ".join(SOURCE_TYPES)))
    return {"name": row["name"], "expr": row["expr"], "type": data_type,
            "split": bool(row.get("split", False)), "source_type": source_type}


def preset_rows():
    """(pack name, row) of every pack's rows."""
    return [(name, row) for name, pack in packs().items() for row in pack["lpes"]]


# Menus of the LOP (item generator scripts return [token, label, token, label, ...])

def pack_menu():
    menu = []
    for name, pack in packs().items():
        menu += [name, "%s (%d)" % (name, len(pack["lpes"]))]
    return menu


def expr_menu():
    menu, seen = [], set()
    for pack, row in preset_rows():
        if row["source_type"] == "lpe" and row["expr"] not in seen:
            seen.add(row["expr"])
            menu += [row["expr"], "%s    %s  (%s)" % (row["expr"], row["name"], pack)]
    return menu


# The input stage's prims, at most this many, for the Shader AOV and Primvar menus
MENU_PRIMS = 20000


def _input_prims(node):
    from pxr import Usd
    source = node.input(0) if node.inputs() else None
    stage = source.stage() if source else None
    if not stage:
        return
    for i, prim in enumerate(stage.Traverse(Usd.TraverseInstanceProxies())):
        if i >= MENU_PRIMS:
            return
        yield prim


def aov_names(node):
    """The names of the AOV Output shader nodes on the input stage."""
    names = set()
    for prim in _input_prims(node):
        if prim.GetTypeName() == "Shader":
            info = prim.GetAttribute("info:id")
            if info and info.Get() == "cycles_aov_output":
                name = prim.GetAttribute("inputs:name")
                if name and name.Get():
                    names.add(name.Get())
    return sorted(names)


def primvar_names(node):
    """The primvars of the input stage's geometry (not the renderer's own cycles: and karma: ones)."""
    from pxr import UsdGeom
    names = set()
    for prim in _input_prims(node):
        if prim.IsA(UsdGeom.Gprim):
            for primvar in UsdGeom.PrimvarsAPI(prim).GetPrimvars():
                name = primvar.GetPrimvarName()
                if not name.startswith(("cycles:", "karma:")):
                    names.add(name)
    return sorted(names)


def source_menu(kwargs):
    """The Source menu of a row: what its Source Type offers."""
    node, index = kwargs["node"], _index(kwargs)
    source_type = node.parm("sourceType%d" % index).evalAsString()
    if source_type == "lpe":
        return expr_menu()
    if source_type == "pass":
        return [token for name, _ in PASSES for token in (name, name)]
    names = aov_names(node) if source_type == "aov" else primvar_names(node)
    return [token for name in names for token in (name, name)]


# The check

_check_function = None
_checked = {}


def _load_check():
    """HdCyclesCheckLpe of the loaded delegate, or None when it cannot be loaded."""
    global _check_function
    if _check_function is None:
        _check_function = False
        try:
            from pxr import Plug
            plugin = Plug.Registry().GetPluginWithName("hdCycles")
            plugin.Load()
            function = ctypes.CDLL(plugin.path).HdCyclesCheckLpe
            function.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int)
            function.restype = ctypes.c_int
            _check_function = function
        except Exception as error:  # an older delegate, or none: no check
            print("Cycles LPE check not available: %s" % error)
    return _check_function or None


def check(expr):
    """Why the delegate would render the expression black, "" when it renders it, None when the
    delegate cannot be asked."""
    if expr not in _checked:
        function = _load_check()
        if function is None:
            return None
        error = ctypes.create_string_buffer(1024)
        ok = function(expr.encode("utf-8"), error, len(error))
        _checked[expr] = "" if ok else error.value.decode("utf-8", "replace")
    return _checked[expr]


# Rows of a node

def _index(kwargs):
    index = kwargs.get("script_multiparm_index")
    if index is None:
        index = kwargs["parm"].multiParmInstanceIndices()[0]
    return int(index)


def row_parms(node, index):
    return [node.parm(parm.replace("#", str(index))) for parm in ROW_PARMS]


def rows(node):
    """The Extra Render Vars rows of a node: dicts of a pack row plus `enable`."""
    result = []
    for i in range(1, node.evalParm("extrarendervars") + 1):
        enable, name, source_type, source, data_type, split = row_parms(node, i)
        result.append({"enable": bool(enable.eval()), "name": name.eval().strip(),
                       "source_type": source_type.evalAsString(), "expr": source.eval().strip(),
                       "type": data_type.evalAsString(), "split": bool(split.eval())})
    return result


def set_row(node, index, row):
    enable, name, source_type, source, data_type, split = row_parms(node, index)
    enable.set(True)
    name.set(row["name"])
    source_type.set(row.get("source_type", "lpe"))
    source.set(row["expr"])
    data_type.set(row["type"])
    split.set(row["split"])


def row_status(node, parm):
    """The Status line of a row (parameter expression): the delegate's check of its expression."""
    index = parm.multiParmInstanceIndices()[0]
    if node.parm("sourceType%d" % index).evalAsString() != "lpe":
        return ""
    expr = node.evalParm("sourceName%d" % index).strip()
    if not expr:
        return ""
    error = check(expr)
    if error is None:
        return "Not checked: the Cycles delegate does not load"
    return error or "OK"


# Callbacks of the LOP

def _status(text, severity):
    """The status bar message, or nothing without a UI (hython, husk: add_pack from scripts)."""
    if hou.isUIAvailable():
        hou.ui.setStatusMessage(text, severity)


def add_pack(node, replace=False):
    """Append the rows of the chosen pack, but the names the list has already; or replace the list."""
    pack = packs().get(node.parm("rendervar_preset").evalAsString())
    if not pack:
        return
    count = node.parm("extrarendervars")
    if replace:
        count.set(0)
    have = {row["name"] for row in rows(node)}
    new = [row for row in pack["lpes"] if row["name"] not in have]
    first = count.eval() + 1
    count.set(count.eval() + len(new))
    for i, row in enumerate(new):
        set_row(node, first + i, row)
    skipped = len(pack["lpes"]) - len(new)
    if skipped:
        _status("%d of %s are in the list already" % (skipped, pack["name"]),
                hou.severityType.Message)


def clear(node):
    """Remove every row, after asking when there is a UI."""
    count = node.parm("extrarendervars")
    if count.eval() and hou.isUIAvailable() and hou.ui.displayMessage(
            "Remove all %d extra render vars?" % count.eval(), buttons=("Clear", "Cancel"),
            close_choice=1) != 0:
        return
    count.set(0)


def _auto_name(source):
    """A render var name from a source (a primvar, pass, AOV or expression)."""
    return re.sub(r"\W+", "_", source).strip("_")


def on_source_type(kwargs):
    """The data type the new Source Type usually has."""
    node, index = kwargs["node"], _index(kwargs)
    source_type = node.parm("sourceType%d" % index).evalAsString()
    node.parm("dataType%d" % index).set("float3" if source_type == "pass" and dict(PASSES).get(
        node.evalParm("sourceName%d" % index).strip()) == "float3" else "color3f")


def on_source(kwargs):
    """A source picked (or typed): the name when empty, and the preset's (or pass's) data type and
    split."""
    node, index = kwargs["node"], _index(kwargs)
    _, name, source_type, source, data_type, split = row_parms(node, index)
    text = source.eval().strip()
    if not text:
        return
    kind = source_type.evalAsString()
    if kind == "lpe":
        for _, row in preset_rows():
            if row["source_type"] == "lpe" and row["expr"] == text:
                if not name.eval().strip():
                    name.set(row["name"])
                data_type.set(row["type"])
                split.set(row["split"])
                break
    elif kind == "pass" and text in dict(PASSES):
        data_type.set(dict(PASSES)[text])
    if not name.eval().strip():
        name.set(_auto_name(text))


def save_pack(node):
    """Write the enabled rows as a pack in the user's preferences."""
    have = [row for row in rows(node) if row["enable"] and row["name"] and row["expr"]]
    if not have:
        hou.ui.displayMessage("No enabled Extra Render Vars with a name and a source.")
        return
    button, name = hou.ui.readInput("Preset name", buttons=("Save", "Cancel"),
                                    close_choice=1, title="Save Extra Render Vars Preset")
    name = name.strip()
    if button != 0 or not name:
        return
    path = pack_path(name)
    if os.path.exists(path) and hou.ui.displayMessage(
            "Replace %s?" % path, buttons=("Replace", "Cancel"), close_choice=1) != 0:
        return
    write_pack(node, name, have)
    hou.ui.setStatusMessage("Preset %s saved to %s" % (name, path), hou.severityType.Message)


def pack_path(name):
    return os.path.join(hou.homeHoudiniDirectory(), FOLDER,
                        re.sub(r"[^\w\-]+", "_", name).strip("_").lower() + ".json")


def write_pack(node, name, have):
    """Write rows (dicts of rows()) as the pack `name` in the user's preferences."""
    path = pack_path(name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    pack = {"name": name, "description": "Saved from %s" % node.path(),
            "lpes": [dict({key: row[key] for key in ("name", "expr", "type", "split")},
                          **({"source_type": row["source_type"]}
                             if row["source_type"] != "lpe" else {}))
                     for row in have]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(pack, f, indent=2)
        f.write("\n")
    return path


def self_check():
    """Every shipped pack parses, and their expressions pass the delegate's check when it loads.
    Returns the problems ([] = fine)."""
    problems = []
    found = packs()
    if not found:
        problems.append("no packs on HOUDINI_PATH (%s)" % FOLDER)
    for name, pack in found.items():
        names = [row["name"] for row in pack["lpes"]]
        if len(set(names)) != len(names):
            problems.append("%s: duplicate names" % name)
        for row in pack["lpes"]:
            error = check(row["expr"]) if row["source_type"] == "lpe" else ""
            if error:
                problems.append("%s: %s %s: %s" % (name, row["name"], row["expr"], error))
    return problems
