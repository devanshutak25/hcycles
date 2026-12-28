# SPDX-License-Identifier: Apache-2.0
"""Serial Classic final frames. Only detached snapshots cross the thread boundary."""

from concurrent.futures import ThreadPoolExecutor
from functools import partial
import os
from pathlib import Path
import tempfile
from threading import Event

from . import worker


def frames(start, end, step):
    if step <= 0 or end < start:
        raise ValueError("Use a positive increment and an end frame at or after the start.")
    return range(start, end + 1, step)


def _target(output, frame):
    import hou
    from .output import output_path

    path = Path(hou.text.expandStringAtFrame(output_path(output, frame), frame)).absolute()
    return path.parent.resolve() / path.name


def _capture(node, frame, allocate):
    import hou
    from . import hydra_output, rop, scene

    previous = hou.frame()
    try:
        if previous != frame:
            hou.setFrame(frame)
        root, camera, output, backend, options = rop.frame_inputs(node, frame)
        image = allocate(_target(output, frame))
        if backend == "hydra":
            return hydra_output.prepare(root, camera, image, frame, **options)
        warnings = []
        from .cop_textures import job_directory
        with job_directory(image.parent):
            xml = scene.export(root, camera, frame, warnings=warnings, **options)
        for message in dict.fromkeys(warnings):
            print("Cycles Classic:", message, flush=True)
        return partial(scene.render_snapshot, xml, image, **options)
    finally:
        if previous != frame:
            hou.setFrame(previous)


class Queue:
    """Call tick from the UI until it returns False. A failure stops the range."""

    def __init__(self, node, sequence):
        self.node = node
        self.sequence = sequence
        self.completed = 0
        self.status = "Queued"
        self.cancelled = Event()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ClassicFinal")
        self.future = self.directory = None
        self.targets = set()
        self.busy = False

    def cancel(self):
        self.cancelled.set()

    def _allocate(self, target):
        if target in self.targets:
            raise ValueError(f"Repeated output {target}. Include $F4 in the ROP output.")
        if not target.suffix or target.is_dir():
            raise ValueError(f"Expected an image filename, got {target}")
        self.targets.add(target)
        self.target = target
        target.parent.mkdir(parents=True, exist_ok=True)
        self.directory = tempfile.TemporaryDirectory(dir=target.parent, prefix=".classic-")
        self.image = Path(self.directory.name) / ("image" + target.suffix)
        return self.image

    def _cleanup(self):
        if self.directory:
            directory, self.directory = self.directory, None
            directory.cleanup()

    def tick(self):
        if self.busy:
            return True
        self.busy = True
        try:
            if self.future is not None:
                if not self.future.done():
                    if self.cancelled.is_set():
                        self.status = "Cancelling…"
                    return True
                self.future.result()
                self.future = None
                # Serialize publication with the UI cancel action, even if the
                # renderer finished before the timer noticed the cancellation.
                worker._check_cancel(self.cancelled.is_set)
                if self.image.is_symlink() or not self.image.is_file() or not self.image.stat().st_size:
                    raise RuntimeError(f"Missing or empty render for {self.target}")
                worker._check_cancel(self.cancelled.is_set)
                os.replace(self.image, self.target)
                self.completed += 1
                self.status = f"Published {self.target}"
                try:
                    self._cleanup()
                except OSError as error:
                    self.status += f" · Cleanup failed: {error}"
                else:
                    if self.completed < len(self.sequence):
                        return True
                    self.status = f"Finished · {self.target}"
            else:
                worker._check_cancel(self.cancelled.is_set)
                frame = self.sequence[self.completed]
                self.status = f"Capturing frame {frame:g}"
                run = _capture(self.node, frame, self._allocate)
                worker._check_cancel(self.cancelled.is_set)
                self.status = f"Rendering frame {frame:g} · {self.target}"
                self.future = self.pool.submit(run, cancel=self.cancelled.is_set)
                return True
        except worker.RenderCancelled:
            self.status = "Cancelled"
        except Exception as error:
            self.status = f"{self.status} failed · {error}"
        finally:
            self.busy = False
        self.pool.shutdown(wait=False)
        try:
            self._cleanup()
        except OSError as error:
            self.status += f" · Cleanup failed: {error}"
        return False


_dialog = None


def show(node):
    """Open a single nonmodal final-render queue from a Classic ROP button."""
    global _dialog
    import hou
    from PySide6 import QtCore, QtWidgets

    if _dialog is not None and _dialog.job is not None:
        _dialog.show()
        _dialog.raise_()
        _dialog.activateWindow()
        return _dialog
    if _dialog is not None:
        _dialog.close()

    class Dialog(QtWidgets.QDialog):
        def __init__(self):
            super().__init__(hou.qt.mainWindow())
            self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
            self.setWindowTitle("Cycles Classic · Background Render")
            self.job = None
            self.closing = False
            layout = QtWidgets.QVBoxLayout(self)
            layout.addWidget(QtWidgets.QLabel(node.path()))
            self.fields = []
            row = QtWidgets.QHBoxLayout()
            layout.addLayout(row)
            use_range = node.parm("trange") and node.parm("trange").eval()
            for name, label, default in (("f1", "Start", hou.frame()), ("f2", "End", hou.frame()),
                                         ("f3", "Step", 1)):
                field = QtWidgets.QSpinBox()
                field.setRange(1 if name == "f3" else -100000000, 100000000)
                parm = node.parm(name)
                field.setValue(round(parm.eval() if use_range and parm is not None else default))
                row.addWidget(QtWidgets.QLabel(label))
                row.addWidget(field)
                self.fields.append(field)
            self.progress = QtWidgets.QProgressBar()
            self.progress.setFormat("%v / %m frames")
            self.progress.setRange(0, 1)
            self.progress.setValue(0)
            self.message = QtWidgets.QLabel("Ready")
            self.message.setTextFormat(QtCore.Qt.TextFormat.PlainText)
            self.message.setWordWrap(True)
            self.start = QtWidgets.QPushButton("Render in Background")
            self.stop = QtWidgets.QPushButton("Cancel")
            self.stop.setEnabled(False)
            for widget in (self.progress, self.message, self.start, self.stop):
                layout.addWidget(widget)
            self.timer = QtCore.QTimer(self)
            self.timer.timeout.connect(self.poll)
            self.start.clicked.connect(self.begin)
            self.stop.clicked.connect(self.cancel)
            QtWidgets.QApplication.instance().aboutToQuit.connect(self.cancel)

        def begin(self):
            try:
                sequence = frames(*(field.value() for field in self.fields))
                # Catch a constant filename before even the first frame runs.
                if len(sequence) > 1:
                    output = node.parm("output")
                    if len({_target(output.evalAtFrame(f), f) for f in sequence[:2]}) < 2:
                        raise ValueError("Include $F4 in the ROP output for a frame range.")
            except Exception as error:
                self.message.setText(str(error))
                return
            self.job = Queue(node, sequence)
            self.progress.setRange(0, len(sequence))
            self.progress.setValue(0)
            self.message.setText(self.job.status)
            for widget in (*self.fields, self.start):
                widget.setEnabled(False)
            self.stop.setEnabled(True)
            self.timer.start(100)

        def cancel(self):
            if self.job:
                self.job.cancel()
                self.stop.setEnabled(False)
                self.message.setText("Cancelling…")

        def poll(self):
            active = self.job.tick()
            self.progress.setValue(self.job.completed)
            self.message.setText(self.job.status)
            if not active:
                self.timer.stop()
                self.job = None
                self.stop.setEnabled(False)
                for widget in (*self.fields, self.start):
                    widget.setEnabled(True)
                if self.closing:
                    self.close()

        def reject(self):
            self.close()

        def closeEvent(self, event):
            global _dialog
            if self.job:
                self.closing = True
                self.cancel()
                event.ignore()
                return
            _dialog = None
            event.accept()

    _dialog = Dialog()
    _dialog.show()
    return _dialog
