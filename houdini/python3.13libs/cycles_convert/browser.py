# SPDX-License-Identifier: Apache-2.0
"""Material library indexing and Houdini Python Panel. Host imports stay local."""
from dataclasses import dataclass
import os
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event

from .readers import painter

_MATERIALS = {".json", ".mtlx", ".gltf", ".glb", ".scn", ".mtl", ".obj", ".fbx",
              ".usd", ".usda", ".usdc"}
_PREVIEWS = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}


@dataclass(frozen=True)
class Asset:
    name: str
    path: Path
    kind: str
    thumbnail: Path | None

    def matches(self, query):
        words = f"{self.name} {self.kind} {self.path}".casefold()
        return all(token in words for token in query.casefold().split())


def _assets(folder, files):
    previews = {}
    sets = {}
    materials = []
    for filename in sorted(files, key=str.casefold):
        path = folder / filename
        if path.suffix.lower() in _MATERIALS:
            materials.append(path)
            continue
        if path.suffix.lower() in _PREVIEWS:
            previews.setdefault(path.stem.casefold(), path)
        parsed = painter._parse(path)
        if parsed:
            group, role, _ = parsed
            # Keep a real member filename, even for a tiled texture.
            sets.setdefault(group, []).append((role != "base", path))

    def preview(name):
        stem = name.casefold()
        return next((previews[key] for key in
                     (stem + "_preview", stem + ".preview", stem + "_thumb", stem,
                      "preview", "thumbnail", "thumb") if key in previews), None)

    for path in materials:
        yield Asset(path.name, path, "Material", previews.get(path.name.casefold()) or preview(path.stem))
    for (name, size), members in sorted(sets.items()):
        label = name or folder.name
        member = min(members)[1]
        # A folder containing several sets requires a member to disambiguate.
        source = folder if len(sets) == 1 else member
        yield Asset(f"{label} {size}".strip(), source, "Maps", preview(label) or member)


def scan(root, cancel=None):
    """Yield library entries without loading graphs or traversing directory links."""
    root = Path(root).expanduser().absolute()
    if not root.is_dir():
        raise NotADirectoryError(str(root))

    def fail(error):
        raise error

    for folder, dirs, files in os.walk(root, onerror=fail):
        if cancel and cancel.is_set():
            return
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and not (
            hasattr(os.path, "isjunction") and os.path.isjunction(os.path.join(folder, d))))
        yield from _assets(Path(folder), files)


def _load_asset(asset, engine, extract_dir=None):
    from . import api
    if asset.kind == "Maps":
        if engine == "auto":
            engine = "painter"
        if engine != "painter" and asset.path.is_file():
            raise ValueError("For multiple texture sets in one folder, choose auto or painter.")
        return api.load_material(str(asset.path), engine=engine)
    return api.load_material(str(asset.path), engine=engine,
                             extract_dir=extract_dir or asset.path.parent)


def convert(asset, parent, target="both", engine="auto", *, extract_dir=None):
    """Create new builders only. Roll back returned builders on a partial failure."""
    import hou
    from . import cycles, diagnostics, mtlx

    writers = {"mtlx": mtlx, "cycles": cycles}
    targets = tuple(writers) if target == "both" else (target,)
    if target != "both" and target not in writers:
        raise ValueError(f"Unknown target {target}")
    if parent is None or parent.childTypeCategory() != hou.vopNodeTypeCategory():
        raise ValueError("Choose a VOP network such as /mat or a Material Library.")
    graph = _load_asset(asset, engine, extract_dir).validate()
    created = []
    with hou.undos.group("Import material"):
        try:
            for key in targets:
                node = writers[key].build(graph, parent)
                created.append(node)
                node.moveToGoodPosition(move_inputs=False, move_outputs=False)
            summary = diagnostics.summary(graph)
            for node in created:
                node.setComment(summary)
        except Exception:
            for node in reversed(created):
                node.destroy()
            raise
    return created, summary


def createInterface():
    import hou
    from PySide6 import QtCore, QtGui, QtWidgets as W
    from . import api

    size = QtCore.QSize(96, 96)

    class IndexJob(QtCore.QRunnable):
        def __init__(self, root):
            super().__init__()
            self.root = root
            self.cancel = Event()
            self.results = Queue(maxsize=64)

        def publish(self, asset, image):
            while not self.cancel.is_set():
                try:
                    self.results.put((asset, image), timeout=0.1)
                    return
                except Full:
                    continue

        def run(self):
            try:
                for asset in scan(self.root, self.cancel):
                    if self.cancel.is_set():
                        return
                    image = None
                    if asset.thumbnail:
                        reader = QtGui.QImageReader(str(asset.thumbnail))
                        dims = reader.size()
                        if dims.isValid():
                            reader.setScaledSize(dims.scaled(size, QtCore.Qt.KeepAspectRatio))
                            image = reader.read()
                    self.publish(asset, image)
            except Exception as exc:
                self.publish(None, str(exc))
            else:
                self.publish(None, "")

    class Browser(W.QWidget):
        job = None

        def __init__(self):
            super().__init__()
            layout = W.QVBoxLayout(self)
            row = W.QHBoxLayout()
            layout.addLayout(row)
            self.root = W.QLineEdit()
            self.root.setPlaceholderText("Material library folder")
            row.addWidget(self.root)
            self.root.returnPressed.connect(self.refresh)
            for label, slot in (("Browse…", self.browse), ("Refresh", self.refresh)):
                button = W.QPushButton(label)
                button.clicked.connect(slot)
                row.addWidget(button)
            self.search = W.QLineEdit()
            self.search.setPlaceholderText("Search names, paths, Maps or Material")
            self.search.setClearButtonEnabled(True)
            self.search.textChanged.connect(self.filter_items)
            layout.addWidget(self.search)
            self.grid = W.QListWidget()
            self.grid.setViewMode(W.QListView.IconMode)
            self.grid.setMovement(W.QListView.Static)
            self.grid.setResizeMode(W.QListView.Adjust)
            self.grid.setIconSize(size)
            self.grid.setGridSize(QtCore.QSize(148, 148))
            self.grid.setWordWrap(True)
            layout.addWidget(self.grid)
            self.status = W.QLabel("Choose a library folder to begin.")
            self.status.setTextFormat(QtCore.Qt.PlainText)
            self.status.setWordWrap(True)
            layout.addWidget(self.status)
            form = W.QFormLayout()
            layout.addLayout(form)
            self.parent_path = W.QLineEdit("/mat")
            form.addRow("Network", self.parent_path)
            self.extract_dir = W.QLineEdit()
            self.extract_dir.setPlaceholderText("Beside the source file")
            form.addRow("Embedded glTF images", self.extract_dir)
            self.engine = W.QComboBox()
            self.engine.addItems(["auto", *api.READERS])
            form.addRow("Reader", self.engine)
            self.target = W.QComboBox()
            for label, key in (("Cycles and MaterialX", "both"), ("Cycles", "cycles"),
                               ("MaterialX", "mtlx")):
                self.target.addItem(label, key)
            form.addRow("Create", self.target)
            self.create = W.QPushButton("Create material")
            self.create.setEnabled(False)
            self.create.clicked.connect(self.build)
            layout.addWidget(self.create)
            self.grid.itemSelectionChanged.connect(
                lambda: self.create.setEnabled(bool(self.grid.selectedItems())))
            self.timer = QtCore.QTimer(self)
            self.timer.timeout.connect(self.drain)

        def browse(self):
            folder = W.QFileDialog.getExistingDirectory(self, "Material library",
                                                        hou.expandString(self.root.text()))
            if folder:
                self.root.setText(folder)
                self.refresh()

        def stop(self):
            self.timer.stop()
            if self.job:
                self.job.cancel.set()
                self.job = None

        def refresh(self):
            self.stop()
            self.grid.clear()
            path = hou.expandString(self.root.text().strip())
            if not path:
                self.status.setText("Choose a library folder.")
                return
            self.status.setText("Scanning…")
            self.job = IndexJob(path)
            QtCore.QThreadPool.globalInstance().start(self.job)
            self.timer.start(40)

        def drain(self):
            for _ in range(32):
                try:
                    asset, image = self.job.results.get_nowait()
                except Empty:
                    return
                if asset is None:
                    self.stop()
                    self.status.setText(image or f"{self.grid.count()} entries found")
                    return
                if image is not None and not image.isNull():
                    icon = QtGui.QIcon(QtGui.QPixmap.fromImage(image))
                else:
                    icon = self.style().standardIcon(W.QStyle.SP_DirIcon if asset.kind == "Maps"
                                                     else W.QStyle.SP_FileIcon)
                item = W.QListWidgetItem(icon, asset.name, self.grid)
                item.setData(QtCore.Qt.UserRole, asset)
                item.setToolTip(f"{asset.kind} — {asset.path}")
                item.setHidden(not asset.matches(self.search.text()))

        def filter_items(self, query):
            for i in range(self.grid.count()):
                item = self.grid.item(i)
                hidden = not item.data(QtCore.Qt.UserRole).matches(query)
                if hidden:
                    item.setSelected(False)
                item.setHidden(hidden)

        def build(self):
            selected = self.grid.selectedItems()
            if not selected:
                return
            asset = selected[0].data(QtCore.Qt.UserRole)
            try:
                nodes, details = convert(asset, hou.node(self.parent_path.text().strip()),
                                         self.target.currentData(), self.engine.currentText(),
                                         extract_dir=hou.expandString(self.extract_dir.text().strip()))
            except Exception as exc:
                hou.ui.displayMessage(str(exc), severity=hou.severityType.Error)
                return
            hou.ui.displayMessage("Created " + ", ".join(n.path() for n in nodes),
                                  details=details, title="Cycles Material Browser")

    return Browser()
