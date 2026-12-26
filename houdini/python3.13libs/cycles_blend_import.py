# SPDX-FileCopyrightText: 2026 Devanshu Tak
#
# SPDX-License-Identifier: Apache-2.0

"""Imports .blend files: the user's own Blender converts them to USD in the background.

Used by the "Import Blender File" tool (toolbar/cycles.shelf). The conversion script,
blender/cycles_blend_export.py, runs in Blender. Blender is taken from the environment variable
CYCLES_BLENDER, else from its usual folders. Without Houdini:

    python cycles_blend_import.py scene.blend -o scene.usdc [--collection Name] [--frames 1 48]
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "blender" / "cycles_blend_export.py"
FILE_PATTERNS = {"win32": ("*/blender.exe",), "darwin": ("Blender*.app/Contents/MacOS/Blender",)}
FOLDERS = {"win32": os.path.join(os.environ.get("ProgramFiles", "C:/Program Files"),
                                 "Blender Foundation"),
           "darwin": "/Applications"}


class ImportFailed(Exception):
    """With a message for the user."""


def find_blender():
    """The Blender executable, the newest one of the usual folders, or None."""
    path = os.environ.get("CYCLES_BLENDER")
    if path:
        return path if os.path.isfile(path) else None

    def version(path):
        return [int(n) for n in re.findall(r"\d+", str(path))]

    found = [p for pattern in FILE_PATTERNS.get(sys.platform, ())
             for p in Path(FOLDERS[sys.platform]).glob(pattern)]
    return str(max(found, key=version)) if found else shutil.which("blender")


def run_blender(blender, blend, arguments, poll=None):
    """Runs the export script on a file. poll() is called while it runs and may raise to cancel."""
    # Not Houdini's Python, USD and OCIO: Blender has its own.
    env = {name: value for name, value in os.environ.items()
           if not name.upper().startswith(("PYTHON", "PXR_", "OCIO", "HOUDINI"))}
    command = [str(blender), "--background", "--factory-startup", "--disable-autoexec", str(blend),
               "--python-exit-code", "1", "--python", str(SCRIPT), "--", *map(str, arguments)]
    # A file, not a pipe, which would fill up and block Blender.
    with tempfile.TemporaryFile() as log:
        try:
            process = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL, stdout=log,
                                       stderr=subprocess.STDOUT,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as error:
            raise ImportFailed("Blender does not start: %s" % error)
        try:
            while process.poll() is None:
                if poll:
                    poll()
                time.sleep(0.1)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
        if process.returncode:
            log.seek(0)
            lines = log.read().decode("utf-8", "replace").strip().splitlines()
            raise ImportFailed("Blender could not convert %s:\n%s" % (blend, "\n".join(lines[-8:])))


def scan(blender, blend, poll=None):
    """{"collections": names, "frames": [first, last]} of a file."""
    with tempfile.TemporaryDirectory() as folder:
        run_blender(blender, blend, [os.path.join(folder, "scene.usdc"), "--list"], poll)
        with open(os.path.join(folder, "scene_list.json"), encoding="utf-8") as f:
            return json.load(f)


def convert(blender, blend, output, collection="", frames=None, poll=None):
    """Writes the USD file and returns the report, the lines about what is different."""
    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
    arguments = [output]
    if collection:
        arguments += ["--collection", collection]
    if frames:
        arguments += ["--frames", *frames]
    run_blender(blender, blend, arguments, poll)
    with open(os.path.splitext(output)[0] + "_report.txt", encoding="utf-8") as f:
        return f.read().strip()


def ascii_name(name):
    """A name for nodes, prims and files: Houdini's node names have no other letters."""
    name = re.sub(r"[^A-Za-z0-9_]+", "_", name)
    return "_" + name if name[:1].isdigit() else name


def output_path(blend, collection=""):
    """A new file in $HIP/usd: LOPs that use an earlier import keep it."""
    import hou
    name = ascii_name(Path(blend).stem + ("_" + collection if collection else ""))
    number = 1
    while True:
        path = "$HIP/usd/%s%s.usdc" % (name, "_%d" % number if number > 1 else "")
        if not os.path.exists(hou.text.expandString(path)):
            return path
        number += 1


def import_from_shelf(kwargs):
    import hou
    import loptoolutils

    title = "Import Blender File"
    blend = hou.ui.selectFile(title=title, pattern="*.blend", chooser_mode=hou.fileChooserMode.Read)
    if not blend:
        return None
    blend = hou.text.expandString(blend)
    blender = find_blender()
    if not blender:
        blender = hou.text.expandString(hou.ui.selectFile(
            title="Blender was not found, choose its program file") or "")
        if not blender:
            return None
        os.environ["CYCLES_BLENDER"] = blender  # Until Houdini is closed.

    def busy(message, function, *args):
        with hou.InterruptableOperation(message, long_operation_name=title,
                                        open_interrupt_dialog=True) as operation:
            return function(*args, operation.updateProgress)

    try:
        content = busy("Reading %s" % blend, scan, blender, blend)
        choices = ["Whole File"] + content["collections"]
        choice = hou.ui.selectFromList(
            choices, default_choices=(0,), exclusive=True, title=title, column_header="Import",
            message="A collection comes without the world, to use it as an asset.")
        if not choice:
            return None
        collection = choices[choice[0]] if choice[0] else ""
        first, last = content["frames"]
        button = hou.ui.displayMessage(
            "Import the animation?", buttons=("Current Frame", "Frames %d-%d" % (first, last),
                                              "Cancel"), close_choice=2, title=title)
        if button == 2:
            return None
        path = output_path(blend, collection)
        report = busy("Blender converts %s" % blend, convert, blender, blend,
                      hou.text.expandString(path), collection, (first, last) if button else None)
    except hou.OperationInterrupted:
        return None
    except ImportFailed as error:
        hou.ui.displayMessage(str(error), severity=hou.severityType.Error, title=title)
        return None
    node = loptoolutils.genericTool(kwargs, "reference" if collection else "sublayer")
    set_file(node, path, collection)
    node.setComment(report)
    if report != "Everything was translated.":
        hou.ui.displayMessage("%s was imported. Some things are different:" % Path(blend).name,
                              details=report, details_expanded=True, title=title)
    return node


def set_file(node, path, collection=""):
    node.parm("filepath1").set(path)
    if collection:
        node.setName(ascii_name(collection), unique_name=True)
        node.parm("primpath1" if node.parm("primpath1") else "primpath").set("/$OS")


def main():
    parser = argparse.ArgumentParser(description="Converts a .blend file to USD for Cycles")
    parser.add_argument("blend")
    parser.add_argument("-o", "--output", required=True)
    parser.add_argument("--collection", default="")
    parser.add_argument("--frames", nargs=2, type=int, metavar=("FIRST", "LAST"))
    parser.add_argument("--blender", default=find_blender())
    args = parser.parse_args()
    if not args.blender:
        sys.exit("Blender was not found: set CYCLES_BLENDER or use --blender")
    try:
        print(convert(args.blender, args.blend, args.output, args.collection, args.frames))
    except ImportFailed as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
