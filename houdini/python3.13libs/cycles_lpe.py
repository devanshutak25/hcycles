"""Custom light path expressions of the Cycles Render Settings LOP: preset packs and the check.

A pack is a JSON file in a `lpe_presets` folder of any HOUDINI_PATH entry:

    {"name": "Lighting Breakdown", "description": "...",
     "lpes": [{"name": "diffuse_direct", "expr": "C<RD>[LO]", "type": "color3f", "split": false}]}

`type` (color3f, color4f or float) and `split` (Split per LPE Tag) are optional. A pack found
earlier on HOUDINI_PATH replaces a later one of the same name, so a user or studio pack can replace
a built-in one. Save as Pack writes `$HOUDINI_USER_PREF_DIR/lpe_presets/<name>.json`.

The check is the delegate's own (hydra/session.cpp HdCyclesCheckLpe, the parser and compiler the
render uses), called through ctypes, so the LOP and the render never disagree.
"""

import ctypes
import json
import os
import re

import hou

FOLDER = "lpe_presets"
TYPES = ("color3f", "color4f", "float")
# Parameters of a Custom LPEs row (multiparm instance index in place of #)
ROW_PARMS = ("custom_lpe_enable#", "custom_lpe_name#", "custom_lpe_expr#", "custom_lpe_type#",
             "custom_lpe_split#")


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
    return {"name": row["name"], "expr": row["expr"], "type": data_type,
            "split": bool(row.get("split", False))}


def preset_rows():
    """(pack name, row) of every pack's rows."""
    return [(name, row) for name, pack in packs().items() for row in pack["lpes"]]


# Menus of the LOP (item generator scripts return [token, label, token, label, ...])

def pack_menu():
    menu = []
    for name, pack in packs().items():
        menu += [name, "%s (%d)" % (name, len(pack["lpes"]))]
    return menu


def name_menu():
    menu, seen = [], set()
    for pack, row in preset_rows():
        if row["name"] not in seen:
            seen.add(row["name"])
            menu += [row["name"], "%s    %s  (%s)" % (row["name"], row["expr"], pack)]
    return menu


def expr_menu():
    menu, seen = [], set()
    for pack, row in preset_rows():
        if row["expr"] not in seen:
            seen.add(row["expr"])
            menu += [row["expr"], "%s    %s  (%s)" % (row["expr"], row["name"], pack)]
    return menu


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

def row_parms(node, index):
    return [node.parm(parm.replace("#", str(index))) for parm in ROW_PARMS]


def rows(node):
    """The Custom LPEs rows of a node: dicts of a pack row plus `enable`."""
    result = []
    for i in range(1, node.evalParm("custom_lpes") + 1):
        enable, name, expr, data_type, split = row_parms(node, i)
        result.append({"enable": bool(enable.eval()), "name": name.eval().strip(),
                       "expr": expr.eval().strip(), "type": data_type.evalAsString(),
                       "split": bool(split.eval())})
    return result


def set_row(node, index, row):
    enable, name, expr, data_type, split = row_parms(node, index)
    enable.set(True)
    name.set(row["name"])
    expr.set(row["expr"])
    data_type.set(row["type"])
    split.set(row["split"])


# Callbacks of the LOP

def _status(text, severity):
    """The status bar message, or nothing without a UI (hython, husk: add_pack from scripts)."""
    if hou.isUIAvailable():
        hou.ui.setStatusMessage(text, severity)


def add_pack(node):
    """Append the rows of the chosen pack, but the names the list has already."""
    pack = packs().get(node.parm("lpe_pack").evalAsString())
    if not pack:
        return
    have = {row["name"] for row in rows(node)}
    new = [row for row in pack["lpes"] if row["name"] not in have]
    count = node.parm("custom_lpes")
    first = count.eval() + 1
    count.set(count.eval() + len(new))
    for i, row in enumerate(new):
        set_row(node, first + i, row)
    skipped = len(pack["lpes"]) - len(new)
    if skipped:
        _status("%d of %s are in the list already" % (skipped, pack["name"]),
                hou.severityType.Message)


def on_name(kwargs):
    """A preset name picked (or typed): its expression, type and split, unless the row has an
    expression of its own (not a preset one)."""
    node, index = kwargs["node"], kwargs["script_multiparm_index"]
    _, name, expr, _, _ = row_parms(node, index)
    presets = preset_rows()
    if expr.eval().strip() and expr.eval().strip() not in {row["expr"] for _, row in presets}:
        return
    for _, row in presets:
        if row["name"] == name.eval().strip():
            set_row(node, index, row)
            on_expr(kwargs)
            return


def on_expr(kwargs):
    """Live check of the row's expression, in the status bar."""
    node, index = kwargs["node"], kwargs["script_multiparm_index"]
    _, name, expr, _, _ = row_parms(node, index)
    text = expr.eval().strip()
    if not text:
        return
    error = check(text)
    if error:
        _status("Custom LPE %s (%s) does not render as written: %s"
                % (name.eval() or index, text, error), hou.severityType.Warning)
    elif error == "":
        _status("Custom LPE %s: %s is valid" % (name.eval() or index, text),
                hou.severityType.Message)


def save_pack(node):
    """Write the enabled rows as a pack in the user's preferences."""
    have = [row for row in rows(node) if row["enable"] and row["name"] and row["expr"]]
    if not have:
        hou.ui.displayMessage("No enabled Custom LPE rows with a name and an expression.")
        return
    button, name = hou.ui.readInput("Pack name", buttons=("Save", "Cancel"),
                                    close_choice=1, title="Save LPE Pack")
    name = name.strip()
    if button != 0 or not name:
        return
    folder = os.path.join(hou.homeHoudiniDirectory(), FOLDER)
    path = os.path.join(folder, re.sub(r"[^\w\-]+", "_", name).strip("_").lower() + ".json")
    if os.path.exists(path) and hou.ui.displayMessage(
            "Replace %s?" % path, buttons=("Replace", "Cancel"), close_choice=1) != 0:
        return
    os.makedirs(folder, exist_ok=True)
    pack = {"name": name, "description": "Saved from %s" % node.path(),
            "lpes": [{key: row[key] for key in ("name", "expr", "type", "split")}
                     for row in have]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(pack, f, indent=2)
        f.write("\n")
    hou.ui.setStatusMessage("LPE pack %s saved to %s" % (name, path), hou.severityType.Message)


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
            error = check(row["expr"])
            if error:
                problems.append("%s: %s %s: %s" % (name, row["name"], row["expr"], error))
    return problems
