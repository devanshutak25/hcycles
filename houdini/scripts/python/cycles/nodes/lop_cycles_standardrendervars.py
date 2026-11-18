import os
import sys

import hou

# This file runs as a standalone script (`hython cycles/nodes/<name>.py <install_dir>`),
# so put scripts/python on the path to import the cycles package.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from cycles.nodes import build_hda, python_script_subnet, run  # noqa: E402
from cycles.nodes.parms import passes_parm_template, primpath_parm_template  # noqa: E402


def create_ptg(hda):
    ptg = hou.ParmTemplateGroup()
    ptg.append(primpath_parm_template("parentprimpath", "Parent Primitive Path", "/Render/Products/Vars"))
    ptg.append(passes_parm_template())
    return ptg


def create_hda(install):
    build_hda(
        install,
        python_script_subnet("cyclesstandardrendervars", "rendervars.rendervars_from_node"),
        file_name="lop_cycles_standardrendervars.hda",
        type_name="cycles::cyclesstandardrendervars::1.0",
        description="Cycles Standard Render Vars",
        comment="Configure Cycles render vars (AOVs) for the USD render delegate in Solaris.",
        icon="cycles_rendervars.png",
        create_ptg=create_ptg,
    )


if __name__ == "__main__":
    run(create_hda)
