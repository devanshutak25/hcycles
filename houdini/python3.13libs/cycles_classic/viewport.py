# SPDX-License-Identifier: Apache-2.0
"""Optional, click-through Classic Hydra preview over one OBJ/SOP Scene Viewer."""
from dataclasses import dataclass
import math
from time import monotonic

_overlays = {}


def _rectangle(pane, viewport, scale):
    """HOM uses a lower-left origin. Qt uses top-left logical coordinates."""
    x, y, width, height = viewport
    left, top, pw, ph = pane
    x0, y0, x1, y1 = (round(v / scale) for v in (x, y, x + width, y + height))
    if not (0 <= x0 < x1 <= pw and 0 <= y0 < y1 <= ph):
        raise ValueError("The viewport lies outside its Scene Viewer")
    return left + x0, top + ph - y1, x1 - x0, y1 - y0


def _projection(corners, perspective):
    """Convert camera-space plane bounds into USD aperture and lens shift."""
    def project(x, y, z, w):
        denominator = -z if perspective else w
        if abs(denominator) < 1e-12:
            raise ValueError("Cannot project the current viewport")
        # USD aperture is in tenths of scene units for an orthographic view.
        factor = (50. if perspective else 10.) / denominator
        return x * factor, y * factor

    (left, bottom), (right, top) = (project(*corner) for corner in corners)
    result = right - left, top - bottom, (right + left) / 2, (top + bottom) / 2
    if min(result[:2]) <= 0 or not all(map(math.isfinite, result)):
        raise ValueError("Unsupported viewport projection")
    return result


@dataclass(frozen=True)
class _View:
    transform: tuple
    perspective: bool
    aperture: tuple
    clip: tuple
    size: tuple

    def author(self, stage):
        from pxr import Gf, UsdGeom

        cam = UsdGeom.Camera.Define(stage, "/Camera")
        cam.MakeMatrixXform().Set(Gf.Matrix4d(*self.transform))
        cam.CreateProjectionAttr().Set("perspective" if self.perspective else "orthographic")
        cam.CreateFocalLengthAttr().Set(50.)
        width, height, ox, oy = self.aperture
        cam.CreateHorizontalApertureAttr().Set(width)
        cam.CreateVerticalApertureAttr().Set(height)
        cam.CreateHorizontalApertureOffsetAttr().Set(ox)
        cam.CreateVerticalApertureOffsetAttr().Set(oy)
        cam.CreateClippingRangeAttr().Set(Gf.Vec2f(*self.clip))


def _read_view(hou, viewer, viewport):
    # The camera transform ends in modeling space, local to the OBJ inside SOPs.
    context = viewer.pwd()
    matrix = viewport.cameraToModelTransform()
    if context.childTypeCategory() == hou.sopNodeTypeCategory():
        while context is not None and context.type().category() != hou.objNodeTypeCategory():
            context = context.parent()
        if context is None:
            raise ValueError("No geometry object owns this SOP network")
        matrix *= context.worldTransform()
    elif context.childTypeCategory() != hou.objNodeTypeCategory():
        raise ValueError("Choose an OBJ or SOP Scene Viewer")
    camera = viewport.defaultCamera()
    perspective = camera.isPerspective()
    _, _, width, height = viewport.size()
    # A fixed NDC depth avoids the infinite far plane. Use the viewport's
    # projection so that panning, zoom and asymmetric camera gates survive.
    to_ndc = viewport.viewportToNDCTransform()
    to_camera = viewport.ndcToCameraTransform()
    corners = [tuple(hou.Vector4((x, y, .5, 1.)) * to_ndc * to_camera)
               for x, y in ((0., 0.), (width, height))]
    scale = min(.5, 960 / max(width, height, 1))
    size = max(1, round(width * scale)), max(1, round(height * scale))
    return _View(tuple(matrix.asTuple()), perspective, _projection(corners, perspective),
                 tuple(camera.clipPlanes()), size)


class _Overlay:
    def __init__(self, hou, viewer, device, samples):
        from PySide6 import QtCore, QtWidgets
        from .hydra_ipr import Session
        from .ipr_color import load_config, processor

        self.hou, self.viewer = hou, viewer
        self.name = viewer.name()
        self.view = self.rendered = self.session = None
        self.busy = False
        self.idle = 0.
        self.window = viewer.qtParentWindow()
        try:
            self.cpu = processor(load_config(hou), hou.Color.ocio_defaultDisplay(),
                                 hou.Color.ocio_defaultView())
        except Exception:
            self.cpu = None
        self.label = QtWidgets.QLabel(self.window)
        self.label.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.label.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.label.setScaledContents(True)
        self.label.hide()
        self.timer = QtCore.QTimer(self.label)
        self.timer.timeout.connect(self.tick)
        self.label.destroyed.connect(self.destroyed)
        try:
            roots = [hou.node(path) for path in ("/obj", "/mat", "/shop", "/img")]
            self.session = Session(hou, [root for root in roots if root is not None],
                                   self.snapshot, self.publish,
                                   {"cycles:device": device, "cycles:samples": samples,
                                    "cycles:use_preview_adaptive_sampling": True}, "color")
            self.timer.start(66)
        except Exception:
            self.close()
            raise

    def snapshot(self):
        from .usd_scene import classic_stage

        width, height = self.view.size
        warnings = []
        stage, path, _, _ = classic_stage(self.hou, None, self.hou.frame(), warnings,
                                          width=width, height=height)
        self.view.author(stage)
        if warnings:
            self.hou.ui.setStatusMessage(f"Cycles viewport ({len(warnings)} warnings) {warnings[0]}")
        return stage, path, width, height

    def publish(self, image, done):
        from PySide6 import QtGui
        from .ipr_color import display_pixels

        if self.session is not None and self.viewer.isCurrentTab():
            if not isinstance(image, QtGui.QImage):
                pixels = display_pixels(image, 0., self.cpu)
                height, width = pixels.shape[:2]
                image = QtGui.QImage(pixels.data, width, height, width * 4,
                                     QtGui.QImage.Format.Format_RGBA8888)
            self.label.setPixmap(QtGui.QPixmap.fromImage(image))
            self.label.show()
            self.label.raise_()

    def tick(self):
        if self.busy or self.session is None:
            return
        self.busy = True
        try:
            self.advance()
        except Exception as error:
            self.close()
            self.hou.ui.setStatusMessage(f"Cycles viewport stopped. {error}",
                                         severity=self.hou.severityType.Warning)
        finally:
            self.busy = False

    def advance(self):
        from PySide6 import QtCore, QtWidgets

        viewer = self.viewer
        if not viewer.isCurrentTab() or viewer.qtParentWindow() != self.window:
            self.close()
            return
        if (not self.window.isActiveWindow() or QtWidgets.QApplication.activePopupWidget()
                or QtWidgets.QApplication.mouseButtons() != QtCore.Qt.MouseButton.NoButton):
            self.label.hide()
            self.idle = monotonic() + .15
            return
        viewport = viewer.curViewport()
        if viewport.isFloating() or not viewport.isActive3D():
            raise ValueError("Choose a docked 3D viewport")
        pane = viewer.qtScreenGeometry()
        ratio = max(1, viewer.size()[0]) / max(1, pane.width())
        x, y, w, h = _rectangle(pane.getRect(), viewport.geometry(), ratio)
        self.label.setGeometry(QtCore.QRect(self.window.mapFromGlobal(QtCore.QPoint(x, y)),
                                            QtCore.QSize(w, h)))
        current = _read_view(self.hou, viewer, viewport)
        if current != self.view:
            self.label.hide()
            self.view = current
            self.idle = monotonic() + .15
            return
        if monotonic() < self.idle:
            return
        self._render_view(current)

    def _render_view(self, current):
        session = self.session
        resize = session.fbo is not None and (
            session.fbo.width(), session.fbo.height()) != current.size
        updated = session.update(force=resize)
        # A cook may run Qt callbacks that remove or replace this overlay.
        if self.session is not session or session.closed:
            return
        if updated:
            self.rendered = current
            self.label.hide()
        elif current != self.rendered:
            # Camera-only changes do not need to cook or translate geometry.
            current.author(session.stage)
            self.rendered = current
            session.submitting = True
            session.active = True
        if session.active:
            session.pump()
        elif self.label.pixmap() and not self.label.pixmap().isNull():
            self.label.show()

    def destroyed(self, *_):
        if _overlays.get(self.name) is self:
            del _overlays[self.name]
        session, self.session = self.session, None
        if session is not None:
            session.close()

    def close(self):
        self.timer.stop()
        self.label.hide()
        self.label.deleteLater()
        self.destroyed()


def toggle(viewer=None, *, device="CPU", samples=8):
    """Toggle one overlay on the UI thread. Never create a scene camera or LOP."""
    import hou

    if not isinstance(viewer, hou.SceneViewer):
        viewers = [v for v in hou.ui.curDesktop().paneTabs()
                   if isinstance(v, hou.SceneViewer) and v.isCurrentTab()]
        if len(viewers) != 1:
            raise ValueError("Run Cycles Viewport IPR in the intended Scene Viewer")
        viewer = viewers[0]
    name = viewer.name()
    if name in _overlays:
        _overlays[name].close()
        return False
    if device not in ("CPU", "CUDA", "OPTIX") or type(samples) is not int or samples < 1:
        raise ValueError("Choose CPU, CUDA or OPTIX and a positive sample count")
    _read_view(hou, viewer, viewer.curViewport())
    _overlays[name] = _Overlay(hou, viewer, device, samples)
    return True
