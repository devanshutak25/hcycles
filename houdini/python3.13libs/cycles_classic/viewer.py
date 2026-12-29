# SPDX-License-Identifier: Apache-2.0
"""Shared Cycles Hydra and Classic standalone preview panel."""

import os
import tempfile
from time import monotonic
import weakref


def _expose(rgba, stops):
    """Adjust the standalone driver's gamma-2.2 PNG preview, preserving alpha."""
    gain = 2 ** (stops / 2.2)
    table = bytes(min(255, round(i * gain)) for i in range(256))
    result = bytearray(rgba.translate(table))
    result[3::4] = rgba[3::4]
    return result


def _renderer(device="CPU", samples=8):
    from .scene import render_snapshot

    # Each Controller serializes its writes. Keep the directory alive until
    # even a cancelled worker has exited, independent of the panel's lifetime.
    directory = tempfile.TemporaryDirectory(prefix="cycles-classic-")

    def preview(xml, cancel):
        return render_snapshot(xml, os.path.join(directory.name, "preview.png"),
                               samples=samples, device=device, cancel=cancel)

    weakref.finalize(preview, directory.cleanup)
    return preview


class _HistoryControls:
    """Keep the latest live image separate from the selected comparison."""

    def __init__(self, history, widgets, layout, display, make_image):
        self.history = history
        self.display = display
        self.make_image = make_image
        self.live = None
        self.capture = widgets.QPushButton("Save Live")
        self.capture.setEnabled(False)
        self.a = widgets.QComboBox()
        self.b = widgets.QComboBox()
        self.mode = widgets.QComboBox()
        self.mode.addItems(["Live", "A", "B", "Wipe", "Difference"])
        self.wipe = widgets.QSpinBox()
        self.wipe.setRange(0, 100)
        self.wipe.setSuffix("%")
        self.wipe.setValue(50)
        self.clear = widgets.QPushButton("Clear")
        row = widgets.QHBoxLayout()
        for widget in (self.capture, widgets.QLabel("A"), self.a, widgets.QLabel("B"),
                       self.b, self.mode, self.wipe, self.clear):
            row.addWidget(widget)
        layout.addLayout(row)
        self.error = widgets.QLabel()
        self.error.hide()
        layout.addWidget(self.error)
        self.capture.clicked.connect(self.save)
        self.clear.clicked.connect(self.reset)
        for box in (self.a, self.b, self.mode):
            box.currentIndexChanged.connect(self.redraw)
        self.wipe.valueChanged.connect(self.redraw)
        self.redraw()

    def publish(self, image):
        self.live = image
        self.capture.setEnabled(True)
        if self.showing_live:
            self.display(image)

    def save(self):
        try:
            version = self.history.capture(self.live.width(), self.live.height(),
                                           self.live.constBits())
        except ValueError as error:
            self.error.setText(str(error))
            self.error.show()
            return
        versions = self.history.versions
        previous = self.a.currentData()
        self.populate(self.a, previous if previous in versions else versions[0])
        self.populate(self.b, version)
        self.redraw()

    def populate(self, box, selected):
        blocked = box.blockSignals(True)
        try:
            box.clear()
            for version in self.history.versions:
                box.addItem(f"v{version}", version)
            box.setCurrentIndex(box.findData(selected))
        finally:
            box.blockSignals(blocked)

    def reset(self):
        self.mode.setCurrentIndex(0)
        self.history.clear()
        self.populate(self.a, None)
        self.populate(self.b, None)
        self.redraw()

    def redraw(self):
        mode = self.mode.currentText()
        for widget in (self.a, self.b, self.mode, self.clear):
            widget.setEnabled(bool(self.history.versions))
        self.wipe.setEnabled(mode == "Wipe")
        self.error.hide()
        image = self.live
        self.showing_live = mode == "Live"
        if not self.showing_live:
            try:
                image = self.make_image(*self.history.compare(
                    mode, self.a.currentData(), self.b.currentData(), self.wipe.value()))
            except ValueError as error:
                self.showing_live = True
                self.error.setText(f"{error} · Showing live preview")
                self.error.show()
        if image is not None:
            self.display(image)


def createInterface():
    import hou
    from PySide6 import QtCore, QtGui, QtWidgets
    from .camera import is_camera
    from .ipr import Controller
    from .scene import export

    class Cameras(QtWidgets.QComboBox):
        def refresh(self):
            path = self.currentText().strip()
            if not path:
                path = next((n.path() for n in reversed(hou.selectedNodes()) if is_camera(n)), "")
            self.clear()
            root = hou.node("/obj")
            if root is not None:
                self.addItems(sorted(n.path() for n in root.children() if is_camera(n)))
            if path:
                self.setEditText(path)

        def showPopup(self):
            self.refresh()
            super().showPopup()

    class ImageView(QtWidgets.QLabel):
        def __init__(self):
            super().__init__("Select a camera and press Start")
            self.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored,
                               QtWidgets.QSizePolicy.Policy.Ignored)
            self.setMinimumSize(120, 80)
            self.setStyleSheet("background: #191919; color: #bbb")
            self.source = None
            self.display = None

        def expose(self, stops):
            if self.source is None:
                return
            image = self.source
            if stops:
                pixels = _expose(bytes(image.constBits()), stops)
                image = QtGui.QImage(pixels, image.width(), image.height(),
                                     image.bytesPerLine(), image.format())
            self.display = QtGui.QPixmap.fromImage(image)
            self.fit()

        def fit(self):
            if self.display is not None:
                self.setPixmap(self.display.scaled(
                    self.size(), QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                    QtCore.Qt.TransformationMode.SmoothTransformation))

        def resizeEvent(self, event):
            super().resizeEvent(event)
            self.fit()

    class Viewer(QtWidgets.QWidget):
        def __init__(self):
            super().__init__()
            self.controller = None
            self.camera = Cameras()
            self.camera.setEditable(True)
            self.camera.setInsertPolicy(QtWidgets.QComboBox.InsertPolicy.NoInsert)
            self.camera.lineEdit().setPlaceholderText("/obj/cam1")
            self.camera.refresh()
            self.exposure = QtWidgets.QDoubleSpinBox()
            self.exposure.setRange(-10, 10)
            self.exposure.setSingleStep(0.25)
            self.exposure.setSuffix(" EV")
            self.start_button = QtWidgets.QPushButton("Start")
            self.stop_button = QtWidgets.QPushButton("Stop")
            self.stop_button.setEnabled(False)
            self.view = ImageView()
            self.status = QtWidgets.QLabel("Stopped")
            self.status.setTextFormat(QtCore.Qt.TextFormat.PlainText)
            self.status.setWordWrap(True)
            self.status.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
            self.warning = QtWidgets.QLabel()
            self.warning.setTextFormat(QtCore.Qt.TextFormat.PlainText)
            self.warning.setWordWrap(True)
            self.warning.hide()

            layout = QtWidgets.QVBoxLayout(self)
            self.source = QtWidgets.QComboBox()
            self.source.addItems(["Classic IPR (OBJ)", "Solaris IPR (LOP)", "Classic standalone"])
            source_row = QtWidgets.QHBoxLayout()
            source_row.addWidget(self.source, 1)
            self.rop = None
            self.rop_state = {}
            self.link_rop = QtWidgets.QPushButton("Use selected Classic ROP")
            self.link_rop.setToolTip(
                "Follow the selected Classic ROP camera, world, scene root and output resolution. "
                "Device, samples (up to 4096), denoise and adaptive sampling follow until overridden here. "
                "Preview size, exposure and pass remain local. No ROP values are changed.")
            self.link_rop.clicked.connect(self.toggle_rop)
            source_row.addWidget(self.link_rop)
            layout.addLayout(source_row)
            self.lop = QtWidgets.QLineEdit()
            self.lop.setPlaceholderText("LOP path, e.g. /stage/OUT")
            self.pick = QtWidgets.QPushButton("Use selected LOP")
            self.pick.clicked.connect(self.pick_lop)
            stage_row = QtWidgets.QHBoxLayout()
            stage_row.addWidget(self.lop, 1)
            stage_row.addWidget(self.pick)
            layout.addLayout(stage_row)
            self.usd_camera = QtWidgets.QLineEdit()
            self.usd_camera.setPlaceholderText("USD camera path (blank uses scene settings or first camera)")
            cameras = QtWidgets.QHBoxLayout()
            cameras.addWidget(QtWidgets.QLabel("Camera"))
            cameras.addWidget(self.camera, 1)
            cameras.addWidget(self.usd_camera, 1)
            layout.addLayout(cameras)
            controls = QtWidgets.QHBoxLayout()
            controls.addWidget(QtWidgets.QLabel("Exposure"))
            controls.addWidget(self.exposure)
            controls.addStretch()
            controls.addWidget(self.start_button)
            controls.addWidget(self.stop_button)
            layout.addLayout(controls)
            quality = QtWidgets.QHBoxLayout()
            self.device = QtWidgets.QComboBox()
            self.device.addItems(["CPU", "CUDA", "OPTIX"])
            self.samples = QtWidgets.QSpinBox()
            self.samples.setRange(1, 4096)
            self.samples.setValue(8)
            self.samples.setKeyboardTracking(False)
            self.scale = QtWidgets.QComboBox()
            for divisor in (1, 2, 4, 8):
                self.scale.addItem(f"{100 / divisor:g}%", divisor)
            for label, field in (("Device", self.device), ("Samples", self.samples),
                                 ("Preview size", self.scale)):
                quality.addWidget(QtWidgets.QLabel(label))
                quality.addWidget(field)
            layout.addLayout(quality)
            updates = QtWidgets.QHBoxLayout()
            self.auto = QtWidgets.QCheckBox("Live updates")
            self.auto.setChecked(True)
            self.auto.setToolTip("Turn off automatic scene scans while editing heavy scenes.")
            updates.addWidget(self.auto)
            self.reload = QtWidgets.QPushButton("Refresh")
            self.reload.setToolTip("Rebuild the preview from the current scene.")
            self.reload.setEnabled(False)
            updates.addWidget(self.reload)
            updates.addStretch()
            layout.addLayout(updates)
            self.show_settings = QtWidgets.QToolButton()
            self.show_settings.setText("IPR settings")
            self.show_settings.setCheckable(True)
            updates.addWidget(self.show_settings)
            self.advanced = QtWidgets.QGroupBox()
            self.show_settings.toggled.connect(self.advanced.setVisible)
            details = QtWidgets.QGridLayout(self.advanced)
            self.aov = QtWidgets.QComboBox()
            for label, token in (("Beauty", "color"), ("Depth", "depth"), ("Normals", "normal"),
                                 ("Ray count", "ray_count")):
                self.aov.addItem(label, token)
            details.addWidget(QtWidgets.QLabel("Pass"), 0, 0)
            details.addWidget(self.aov, 0, 1)
            self.aov.activated.connect(self.change_pass)
            self.settings = {}
            for i, (label, token, enabled) in enumerate((
                    ("Denoise", "integrator:use_denoise", False),
                    ("Adaptive sampling", "use_preview_adaptive_sampling", True),
                    ("Light tree", "integrator:use_light_tree", True),
                    ("Reflective caustics", "integrator:caustics_reflective", True),
                    ("Refractive caustics", "integrator:caustics_refractive", True))):
                field = QtWidgets.QCheckBox(label)
                field.setChecked(enabled)
                field.toggled.connect(self.restart)
                details.addWidget(field, 1 + i // 2, i % 2)
                self.settings["cycles:" + token] = field
            self.world_label = QtWidgets.QLabel("World")
            self.world = QtWidgets.QLineEdit()
            self.world.setPlaceholderText("World node path (optional)")
            self.world.setToolTip("Absolute Houdini node path. Blank uses scene lighting.")
            self.world.editingFinished.connect(self.refresh)
            self.pick_world = QtWidgets.QPushButton("Pick")
            self.pick_world.clicked.connect(self.choose_world)
            details.addWidget(self.world_label, 4, 0)
            world_row = QtWidgets.QHBoxLayout()
            world_row.addWidget(self.world, 1)
            world_row.addWidget(self.pick_world)
            details.addLayout(world_row, 4, 1)
            self.linear_frame = None
            self.buffer_error = ""
            self.cpu = self.config = None
            self.display = QtWidgets.QComboBox()
            self.ocio_view = QtWidgets.QComboBox()
            for row, (label, combo) in enumerate((("Display", self.display),
                                                  ("View", self.ocio_view)), 5):
                combo.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
                combo.setMinimumContentsLength(10)
                details.addWidget(QtWidgets.QLabel(label), row, 0)
                details.addWidget(combo, row, 1)
            self.color_note = QtWidgets.QLabel()
            self.color_note.setTextFormat(QtCore.Qt.TextFormat.PlainText)
            self.color_note.setWordWrap(True)
            details.addWidget(self.color_note, 7, 0, 1, 2)
            self.display.activated.connect(self.choose_display)
            self.ocio_view.activated.connect(self.choose_view)
            self.display.addItem("Gamma 2.2 fallback", "")
            self.config_error = ""
            try:
                from .ipr_color import load_config
                self.config = load_config(hou)
                for name in self.config.getDisplays():
                    self.display.addItem(name, name)
                if self.display.count() > 1:
                    preferred = hou.Color.ocio_defaultDisplay() or self.config.getDefaultDisplay()
                    self.display.setCurrentIndex(max(1, self.display.findData(preferred)))
            except Exception as error:
                self.config_error = str(error)
            self.choose_display()
            layout.addWidget(self.advanced)
            self.history = None
            try:
                from cycles_render_history import RenderHistory
            except ModuleNotFoundError as error:
                if error.name != "cycles_render_history":
                    raise
            else:
                def make_image(width, height, pixels):
                    return QtGui.QImage(pixels, width, height, width * 4,
                                        QtGui.QImage.Format.Format_RGBA8888).copy()

                compare = QtWidgets.QToolButton()
                compare.setText("History")
                compare.setCheckable(True)
                updates.addWidget(compare)
                section = QtWidgets.QWidget()
                section.hide()
                compare.toggled.connect(section.setVisible)
                layout.addWidget(section)
                rows = QtWidgets.QVBoxLayout(section)
                rows.setContentsMargins(0, 0, 0, 0)
                self.history = _HistoryControls(RenderHistory(), QtWidgets, rows,
                                                self.display_image, make_image)
            layout.addWidget(self.view, 1)
            layout.addWidget(self.status)
            layout.addWidget(self.warning)

            self.poll = QtCore.QTimer(self)
            self.poll.timeout.connect(self.pump)
            self.first_preview = QtCore.QTimer(self)
            self.first_preview.setSingleShot(True)
            self.first_preview.setTimerType(QtCore.Qt.TimerType.PreciseTimer)
            self.first_preview.timeout.connect(lambda: self.pump(early=True))
            self.live = QtCore.QTimer(self)
            self.fast_scan = False
            self.live.timeout.connect(self.check_scene)
            self.camera.activated.connect(self.refresh)
            self.camera.lineEdit().editingFinished.connect(self.refresh)
            self.exposure.valueChanged.connect(self.regrade)
            self.start_button.clicked.connect(self.start)
            self.stop_button.clicked.connect(self.stop)
            self.auto.toggled.connect(self.set_live)
            self.reload.clicked.connect(self.restart)
            self.device.activated.connect(self.restart)
            self.samples.valueChanged.connect(self.restart)
            self.scale.activated.connect(self.refresh)
            self.source.currentIndexChanged.connect(self.change_source)
            self.lop.editingFinished.connect(self.refresh)
            self.usd_camera.editingFinished.connect(self.refresh)
            self.change_source()

        def change_source(self, *_):
            self.stop()
            self.unlink_rop()
            self.link_rop.setVisible(self.source.currentIndex() == 0)
            solaris = self.source.currentIndex() == 1
            self.camera.setVisible(not solaris)
            for field in (self.lop, self.pick, self.usd_camera):
                field.setVisible(solaris)
            hydra = self.source.currentIndex() != 2
            self.linear_frame = None
            self.buffer_error = ""
            for widget in (self.world_label, self.world, self.pick_world):
                widget.setVisible(self.source.currentIndex() == 0)
            self.color_controls()
            self.show_settings.setVisible(hydra)
            self.advanced.setVisible(hydra and self.show_settings.isChecked())
            if self.history is not None:
                self.history.mode.setCurrentIndex(0)
                self.history.live = None
                self.history.capture.setEnabled(False)
            self.view.source = self.view.display = None
            if solaris:
                self.view.setText("Select a LOP in the network editor and press Start")
            elif not self.camera.currentText().strip():
                self.view.setText("Create a Camera in /obj, then press Start")
            else:
                self.view.setText("Select a camera and press Start")

        def choose_world(self, *_):
            path = hou.ui.selectNode(title="Choose a Classic world node")
            if path:
                self.world.setText(path)
                self.refresh()

        def choose_display(self, *_):
            self.ocio_view.clear()
            name = self.display.currentData()
            if name:
                try:
                    self.ocio_view.addItems(list(self.config.getViews(name)))
                    preferred = hou.Color.ocio_defaultView()
                    if self.ocio_view.findText(preferred) < 0:
                        preferred = self.config.getDefaultView(name)
                    self.ocio_view.setCurrentText(preferred)
                except Exception as error:
                    self.config_error = str(error)
                    self.display.setCurrentIndex(0)
            self.choose_view()

        def choose_view(self, *_):
            from .ipr_color import processor
            self.cpu = None
            name = self.display.currentData()
            if name:
                try:
                    self.cpu = processor(self.config, name, self.ocio_view.currentText())
                    self.config_error = ""
                except Exception as error:
                    self.config_error = str(error)
            self.color_controls()
            if self.linear_frame is not None:
                self.regrade()

        def color_controls(self):
            raw = self.source.currentIndex() != 2 and self.aov.currentData() != "color"
            enabled = not raw and not self.buffer_error
            self.exposure.setEnabled(enabled)
            self.display.setEnabled(enabled and self.display.count() > 1)
            self.ocio_view.setEnabled(enabled and bool(self.display.currentData()))
            if self.buffer_error:
                note = "8-bit fallback · OCIO and linear exposure unavailable"
            elif raw:
                note = "Data pass · Exposure and color transforms bypassed"
            elif self.cpu is None:
                note = "Gamma 2.2 fallback"
            else:
                note = "Scene linear · OCIO"
            self.color_note.setText(note)
            self.color_note.setToolTip(self.buffer_error or self.config_error)

        def regrade(self, *_):
            if self.linear_frame is None:
                if self.source.currentIndex() == 2:
                    self.view.expose(self.exposure.value())
                return
            from .ipr_color import display_pixels
            raw = self.aov.currentData() != "color"
            try:
                pixels = display_pixels(self.linear_frame, self.exposure.value(), self.cpu, raw=raw)
            except Exception as error:
                if self.cpu is None:
                    raise
                self.cpu = None
                self.config_error = str(error)
                self.color_controls()
                pixels = display_pixels(self.linear_frame, self.exposure.value(), raw=raw)
            height, width = pixels.shape[:2]
            image = QtGui.QImage(pixels.data, width, height, width * 4,
                                 QtGui.QImage.Format.Format_RGBA8888).copy()
            self.present_preview(image)

        def change_pass(self, *_):
            self.first_preview.stop()
            self.linear_frame = None
            # A saved pass may remain on screen, but it must not be offered
            # for capture as the new live pass while waiting for its first frame.
            if self.history is not None:
                self.history.live = None
                self.history.capture.setEnabled(False)
            self.color_controls()
            controller = self.controller
            if controller is None or self.source.currentIndex() == 2:
                return
            try:
                controller.set_aov(self.aov.currentData())
            except Exception as error:
                if controller is not self.controller:
                    return
                self.stop()
                self.status.setText("Cannot switch pass · " + str(error)[:300])

        def unlink_rop(self):
            self.rop = None
            self.rop_state = {}
            self.camera.setEnabled(True)
            self.world.setEnabled(True)
            self.pick_world.setEnabled(True)
            self.link_rop.setText("Use selected Classic ROP")

        def toggle_rop(self):
            if self.rop is not None:
                self.unlink_rop()
            else:
                matches = [n for n in hou.selectedNodes()
                           if n.type().category() == hou.ropNodeTypeCategory()
                           and n.type().nameComponents()[2] == "cycles_classic"]
                if len(matches) != 1:
                    self.status.setText("Select one Cycles Classic output driver first.")
                    return
                self.rop = matches[0]
                try:
                    self.sync_rop()
                except Exception as error:
                    self.unlink_rop()
                    self.status.setText("Cannot link ROP · " + str(error)[:300])
                    return
                self.camera.setEnabled(False)
                self.world.setEnabled(False)
                self.pick_world.setEnabled(False)
            # Recreate the session once to change the watched network roots.
            self.restart()

        def sync_rop(self):
            """Read on the UI thread. Never restart for an unchanged ROP."""
            frame = hou.frame()
            node = self.rop

            def value(name):
                return node.parm(name).evalAtFrame(frame)

            def resolve(name):
                path = value(name)
                target = node.node(path) if path else None
                if target is None:
                    raise ValueError(f"Invalid {name} on {node.path()}")
                return target.path()

            state = dict(camera=resolve("camera"), root=resolve("root"),
                         width=value("width"), height=value("height"),
                         device=value("device").upper(),
                         samples=min(self.samples.maximum(), value("samples")))
            state["world"] = resolve("world") if node.parm("world") is not None and value("world") else ""
            if not is_camera(hou.node(state["camera"])):
                raise ValueError("Select an OBJ camera on the Classic ROP.")
            if self.device.findText(state["device"]) < 0:
                raise ValueError(f"IPR does not support the ROP device {state['device']}.")
            if node.parm("backend") is not None and value("backend") == "hydra":
                state.update(denoise=bool(value("denoise")), adaptive=bool(value("adaptive")))
            self.link_rop.setText("Unlink " + node.name())
            old = self.rop_state
            if old == state:
                return False, False
            self.rop_state = state
            self.world.setText(state["world"])
            if self.camera.currentText() != state["camera"]:
                self.camera.setEditText(state["camera"])
            restart = False
            denoise = self.settings["cycles:integrator:use_denoise"]
            adaptive = self.settings["cycles:use_preview_adaptive_sampling"]
            for key, field, current, setter in (
                    ("device", self.device, self.device.currentText(), self.device.setCurrentText),
                    ("samples", self.samples, self.samples.value(), self.samples.setValue),
                    ("denoise", denoise, denoise.isChecked(), denoise.setChecked),
                    ("adaptive", adaptive, adaptive.isChecked(), adaptive.setChecked)):
                # A difference from the previous ROP value is a local preview override.
                if key not in state or current == state[key] or current != old.get(key, current):
                    continue
                with QtCore.QSignalBlocker(field):
                    setter(state[key])
                restart = True
            return True, restart

        def pick_lop(self):
            for node in reversed(hou.selectedNodes()):
                if node.type().category() == hou.lopNodeTypeCategory():
                    self.lop.setText(node.path())
                    self.refresh()
                    return
            self.status.setText("Select a LOP in the network editor.")

        def stage_snapshot(self):
            self.frame = hou.frame()
            warnings = []
            if self.source.currentIndex() == 1:
                from .hydra_ipr import solaris_stage
                data = solaris_stage(hou.node(self.lop.text().strip()), self.usd_camera.text().strip())
            else:
                from .usd_scene import classic_stage
                camera = hou.node(self.camera.currentText().strip())
                if not is_camera(camera):
                    raise ValueError("Choose an OBJ camera.")
                scene_options = {key: self.rop_state[key] for key in ("root", "width", "height")
                                 if key in self.rop_state}
                world = self.world.text().strip()
                if world:
                    scene_options["world"] = world
                data = classic_stage(hou, camera, self.frame, warnings, **scene_options)
            self.show_warnings(warnings)
            stage, camera, width, height = data
            divisor = self.scale.currentData()
            return stage, camera, max(1, width // divisor), max(1, height // divisor)

        def restart(self, *_):
            if self.controller is not None:
                self.stop()
                self.start()

        def set_live(self, enabled):
            if enabled and self.controller is not None:
                self.live.start(750 if self.source.currentIndex() == 2 else 180)
            else:
                self.live.stop()

        def snapshot(self):
            path = self.camera.currentText().strip()
            camera = hou.node(path) if path else None
            if not is_camera(camera):
                raise ValueError(f"Select an OBJ camera. Invalid path {path!r}")
            self.frame = hou.frame()
            warnings = []
            xml = export(hou.node("/obj"), camera, self.frame, warnings=warnings,
                         preview_divisor=self.scale.currentData())
            self.show_warnings(warnings)
            return xml

        def show_warnings(self, warnings):
            messages = list(dict.fromkeys(warnings))
            summary = messages[0][:300] if messages else ""
            if len(messages) > 1:
                summary += f" (+{len(messages) - 1} more)"
            self.warning.setText(summary)
            self.warning.setToolTip("\n".join(messages))
            self.warning.setVisible(bool(messages))

        def display_image(self, image):
            self.view.source = image
            # History stores display-referred frames. Linear exposure is already baked in.
            self.view.expose(self.exposure.value() if self.source.currentIndex() == 2 else 0.)

        def publish(self, path):
            image = QtGui.QImage(os.fspath(path))
            if image.isNull():
                raise RuntimeError("Could not read the Cycles preview PNG")
            image = image.convertToFormat(QtGui.QImage.Format.Format_RGBA8888)
            self.publish_image(image, True)

        def publish_image(self, image, done):
            if isinstance(image, QtGui.QImage):
                self.linear_frame = None
                width, height = image.width(), image.height()
                if self.source.currentIndex() != 2:
                    self.buffer_error = self.controller.readback_warning or "No float framebuffer"
                    self.color_controls()
                self.present_preview(image)
            else:
                if self.buffer_error:
                    self.buffer_error = ""
                    self.color_controls()
                self.linear_frame = image
                height, width = image.shape[:2]
                self.regrade()
            self.status.setText(f"{'Complete' if done else 'Rendering'} · Frame {self.frame:g} · {width} × {height}")

        def present_preview(self, image):
            if self.history is None:
                self.display_image(image)
            else:
                self.history.publish(image)

        def start(self):
            if self.controller is not None:
                return
            # Resolve late-created cameras before allocating the renderer. Never
            # replace an explicit path or a linked ROP's camera on the artist.
            if self.source.currentIndex() == 1:
                if not self.lop.text().strip():
                    self.pick_lop()
                    if not self.lop.text().strip():
                        return
            elif self.rop is None:
                if not self.camera.currentText().strip():
                    self.camera.refresh()
                path = self.camera.currentText().strip()
                if not path or not is_camera(hou.node(path)):
                    self.status.setText(f"Choose an OBJ camera. {path} is not a camera." if path else
                                        "Create a Camera in /obj, then press Start.")
                    self.camera.setFocus()
                    self.camera.lineEdit().selectAll()
                    return
            # A background worker holding the Controller must not own a QWidget.
            panel = weakref.proxy(self)
            try:
                if self.source.currentIndex() == 2:
                    render = _renderer(self.device.currentText(), self.samples.value())
                    self.controller = Controller(lambda: panel.snapshot(), render,
                                                 lambda path: panel.publish(path))
                else:
                    from .hydra_ipr import Session
                    if self.rop is not None:
                        self.sync_rop()
                    options = {key: field.isChecked() for key, field in self.settings.items()}
                    options["cycles:device"] = self.device.currentText()
                    options["cycles:samples"] = self.samples.value()
                    roots = [node for name in ("/obj", "/mat", "/shop", "/stage", "/img")
                             if (node := hou.node(name)) is not None]
                    if self.rop is not None and hou.node("/out") is not None:
                        roots.append(hou.node("/out"))
                    self.controller = Session(hou, roots, lambda: panel.stage_snapshot(),
                                              lambda image, done: panel.publish_image(image, done),
                                              options, self.aov.currentData())
            except Exception as error:
                self.status.setText(str(error))
                return
            self.start_button.setEnabled(False)
            self.stop_button.setEnabled(True)
            self.poll.start(50)
            self.reload.setEnabled(True)
            self.set_live(self.auto.isChecked())
            self.refresh()

        def check_scene(self):
            editor = self.camera.lineEdit()
            if not self.isVisible() or any(field.hasFocus() and field.isModified() for field in (
                    self.lop, self.usd_camera, self.world)):
                return
            if not (editor.hasFocus() and editor.isModified()):
                self.refresh(force=False)

        def refresh(self, *_, force=True):
            sender = self.sender()
            if isinstance(sender, QtWidgets.QLineEdit):
                sender.setModified(False)
            controller = self.controller
            if controller is not None:
                # A scene export can exceed the timer interval and service Qt
                # events. Give the UI a full interval after the cook returns.
                # A nested Stop or Restart owns the new status and timers.
                self.live.stop()
                started = monotonic()
                try:
                    if self.rop is not None:
                        changed, restart = self.sync_rop()
                        if controller is not self.controller:
                            return
                        if restart:
                            self.restart()
                            return
                        force = force or changed
                    if controller.update(force=force) and controller is self.controller:
                        self.first_preview.stop()
                        # Keep expensive exports on the slower live timer.
                        self.fast_scan = monotonic() - started < .05
                        if getattr(controller, "last", True) is None:
                            self.warning.setText("Scene callbacks unavailable. Use Refresh after edits.")
                            self.warning.show()
                        self.status.setText(f"Rendering frame {self.frame:g}…")
                except Exception as error:
                    if controller is not self.controller:
                        return
                    self.stop()
                    self.status.setText("Stopped · " + str(error)[:300])
                finally:
                    if controller is self.controller:
                        self.set_live(self.auto.isChecked())

        def pump(self, *, early=False):
            controller = self.controller
            if controller is not None and self.isVisible():
                try:
                    if self.source.currentIndex() == 2:
                        controller.pump()
                    else:
                        # Coalesce edits on the existing 50 ms tick. Avoid calling
                        # HOM from callbacks or rescanning unchanged networks.
                        if (not early and self.fast_scan and self.live.isActive()
                                and controller.events.changed_since(controller.last)):
                            self.check_scene()
                        if controller is self.controller:
                            submitted = controller.submitting
                            controller.pump(live=self.auto.isChecked(), converged_only=early)
                            # A warm render can finish well before the next display
                            # tick. Try once without accelerating scene scans or
                            # sustained refinement. Keep the normal startup cadence.
                            if (not early and submitted and not controller.submitting
                                    and controller.active and controller is self.controller
                                    and self.fast_scan and self.live.isActive()
                                    and controller.has_preview and self.device.currentText() == "OPTIX"
                                    and self.poll.remainingTime() > 28):
                                self.first_preview.start(28)
                except Exception as error:
                    if controller is not self.controller:
                        return
                    self.stop()
                    self.status.setToolTip(str(error))
                    self.status.setText("Stopped · " + str(error)[:300])

        def stop(self):
            self.first_preview.stop()
            self.poll.stop()
            self.live.stop()
            self.warning.hide()
            if self.controller is not None:
                controller, self.controller = self.controller, None
                try:
                    controller.close()
                except RuntimeError as error:
                    self.warning.setText(str(error))
                    self.warning.show()
            self.reload.setEnabled(False)
            self.start_button.setEnabled(True)
            self.stop_button.setEnabled(False)
            self.status.setToolTip("")
            self.status.setText("Stopped")

        def closeEvent(self, event):
            self.stop()
            super().closeEvent(event)

    return Viewer()
