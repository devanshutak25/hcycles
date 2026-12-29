# SPDX-License-Identifier: Apache-2.0
"""Run under private hython on one NVIDIA GPU with CUDA and OptiX installed."""
import gc
import subprocess

from response import QtWidgets, measure


def memory(label):
    # Device-wide reading, including the desktop and other applications.
    result = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        text=True, timeout=10)
    print(label, "GPU MiB", result.strip(), flush=True)


if __name__ == "__main__":
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    memory("before")
    for index, device in enumerate(["OPTIX"] * 5 + ["CUDA"] * 3 + ["OPTIX"]):
        # Each call creates and closes a new engine, validates the selected
        # backend and checks the final pixel after four camera/light edits.
        measure(device)
        app.processEvents()
        gc.collect()
        memory(f"after {index + 1} {device}")
