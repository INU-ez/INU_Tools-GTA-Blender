"""Exercise the UV move implementation on real edit-mode data, without a window.

The event/view harness supplies UV-editor coordinates; it does not operate the desktop.
"""
from pathlib import Path
from types import SimpleNamespace as NS
import sys

import bpy
import bmesh
import addon_utils

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
addon_utils.enable('INU_tools', default_set=False,
    handle_error=lambda e: (_ for _ in ()).throw(e))
from INU_tools.tools import uv_tools as uv
uv.snaplog.PATH = str(ROOT / 'dev/tests/uv-diagnostics-test.log')

for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
bpy.ops.mesh.primitive_plane_add()
obj = bpy.context.active_object
bpy.ops.object.mode_set(mode='EDIT')
bm = bmesh.from_edit_mesh(obj.data)
layer = bm.loops.layers.uv.active
bm.faces.ensure_lookup_table()
face = bm.faces[0]
original = [(.1, .1), (.44, .36), (.8, .8), (.1, .8)]
bpy.context.scene.tool_settings.use_uv_select_sync = False
def selected(loop):
    return loop.uv_select_vert if hasattr(loop, 'uv_select_vert') else loop[layer].select

def set_selected(loop, value):
    if hasattr(loop, 'uv_select_vert'):
        loop.uv_select_vert = value
    else:
        loop[layer].select = value
for loop, point in zip(face.loops, original):
    loop[layer].uv = point
    set_selected(loop, False)
set_selected(face.loops[0], True)
bpy.context.scene.tool_settings.use_snap_uv = True
bpy.context.scene.tool_settings.snap_uv_element = {'VERTEX'}
bpy.context.scene.inu_settings.gtatools_uv_grid_cols = 4
bpy.context.scene.inu_settings.gtatools_uv_grid_rows = 4
selection = [selected(loop) for loop in face.loops]
mesh_topology = (len(bm.verts), len(bm.edges), len(bm.faces))
object_count = len(bpy.data.objects)

class View:
    def region_to_view(self, x, y): return x / 1000, y / 1000
    def view_to_region(self, u, v, clip=False): return u * 1000, v * 1000

context = NS(scene=bpy.context.scene, objects_in_mode_unique_data=[obj],
    region=NS(view2d=View(), width=1000, height=1000, type='WINDOW'), mode='EDIT_MESH', space_data=NS(mode='UV'),
    area=NS(type='IMAGE_EDITOR', header_text_set=lambda text: None, tag_redraw=lambda: None),
    preferences=NS(system=NS(ui_scale=1.)),
    window_manager=NS(modal_handler_add=lambda op: None))

Harness = type('Harness', (), {name: getattr(uv.GTATOOLS_OT_uv_grid_vertex_move, name)
    for name in ('invoke', 'modal', '_mouse', '_apply', '_finish')})
Harness.report = lambda *a: None
Harness.axis = 'FREE'
Harness.release_confirm = False

def event(kind='MOUSEMOVE', x=100, y=100, char='', ctrl=False, shift=False, value=None):
    return NS(type=kind, value=value or ('PRESS' if kind != 'MOUSEMOVE' else 'NOTHING'),
              mouse_region_x=x, mouse_region_y=y, unicode=char, ctrl=ctrl, shift=shift)

def begin():
    uv._uv_grid_visible = True
    op = Harness()
    assert op.invoke(context, event('G')) == {'RUNNING_MODAL'}
    return op

def point(): return tuple(face.loops[0][layer].uv)
def close(actual, expected):
    assert all(abs(a-b)<1e-6 for a,b in zip(actual, expected)), (actual, expected)

op = begin()
op.modal(context, event(x=245, y=247))
close(point(), (.25, .25))
# A real evaluation boundary between mouse events replaces the edit BMesh.
# Read/assert live data, not the same cached handle used by the operator.
bpy.context.view_layer.update()
bm = bmesh.from_edit_mesh(obj.data)
bm.faces.ensure_lookup_table()
face = bm.faces[0]
layer = bm.loops.layers.uv.active
op.modal(context, event(x=350, y=370))
close(point(), (.35, .37))  # no grid quantization between targets
bm.loops.layers.float.new('modal_attribute_reallocation')
bpy.context.view_layer.update()
bm = bmesh.from_edit_mesh(obj.data)
bm.faces.ensure_lookup_table()
face = bm.faces[0]
layer = bm.loops.layers.uv.active
op.modal(context, event(x=438, y=363))
close(point(), (.44, .36))  # genuine unselected UV vertex
op.modal(context, event('ESC'))
for loop, original_point in zip(face.loops, original): close(loop[layer].uv, original_point)

op = begin()
op.modal(context, event(x=245, y=247, ctrl=True))
close(point(), (.245, .247))  # Ctrl temporarily disables snapping
op.modal(context, event('ESC'))

op = begin()
op.modal(context, event('X'))
op.modal(context, event('TWO', char='2'))
close(point(), (2.1, .1))
op.modal(context, event('RET'))
close(point(), (2.1, .1))

# Gizmo invocation uses the same operator, with an initial axis and release-confirm.
for loop, p in zip(face.loops, original): loop[layer].uv = p
Harness.axis, Harness.release_confirm = 'X', True
op = begin()
assert op._axis == 0
assert op.modal(context, event(x=245, y=100)) == {'RUNNING_MODAL'}
close(point(), (.25, .1))
assert op.modal(context, event('LEFTMOUSE', x=245, y=100, value='RELEASE')) == {'FINISHED'}
close(point(), (.25, .1))
Harness.axis = 'FREE'
op = begin()
op.modal(context, event(x=600, y=500))
assert op.modal(context, event('ESC')) == {'CANCELLED'}
close(point(), (.25, .1))
assert selection == [selected(loop) for loop in face.loops]
assert mesh_topology == (len(bm.verts), len(bm.edges), len(bm.faces))
assert len(bpy.data.objects) == object_count
assert bpy.context.scene.tool_settings.snap_uv_element == {'VERTEX'}
assert bpy.context.scene.tool_settings.use_snap_uv
assert uv._uv_vertex_move is None

# Do not let the test harness keep a BMesh owner alive on behalf of production.
del bm, face, layer, loop
import gc
gc.collect()

def point():
    live = bmesh.from_edit_mesh(obj.data)
    live.faces.ensure_lookup_table()
    return tuple(live.faces[0].loops[0][live.loops.layers.uv.active].uv)

Harness.release_confirm = False
op = begin()
op.modal(context, event(x=223, y=171))
close(point(), (.373, .171))
bpy.context.view_layer.update()
op.modal(context, event(x=400, y=350))
close(point(), (.55, .35))
op.modal(context, event('ESC'))
close(point(), (.25, .1))
uv._uv_grid_visible = False

# Use an actual UV area and runtime workspace tool, not a stand-in context.
from INU_tools.tools import uv_snap_gizmo as gizmo
area = bpy.context.screen.areas[0]
area.type = 'IMAGE_EDITOR'
area.ui_type = 'UV'
region = next(r for r in area.regions if r.type == 'WINDOW')
with bpy.context.temp_override(area=area, region=region):
    uv._uv_grid_visible = True
    # Audit every WorkSpaceTool attribute used by the production module against
    # real RNA, rather than inventing properties on a stand-in tool.
    import ast
    tool_rna = bpy.types.WorkSpaceTool.bl_rna
    api_names = set(tool_rna.properties.keys()) | set(tool_rna.functions.keys()) | {'as_pointer'}
    source_tree = ast.parse(Path(gizmo.__file__).read_text(encoding='utf-8'))
    for node in ast.walk(source_tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == 'tool':
            assert node.attr in api_names, ('unsupported WorkSpaceTool attribute', node.attr)
    args = gizmo._setup_arguments(NS(idname='builtin.move', index=0, idname_fallback=''), gizmo.GROUP)
    assert args['keymap'] == 'Image Editor Tool: Uv, Move', args
    assert args['operator'] == 'transform.translate', args
    assert args['gizmo_group'] == gizmo.GROUP
    assert set(args) <= set(tool_rna.functions['setup'].parameters.keys())
    assert 'update_gpu_tag' in obj.data.bl_rna.functions
    # Real SpaceImageEditor RNA: a fake space previously hid missing properties.
    space = bpy.context.space_data
    for name in ('mode', 'show_gizmo', 'pivot_point', 'cursor_location'):
        assert name in space.bl_rna.properties, name
    tool = NS(idname='builtin.move', widget=gizmo.GROUP)
    group_context = NS(space_data=space, mode=bpy.context.mode,
        scene=bpy.context.scene, region=region,
        objects_in_mode_unique_data=bpy.context.objects_in_mode_unique_data,
        workspace=NS(tools=NS(from_space_image_mode=lambda *a, **k: tool)))
    space.show_gizmo = True
    assert gizmo.INU_GGT_uv_grid_move.poll(group_context)
    space.show_gizmo = False
    assert not gizmo.INU_GGT_uv_grid_move.poll(group_context)
    space.show_gizmo = True
    group = NS(handles=[(axis, NS()) for axis in ('X', 'Y', 'FREE')])
    for pivot in ('BOUNDING_BOX_CENTER', 'MEDIAN_POINT', 'CURSOR', 'INDIVIDUAL_ORIGINS'):
        space.pivot_point = pivot
        gizmo.INU_GGT_uv_grid_move.draw_prepare(group, group_context)
        assert all(not handle.hide and len(handle.matrix_basis) == 4
                   for _, handle in group.handles)
    assert bpy.ops.gtatools.uv_grid_vertex_move.poll()
    bpy.context.scene.tool_settings.use_snap_uv = False
    assert bpy.ops.gtatools.uv_grid_vertex_move.poll()  # Ctrl can enable snapping
    bpy.context.scene.tool_settings.use_snap_uv = True
    uv._uv_grid_visible = False
    assert not bpy.ops.gtatools.uv_grid_vertex_move.poll()
keymaps = bpy.context.window_manager.keyconfigs.addon.keymaps
for name in ('UV Editor', 'Image Generic'):
    assert any(k.idname == 'gtatools.uv_grid_vertex_move' and k.type == 'G'
               for k in keymaps[name].keymap_items)
print('UV VERTEX SNAP PASSED:', bpy.app.version_string,
      'grid/vertices, real G poll/keymaps, drag operator release/cancel, selection/topology; no UI event dispatch')
