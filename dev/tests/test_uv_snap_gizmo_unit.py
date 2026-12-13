"""Tool binding lifecycle without a window or graphics context; not a UI test."""
import ast
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

PATH = Path(__file__).resolve().parents[2] / 'INU_tools/tools/uv_snap_gizmo.py'


class Tool:
    idname = 'builtin.move'
    widget = 'IMAGE_GGT_gizmo2d_translate'
    index = 0
    idname_fallback = ''

    def as_pointer(self): return 1
    def setup(self, **args):
        self.widget = args['gizmo_group']
        self.last_setup = args


class GizmoBindingTests(unittest.TestCase):
    def setUp(self):
        self.tool = Tool()
        self.tools = NS(snap_uv_element={'VERTEX'}, use_snap_uv=True)
        self.area = NS(type='IMAGE_EDITOR', spaces=NS(active=NS(mode='UV')),
                       tag_redraw=lambda: None)
        window = NS(screen=NS(areas=[self.area]), scene=NS(tool_settings=self.tools),
                    workspace=NS(tools=NS(from_space_image_mode=lambda *a, **k: self.tool)))
        self.registered = set()
        timers = NS(is_registered=lambda fn: fn in self.registered,
                    register=lambda fn, **kw: self.registered.add(fn),
                    unregister=lambda fn: self.registered.remove(fn))
        self.bpy = NS(context=NS(window_manager=NS(windows=[window]),
                                temp_override=lambda **kw: nullcontext()),
                      app=NS(background=False, timers=timers))
        self.uv = NS(_uv_grid_visible=True)
        tree = ast.parse(PATH.read_text(encoding='utf-8'))
        nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.Assign))]
        self.ns = dict(bpy=self.bpy, uv=self.uv, snaplog=NS(
            trace_errors=lambda f: f, log=lambda *a, **k: None))
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(PATH), 'exec'), self.ns)
        self.ns['_setup_arguments'] = lambda tool, group: dict(idname=tool.idname, gizmo_group=group)

    def update(self): self.ns['update_bindings']()

    def test_bind_hide_restore_without_changing_snap_settings(self):
        self.update()
        self.assertEqual(self.tool.widget, self.ns['GROUP'])
        self.assertEqual(self.tool.last_setup['idname'], 'builtin.move')
        self.uv._uv_grid_visible = False
        self.update()
        self.assertEqual(self.tool.widget, self.ns['NATIVE'])
        self.assertEqual(self.tools.snap_uv_element, {'VERTEX'})
        self.assertTrue(self.tools.use_snap_uv)

    def test_vertex_mode_change_restores_native_tool(self):
        self.update()
        self.tools.snap_uv_element = {'INCREMENT'}
        self.update()
        self.assertEqual(self.tool.widget, self.ns['NATIVE'])

    def test_switching_tool_is_not_overwritten(self):
        self.update()
        self.tool.idname, self.tool.widget = 'builtin.rotate', 'native_rotate'
        self.update()
        self.assertEqual(self.tool.widget, 'native_rotate')
        self.assertFalse(self.ns['_bindings'])

    def test_saved_runtime_binding_is_recovered_when_grid_hidden(self):
        self.tool.widget = self.ns['GROUP']
        self.uv._uv_grid_visible = False
        self.update()
        self.assertEqual(self.tool.widget, self.ns['NATIVE'])

    def test_unregister_stops_timer_and_restores_tool(self):
        self.ns['start']()
        self.assertEqual(len(self.registered), 1)
        self.ns['stop']()
        self.assertFalse(self.registered)
        self.assertEqual(self.tool.widget, self.ns['NATIVE'])
        self.assertTrue(self.uv._uv_grid_visible)

    def test_background_never_calls_native_tool_setup(self):
        self.bpy.app.background = True
        self.tool.setup = lambda **kw: self.fail('setup requires a graphics context')
        self.ns['start']()
        self.assertFalse(self.registered)


if __name__ == '__main__':
    unittest.main()
