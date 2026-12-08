"""Wireframe overlay over the Solaris viewport, for Cycles or any other Hydra renderer.

Houdini draws no mesh wireframes over a Hydra delegate's image (KNOWN_ISSUES #49): this draws
the meshes of the displayed LOP as a hou.SimpleDrawable in wireframe mode, like Blender's
Wireframe overlay. Houdini depth-tests the wires against the renderer's depth, so back wires
are hidden. The Cycles Tab tool "Wire Overlay" toggles it (doc/rendering.md).

    import cycles_wire_overlay
    cycles_wire_overlay.toggle()                  # all meshes
    cycles_wire_overlay.toggle(selected=True)     # meshes of the selected prims only
"""

import hou

ALL_COLOR = (0.0, 0.0, 0.0)  # Blender's wireframe overlay: black
SELECTED_COLOR = (1.0, 0.6, 0.0)  # Blender's selected object wires: orange
POLL_MS = 300

_overlays = {}  # scene viewer name -> _Overlay
_timer = None


def stage_wire_geometry(lop, pattern="%type:Mesh"):
    """Polygons of the meshes of a LOP's stage that match the prim pattern, in world space."""
    geo = hou.Geometry()
    geo.importLop(lop, hou.LopSelectionRule(pattern))
    unpack = hou.sopNodeTypeCategory().nodeVerb("unpackusd::2.0")
    unpack.setParms({"output": 1})  # 1 = polygons
    out = hou.Geometry()
    unpack.execute(out, [geo])
    return out


def selection_pattern(paths):
    """Prim pattern of the meshes at or below the given prim paths."""
    return "%%type:Mesh & (%s)" % " ".join("%s %s/**" % (p, p) for p in paths) if paths else ""


class _Overlay:
    def __init__(self, viewer, selected, color):
        self.viewer = viewer
        self.selected = selected
        self.key = None
        self.drawable = hou.SimpleDrawable(viewer, hou.Geometry(), "cycles_wire_overlay")
        self.drawable.setDisplayMode(hou.drawableDisplayMode.WireframeMode)
        self.drawable.setWireframeColor(hou.Color(color))
        self.drawable.enable(True)
        self.drawable.show(True)

    def update(self):
        lop = self.viewer.pwd().displayNode()
        paths = tuple(str(p) for p in self.viewer.currentSceneGraphSelection()) if self.selected else ()
        key = (lop.path() if lop else None, self.viewer.stageSerial(), paths)
        if key == self.key:
            return
        # shortcut: rebuilds the whole wire geometry on every stage edit (at most every POLL_MS
        # while dragging); upgrade to per-prim updates if large stages stutter.
        self.key = key
        pattern = selection_pattern(paths) if self.selected else "%type:Mesh"
        geo = stage_wire_geometry(lop, pattern) if lop and pattern else hou.Geometry()
        self.drawable.setGeometry(geo)
        self.viewer.curViewport().draw()

    def remove(self):
        self.drawable.show(False)
        self.drawable.enable(False)


def _lop_viewer(viewer=None):
    viewer = viewer or hou.ui.paneTabOfType(hou.paneTabType.SceneViewer)
    if viewer is None or viewer.pwd().childTypeCategory() != hou.lopNodeTypeCategory():
        raise hou.OperationFailed("Wire Overlay needs a Scene Viewer showing a LOP network")
    return viewer


def _poll():
    for name, overlay in list(_overlays.items()):
        try:
            overlay.update()
        except hou.ObjectWasDeleted:  # viewer closed
            del _overlays[name]
        except hou.Error:
            pass  # stage mid-cook or not a LOP network now; try again on the next poll
    if not _overlays:
        _timer.stop()


def enable(viewer=None, selected=False, color=None):
    """Draw the wires in the scene viewer (default: the first one): all meshes, or the meshes
    of the selected prims. Follows stage edits and the selection until disable()."""
    global _timer
    viewer = _lop_viewer(viewer)
    disable(viewer)
    color = color or (SELECTED_COLOR if selected else ALL_COLOR)
    _overlays[viewer.name()] = overlay = _Overlay(viewer, selected, color)
    overlay.update()
    if _timer is None:
        from PySide6 import QtCore
        _timer = QtCore.QTimer()
        _timer.timeout.connect(_poll)
    _timer.start(POLL_MS)


def disable(viewer=None):
    overlay = _overlays.pop(_lop_viewer(viewer).name(), None)
    if overlay:
        overlay.remove()


def is_enabled(viewer=None):
    return _lop_viewer(viewer).name() in _overlays


def toggle(viewer=None, selected=False):
    """Shelf tool: on (in the given mode) or off. Returns True when the overlay is on."""
    viewer = _lop_viewer(viewer)
    overlay = _overlays.get(viewer.name())
    if overlay and overlay.selected == selected:
        disable(viewer)
        return False
    enable(viewer, selected)
    return True
