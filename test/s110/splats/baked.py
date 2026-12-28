# SPDX-License-Identifier: Apache-2.0
"""Python SOP fixture. Change CASE and recook for each variant."""
import hou

CASE = "sh"
geo = hou.pwd().geometry()
geo.clear()
geo.createPoints(((-0.4, 0, 0), (0.4, 0, 0)))


def attribute(name, a, b):
    geo.addAttrib(hou.attribType.Point, name, (0.0,) * len(a))
    geo.setPointFloatAttribValues(name, a + b)


attribute("Cd", (1., 0., 0.), (0., 1., 0.))
attribute("scale", (.2, .04, .03), (.2, .04, .03))
if CASE != "missing_orient":
    attribute("orient", (0., 0., 0., 1.), (0., 0., 2**-.5, 2**-.5))
if CASE != "points":
    attribute("GS_Alpha", (.25,), (.8,))
if CASE in ("sh", "partial"):
    attribute("restorient", (0., 0., 0., 1.), (0., 0., 0., 1.))
    attribute("GS_SPH_R", (.1, .2, .3, .4), (.5, .6, .7, .8))
    attribute("GS_SPH_G", (.2, .3, .4, .5), (.6, .7, .8, .9))
    if CASE == "sh":
        attribute("GS_SPH_B", (.3, .4, .5, .6), (.7, .8, .9, 1.))
