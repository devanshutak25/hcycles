# SPDX-License-Identifier: Apache-2.0
"""Offline checks: python -B test/s113/test_artist_tools.py"""
import re
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from textwrap import dedent
from unittest.mock import MagicMock, Mock, patch


HOUDINI = Path(__file__).resolve().parents[2] / "houdini"
SHELF = HOUDINI / "toolbar/cycles.shelf"
ACTIONS = ("classic", "solaris", "ipr", "materials", "convert", "light_mixer",
           "render_presets", "scene_presets")


class ArtistTools(unittest.TestCase):
    def script_action(self, label, script):
        # Exercise the embedded Python, including the import and call signature.
        tools = Mock(spec=["run"])
        with patch.dict(sys.modules, cycles_tools=tools):
            exec(dedent(script).strip(), {"kwargs": {}})
        tools.run.assert_called_once()
        action, = tools.run.call_args.args
        # Check for swapped buttons even when all action keys are present.
        keyword = {"materials": "material", "show_shelf": "shelf"}.get(action, action.split("_")[0])
        self.assertIn(keyword, label.lower(), action)
        return action

    def test_top_bar(self):
        root = ET.parse(HOUDINI / "MainMenuCommon.xml").getroot()
        self.assertEqual(root.tag, "mainMenu")
        ids = [node.attrib["id"] for node in root.iter() if "id" in node.attrib]
        self.assertCountEqual(ids, set(ids))
        menus = [m for m in root.findall("menuBar/subMenu")
                 if "cycles" in m.findtext("label", "").lower()]
        self.assertEqual(len(menus), 1)
        self.assertTrue(menus[0].get("id"))
        actions = []
        for item in menus[0].iter("scriptItem"):
            self.assertTrue(item.get("id"))
            actions.append(self.script_action(item.findtext("label", ""), item.findtext("scriptCode", "")))
        self.assertCountEqual(actions, (*ACTIONS, "show_shelf"))

    def test_shelf_buttons(self):
        root = ET.parse(SHELF).getroot()
        self.assertEqual(root.tag, "shelfDocument")
        tools = {tool.attrib["name"]: tool for tool in root.findall("tool")}
        self.assertEqual(len(tools), len(root.findall("tool")), "Duplicate tool name")
        shelves = root.findall("toolshelf[@name='hcycles']")
        self.assertEqual(len(shelves), 1)
        actions = []
        for member in shelves[0].findall("memberTool"):
            name = member.attrib["name"]
            self.assertIn(name, tools)
            tool = tools[name]
            script = tool.find("script")
            self.assertIsNotNone(script, name)
            self.assertEqual(script.get("scriptType"), "python", name)
            actions.append(self.script_action(tool.get("label", ""), script.text))
        self.assertCountEqual(actions, ACTIONS)

    def test_original_context_tools(self):
        root = ET.parse(SHELF).getroot()
        both = ("network:LOP", "viewer:LOP")
        contexts = {
            "vop_cyclesmtlxsubnet": ("network:Vop/materialbuilder",),
            "lop_cycles_setup": both,
            "lop_cycles_import_blend": both,
            "lop_cycles_light_material": both,
            "lop_cycles_bake_setup": both,
            "lop_cycles_bake_lightmix": both,
            "lop_cycles_wire_overlay": ("viewer:LOP",),
            "cycles_viewport_ipr": ("viewer:OBJ", "viewer:SOP"),
            "obj_cycles_substance": ("network:OBJ",),
            "cycles_raster": ("network:SOP", "network:LOP"),
            "cycles_levelset": ("network:SOP",),
            "cycles_water": ("network:SOP", "network:LOP", "network:OBJ"),
            "lop_cycles_scene_presets": ("network:LOP",),
            "cycles_render_presets": ("network:LOP",),
            "cycles_spectral": ("network:LOP", "network:VOP", "network:OBJ"),
        }
        for name, expected in contexts.items():
            with self.subTest(tool=name):
                tool = root.find(f"tool[@name='{name}']")
                self.assertIsNotNone(tool)
                actual = {f"{context.get('name')}:{child.text}"
                          for context in tool.findall("toolMenuContext") for child in context}
                self.assertFalse(set(expected) - actual)
                self.assertTrue(tool.findtext("script", "").strip())

    def test_install_rules(self):
        cmake = (HOUDINI / "CMakeLists.txt").read_text(encoding="utf8")
        cmake = re.sub(r"#.*", "", cmake).replace('"', "").replace("${CMAKE_CURRENT_SOURCE_DIR}/", "")
        rules = re.findall(r"\binstall\(([^)]*)\)", " ".join(cmake.split()))
        self.assertTrue(any(rule.startswith("FILES ") and "MainMenuCommon.xml" in rule.split()
                            and rule.endswith("DESTINATION houdini") for rule in rules),
                        "Install MainMenuCommon.xml at the root of the Houdini package")
        for folder in ("toolbar", "python3.13libs"):
            self.assertTrue(any(rule.split()[:4] == ["DIRECTORY", folder + "/", "DESTINATION",
                                                     "houdini/" + folder] for rule in rules), folder)


class ArtistDispatch(unittest.TestCase):
    def setUp(self):
        self.hou = MagicMock()
        self.hou.Error = type("Error", (Exception,), {})
        self.hou.OperationInterrupted = type("OperationInterrupted", (Exception,), {})
        libs = str(HOUDINI / "python3.13libs")
        self.enterContext(patch.object(sys, "path", [libs, *sys.path]))
        self.enterContext(patch.dict(sys.modules, hou=self.hou))
        sys.modules.pop("cycles_tools", None)
        import cycles_tools
        self.tools = cycles_tools

    def test_panel_dispatch(self):
        self.hou.ui.paneTabs.return_value = ()
        create = self.hou.ui.curDesktop().createFloatingPaneTab
        for action, interface in (("ipr", "cycles_classic"), ("materials", "cycles_browser"),
                                  ("light_mixer", "cycles_light_mixer")):
            with self.subTest(action=action):
                create.reset_mock()
                self.tools.run(action)
                create.assert_called_once()
                self.assertEqual(create.call_args.kwargs["python_panel_interface"], interface)

    def test_solaris_setup_extends_selected_lop(self):
        source, settings, render = Mock(), Mock(), Mock()
        self.hou.selectedNodes.return_value = (source,)
        source.type().category.return_value = self.hou.lopNodeTypeCategory()
        create = source.parent().createNode
        create.side_effect = {"cyclesrendersettings": settings, "usdrender_rop": render}.__getitem__
        settings.name.return_value = "settings"
        settings.path.return_value = "/stage/settings"
        render.path.return_value = "/stage/render"
        renderer = Mock()
        render.parm.side_effect = lambda name: renderer if name == "renderer" else Mock()
        self.tools.run("solaris")
        settings.setInput.assert_called_with(0, source)
        render.setInput.assert_called_with(0, settings)
        renderer.set.assert_called_with("HdCyclesPlugin")
        render.render.assert_not_called()

    def test_incompatible_solaris_driver_leaves_no_partial_setup(self):
        self.hou.selectedNodes.return_value = ()
        settings, driver = Mock(), Mock()
        self.hou.node.return_value.createNode.side_effect = [settings, driver]
        driver.parm.side_effect = lambda name: None if name == "rendersettings" else Mock()
        self.assertIsNone(self.tools.run("solaris"))
        self.hou.node.assert_called_once_with("/stage")
        driver.destroy.assert_called_once_with()
        settings.destroy.assert_called_once_with()
        self.assertIn("rendersettings", self.hou.ui.displayMessage.call_args.args[0])

    def test_reopening_docked_ipr_preserves_panel(self):
        tab = Mock()
        tab.type.return_value = self.hou.paneTabType.PythonPanel
        tab.activeInterface.return_value.name.return_value = "cycles_classic"
        tab.isFloating.return_value = False
        tab.pane().isSplitMinimized.return_value = True
        tab.pane().getSplitParent.return_value = None
        self.hou.ui.paneTabs.return_value = ()
        self.hou.ui.curDesktop().paneTabs.return_value = (tab,)
        split, detached, viewer = Mock(), Mock(), Mock()
        split.isSplit.return_value = True
        detached.isSplit.return_value = viewer.isSplit.return_value = False
        viewer.floatingPanel.return_value = tab.pane().floatingPanel.return_value = None
        viewer.isMaximized.return_value = True
        self.hou.ui.curDesktop().panes.return_value = (split, detached, viewer)
        self.assertIs(self.tools.run("ipr"), tab)
        split.isMaximized.assert_not_called()
        detached.setIsMaximized.assert_not_called()
        viewer.setIsMaximized.assert_called_once_with(False)
        tab.pane().setIsSplitMaximized.assert_called_once_with(True)
        tab.setIsCurrentTab.assert_called_once_with()
        self.hou.ui.curDesktop.return_value.createFloatingPaneTab.assert_not_called()

    def test_docked_browser_hidden_by_ancestor_split(self):
        desktop = self.hou.ui.curDesktop()
        tab = Mock()
        tab.type.return_value = self.hou.paneTabType.PythonPanel
        tab.activeInterface().name.return_value = "cycles_browser"
        tab.isFloating.return_value = False
        self.hou.ui.paneTabs.return_value = desktop.paneTabs.return_value = (tab,)
        leaf, parent, root = tab.pane(), Mock(), Mock()
        leaf.getSplitParent.return_value = parent
        parent.getSplitParent.return_value = root
        root.getSplitParent.return_value = None
        leaf.isSplitMinimized.return_value = root.isSplitMinimized.return_value = False
        parent.isSplitMinimized.return_value = True

        self.assertIs(self.tools.run("materials"), tab)
        parent.setIsSplitMaximized.assert_called_once_with(True)
        leaf.setIsSplitMaximized.assert_not_called()
        root.setIsSplitMaximized.assert_not_called()
        parent.isMaximized.assert_not_called()
        root.isMaximized.assert_not_called()
        tab.setIsCurrentTab.assert_called_once_with()
        desktop.createFloatingPaneTab.assert_not_called()

    def test_conversion_opens_options_without_reassigning_materials(self):
        ui = Mock()
        material = Mock()
        self.hou.selectedNodes.return_value = (Mock(), material)
        with patch.dict(sys.modules, cycles_convert=Mock(ui=ui)):
            self.tools.run("convert")
            ui.run.assert_called_once_with(material, options=True, selection=(material,))
            self.hou.selectedNodes.return_value = ()
            self.tools.run("convert")
            self.hou.ui.displayMessage.assert_called_once()
            ui.run.assert_called_once()

    def test_scene_preset_uses_selected_network_or_prompts_on_ambiguity(self):
        self.hou.shelves.tools.return_value = {"lop_cycles_scene_presets": Mock()}
        first, second = Mock(), Mock()
        for pane, path in ((first, "/stage"), (second, "/obj/lopnet1")):
            pane.type.return_value = self.hou.paneTabType.NetworkEditor
            pane.pwd().path.return_value = path
            pane.pwd().childTypeCategory.return_value = self.hou.lopNodeTypeCategory()
        self.hou.ui.currentPaneTabs.return_value = (first, second)
        self.hou.selectedNodes.return_value = ()
        self.tools.run("scene_presets")
        self.hou.ui.displayMessage.assert_called_once()
        target = Mock()
        target.parent.return_value = second.pwd()
        target.type().category.return_value = self.hou.lopNodeTypeCategory()
        self.hou.selectedNodes.return_value = (target,)
        self.tools.run("scene_presets")
        self.hou.ui.currentPaneTabs.return_value = (first,)
        self.tools.run("scene_presets")
        self.assertIn("/obj/lopnet1", self.hou.ui.displayMessage.call_args.args[0])
        first.runShelfTool.assert_not_called()
        second.runShelfTool.assert_called_once_with("lop_cycles_scene_presets")

    def test_show_shelf_preserves_existing_tabs(self):
        shelf, existing, group = Mock(), Mock(), Mock()
        shelf.name.return_value = "hcycles"
        self.hou.shelves.shelves.return_value = {"hcycles": shelf}
        dock = self.hou.ui.curDesktop().shelfDock()
        dock.shelfSets.return_value = (group,)
        group.shelves.return_value = (existing,)
        self.tools.run("show_shelf")
        group.setShelves.assert_called_once()
        updated = tuple(group.setShelves.call_args.args[0])
        self.assertCountEqual(updated, (existing, shelf))
        group.shelves.return_value = updated
        self.tools.run("show_shelf")
        group.setShelves.assert_called_once()
        dock.show.assert_called_with(True)


if __name__ == "__main__":
    unittest.main()
