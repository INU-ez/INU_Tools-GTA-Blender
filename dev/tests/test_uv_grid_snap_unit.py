"""The overlay must not silently change Blender vertex snapping settings."""
import ast
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

ROOT = Path(__file__).resolve().parents[2]


class Operator:
    def report(self, *args):
        pass


class UVGridSnapTests(unittest.TestCase):
    def test_show_and_hide_preserve_vertex_snap_and_grid_settings(self):
        source = ROOT / 'INU_tools/tools/uv_tools.py'
        tree = ast.parse(source.read_text(encoding='utf-8-sig'))
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                   and node.name == 'GTATOOLS_OT_toggle_uv_grid')
        for mode in ({'VERTEX'}, {'INCREMENT'}, {'GRID'}, {'VERTEX', 'GRID'}):
            for magnet in (False, True):
                with self.subTest(mode=mode, magnet=magnet):
                    tools = NS(snap_uv_element=set(mode), use_snap_uv=magnet)
                    uv = NS(grid_shape_source='PIXEL', custom_grid_subdivisions=(17, 9))
                    redraws = []
                    area = NS(type='IMAGE_EDITOR', tag_redraw=lambda: redraws.append(1),
                              spaces=NS(active=NS(uv_editor=uv)))
                    context = NS(scene=NS(tool_settings=tools), screen=NS(areas=[area]))
                    draw_calls = []
                    api = NS(app=NS(version_string='test'), types=NS(Operator=Operator, SpaceImageEditor=NS(
                        draw_handler_add=lambda *a: draw_calls.append(a) or 'handler')))
                    ns = {'bpy': api, '__file__': str(source), 'T': lambda s: s, '_uv_grid_visible': False,
                          '_uv_grid_draw_handler': None, 'draw_uv_grid_callback': object(),
                          'snaplog': NS(log=lambda *a, **k: None, PATH='test'),
                          '_sync_uv_snap_gizmo': lambda: None}
                    exec(compile(ast.Module(body=[cls], type_ignores=[]), str(source), 'exec'), ns)
                    op = ns['GTATOOLS_OT_toggle_uv_grid']()
                    for visible in (True, False, True, False):
                        self.assertEqual(op.execute(context), {'FINISHED'})
                        self.assertEqual(ns['_uv_grid_visible'], visible)
                        self.assertEqual(tools.snap_uv_element, mode)
                        self.assertEqual(tools.use_snap_uv, magnet)
                        self.assertEqual(uv.grid_shape_source, 'PIXEL')
                        self.assertEqual(uv.custom_grid_subdivisions, (17, 9))
                    self.assertEqual(len(draw_calls), 1)
                    self.assertEqual(len(redraws), 4)


if __name__ == '__main__':
    unittest.main()
