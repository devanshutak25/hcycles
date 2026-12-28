# Classic and Solaris preview display

In the Cycles panel select the Classic OBJ or Solaris LOP source. Open **IPR settings**, choose **Beauty**, then choose **Display** and **View**. The panel reads the Houdini OCIO configuration when opened. Reopen it after changing the configuration. Exposure is in stops and precedes the display transform. Changing the display, view or exposure reuses the last live float frame and leaves render settings untouched.

Classic OBJ also has a **World** path with a node picker. Leave it blank for scene lighting. Linking a Classic ROP follows its world and resolves relative paths from the driver. Unlink to edit the path independently. Scene callbacks now include /img. External files and unsupported cook changes may still need **Refresh**.

## Display boundaries

- Hydra uses a half-float RGBA framebuffer, reads RGBA floats, converts the bottom-up image to top-down layout and retains one live frame. OCIO uses the scene_linear role. The panel leaves input alpha unchanged through the display transform.
- Depth, normals and ray count bypass exposure and OCIO. The display clips them to the range zero to one. Use a float output for measurement.
- An unavailable OCIO processor falls back to gamma 2.2. The status tooltip reports the reason. If float GL support or readback fails, the panel falls back to the previous eight-bit display and disables linear controls. Standalone PNG exposure keeps its previous behavior.
- Saved Hydra comparisons capture display-referred eight-bit pixels. Changing the view updates the live image only. Use identical settings for both captures.
- Readback and CPU display conversion cost time and memory proportional to the preview size. Reduce preview size before judging interaction on large frames.

## Pending validation

The offline fixtures in test/s110/ocio/test_ipr_color.py cover a simulated OCIO processor, exposure before clipping, input preservation, alpha, raw values and row order. They have not run during the testing pause. Once testing resumes, compare a bright ramp, translucent edges, an asymmetric image and data passes against Houdini's viewer under the same configuration. Verify the GL context, scene-linear input, display defaults and fallback paths on the target Houdini build. Measure playback with and without color conversion before claiming a speed improvement.
