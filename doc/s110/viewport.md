# Cycles Viewport IPR for OBJ and SOP

**Experimental working-tree feature.** The installed S108 package does not include this command. No viewport, projection, device or speed checks have run in Houdini.

In a docked OBJ or SOP Scene Viewer, choose **Tab → Cycles → Inspect → Cycles Viewport IPR (Toggle)**. The command starts a CPU beauty preview at eight samples. Shift-clicking a shelf shortcut requests OptiX when available. Repeat the command to stop. Switching away from the tab stops the overlay. For an explicit device and sample count, the same UI-thread entry point is available in Python.

```python
from cycles_classic import viewport
viewport.toggle(device="CUDA", samples=16)
```

The preview is a click-through Qt image over the active 3D viewport. Houdini retains navigation, selection and its original draw mode. The overlay hides while the mouse is down and waits about 150 ms after the view settles before rendering. It uses half the viewport dimensions with a 960-pixel long-edge cap. The [shared Hydra session](../../houdini/python3.13libs/cycles_classic/hydra_ipr.py) runs progressively. Each overlay owns a separate session. Close a simultaneous panel render if resource usage matters.

The active view supplies the projection and transform directly. The [adapter](../../houdini/python3.13libs/cycles_classic/viewport.py) authors its own camera on a private stage, without creating a camera object or LOP network. Free camera motion updates the stage camera in place. Scene edits, frame changes and resizing can trigger full scene capture. Geometry follows the Classic render SOP and object visibility rules for `/obj`. A displayed intermediate SOP, guide, isolate selection or viewport override can differ from the render. Switch the overlay off and on to refresh external edits outside the observed networks.

Floating viewports, UV views and Solaris use other workflows. Use the shared Cycles panel for AOVs, ROP settings and Solaris. The overlay can obscure handles and HUD elements. There is no shared depth buffer. Actual GL stacking, HiDPI placement, quad layouts, transformed SOP networks, orthographic framing, mouse pass-through and shutdown need live verification.

HOM references include [viewport geometry and projection](https://www.sidefx.com/docs/houdini/hom/hou/GeometryViewport.html), [camera clipping](https://www.sidefx.com/docs/houdini/hom/hou/GeometryViewportCamera.html) and [pane screen geometry](https://www.sidefx.com/docs/houdini/hom/hou/PaneTab.html).
