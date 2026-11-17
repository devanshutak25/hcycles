import platform
import urllib.parse
import webbrowser
import hou

try:
    from ._version import CYCLES_VERSION
except ImportError:
    CYCLES_VERSION = "5.4"

LINKS = {
    "manual": f"https://docs.blender.org/manual/en/{CYCLES_VERSION}/render/cycles/index.html",
    "support": "https://www.blender.org/support/",
    "communities": "https://www.blender.org/community/",
    "involved": "https://www.blender.org/get-involved/",
    "release_notes": f"https://developer.blender.org/docs/release_notes/{CYCLES_VERSION}/cycles/",
    "developer_docs": "https://developer.blender.org/docs/",
    "developer_forum": "https://forum.blender.org/",
    "bug": "https://projects.blender.org/cjhosken/hcycles/issues/new",
}


def _system_info():
    """Collect Houdini, USD, Cycles, and OS information for bug reports."""
    usd_version = "unknown"
    try:
        from pxr import Usd
        usd_version = ".".join(str(v) for v in Usd.GetVersion())
    except Exception:
        pass

    return "\n".join([
        "**System Information**",
        f"- Operating System: {platform.platform()}",
        f"- Houdini: {hou.applicationName()} {hou.applicationVersionString()} ({hou.applicationPlatformInfo()})",
        f"- USD: {usd_version}",
        f"- Cycles: {CYCLES_VERSION}",
        "",
        "**Short description of error**",
        "",
        "**Exact steps for others to reproduce the error**",
        "",
    ])


def _bug_report_url():
    """Return the Cycles issue URL pre-filled with Houdini system information."""
    query = urllib.parse.urlencode({"body": _system_info()})
    return f"{LINKS['bug']}?{query}"


def open_link(key):
    url = _bug_report_url() if key == "bug" else LINKS[key]
    try:
        ok = webbrowser.open(url)
    except Exception:
        ok = False
    if not ok:
        hou.ui.displayMessage(
            "Could not open a browser. Visit:\n" + url,
            title="Cycles",
        )
