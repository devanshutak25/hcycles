"""Wireframe overlay over the Solaris viewport, for Cycles or any other Hydra renderer.

Houdini draws no mesh wireframes over a Hydra delegate's image (KNOWN_ISSUES #49): this draws
the meshes of the displayed LOP as a hou.SimpleDrawable in wireframe mode, like Blender's
Wireframe overlay. Houdini depth-tests the wires against the renderer's depth, so back wires
are hidden; the wires are pulled toward the view by DEPTH_BIAS of their distance (along the view
ray, so they do not move on screen) so that they win the depth test against their own surface. The Cycles Tab tool "Wire Overlay" toggles it (doc/rendering.md).

    import cycles_wire_overlay
    cycles_wire_overlay.toggle()                  # all meshes
    cycles_wire_overlay.toggle(selected=True)     # meshes of the selected prims only
"""

import hou
import numpy

ALL_COLOR = (0.0, 0.0, 0.0)  # Blender's wireframe overlay: black
SELECTED_COLOR = (1.0, 0.6, 0.0)  # Blender's selected object wires: orange
POLL_MS = 300
DEPTH_BIAS = 0.002  # fraction of the distance to the view: wires on a surface tie with its depth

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


def biased_positions(points, eye, forward, ortho, bias=DEPTH_BIAS):
    """World positions (n x 3) moved toward the view by bias of their depth, on their view ray."""
    if ortho:
        return points - numpy.outer((points - eye) @ forward, forward) * bias
    return points + (eye - points) * bias


def selection_pattern(paths):
    """Prim pattern of the meshes at or below the given prim paths."""
    return "%%type:Mesh & (%s)" % " ".join("%s %s/**" % (p, p) for p in paths) if paths else ""


class _Overlay:
    def __init__(self, viewer, selected, color):
        self.viewer = viewer
        self.selected = selected
        self.key = None
        self.view_key = None
        self.base = hou.Geometry()
        self.drawable = hou.SimpleDrawable(viewer, hou.Geometry(), "cycles_wire_overlay")
        self.drawable.setDisplayMode(hou.drawableDisplayMode.WireframeMode)
        self.drawable.setWireframeColor(hou.Color(color))
        self.drawable.enable(True)
        self.drawable.show(True)

    def update(self):
        if not _shows_lops(self.viewer):
            if self.key is not None:
                self.key = None  # drawn again once the viewer is back in a LOP network
                self.drawable.show(False)
                self.viewer.curViewport().draw()
            return
        lop = self.viewer.pwd().displayNode()
        paths = tuple(str(p) for p in self.viewer.currentSceneGraphSelection()) if self.selected else ()
        # The frame: time samples of USD files move the meshes without a stage edit.
        key = (lop.path() if lop else None, self.viewer.stageSerial(), hou.frame(), paths)
        viewport = self.viewer.curViewport()
        m = viewport.cameraToModelTransform()
        view_key = (tuple(round(v, 4) for v in m.asTuple()), viewport.defaultCamera().isOrthographic())
        if key == self.key and view_key == self.view_key:
            return
        if key != self.key:
            # shortcut: rebuilds the whole wire geometry on every stage edit and frame (at most
            # every POLL_MS while dragging); upgrade to per-prim updates if large stages stutter.
            pattern = selection_pattern(paths) if self.selected else "%type:Mesh"
            self.base = stage_wire_geometry(lop, pattern) if lop and pattern else hou.Geometry()
        self.key, self.view_key = key, view_key
        geo = hou.Geometry()  # not base.freeze(), which shares its points: the bias would add up
        geo.merge(self.base)
        if geo.intrinsicValue("pointcount"):
            eye = numpy.array(hou.Vector3(0, 0, 0) * m)
            forward = numpy.array((hou.Vector3(0, 0, -1) * m - hou.Vector3(0, 0, 0) * m).normalized())
            points = numpy.frombuffer(geo.pointFloatAttribValuesAsString("P"), numpy.float32).reshape(-1, 3)
            points = biased_positions(points.astype(numpy.float64), eye, forward, view_key[1])
            geo.setPointFloatAttribValuesFromString("P", points.astype(numpy.float32).tobytes())
        self.drawable.setGeometry(geo)
        self.drawable.show(True)
        viewport.draw()

    def remove(self):
        self.drawable.show(False)
        self.drawable.enable(False)


def _shows_lops(viewer):
    pwd = viewer.pwd()
    return pwd is not None and pwd.childTypeCategory() == hou.lopNodeTypeCategory()


def _scene_viewer(viewer=None, lops=False):
    """The viewer (default: a Scene Viewer that is the current tab, one showing LOPs first).
    lops: it must show a LOP network."""
    if isinstance(viewer, hou.ContextViewer):  # the tool menu's pane in a Context Viewer
        viewer = viewer.sceneViewer()
    if not isinstance(viewer, hou.SceneViewer):  # shelf click: no pane, or a non-viewer pane
        tabs = [t for t in hou.ui.paneTabs() if t.type() == hou.paneTabType.SceneViewer]
        tabs.sort(key=lambda t: (not t.isCurrentTab(), not _shows_lops(t)))
        viewer = tabs[0] if tabs else None
    if viewer is None or (lops and not _shows_lops(viewer)):
        raise hou.OperationFailed("Wire Overlay needs a Scene Viewer showing a LOP network")
    return viewer


def _poll():
    for name, overlay in list(_overlays.items()):
        try:
            overlay.update()
        except hou.ObjectWasDeleted:  # viewer closed
            del _overlays[name]
        except hou.Error:
            pass  # stage mid-cook; try again on the next poll
    if not _overlays:
        _timer.stop()


def enable(viewer=None, selected=False, color=None):
    """Draw the wires in the scene viewer (default: see _scene_viewer): all meshes, or the meshes
    of the selected prims. Follows stage edits and the selection until disable()."""
    global _timer
    viewer = _scene_viewer(viewer, lops=True)
    disable(viewer)
    color = color or (SELECTED_COLOR if selected else ALL_COLOR)
    overlay = _Overlay(viewer, selected, color)
    try:
        overlay.update()
    except Exception:
        overlay.remove()
        raise
    _overlays[viewer.name()] = overlay
    if _timer is None:
        from PySide6 import QtCore
        _timer = QtCore.QTimer()
        _timer.timeout.connect(_poll)
    _timer.start(POLL_MS)


def disable(viewer=None):
    overlay = _overlays.pop(_scene_viewer(viewer).name(), None)
    if overlay:
        overlay.remove()


def is_enabled(viewer=None):
    return _scene_viewer(viewer).name() in _overlays


def toggle(viewer=None, selected=False):
    """Shelf tool: on (in the given mode) or off. Returns True when the overlay is on."""
    viewer = _scene_viewer(viewer)
    overlay = _overlays.get(viewer.name())
    if overlay and overlay.selected == selected:
        disable(viewer)
        return False
    enable(viewer, selected)
    return True
