"""Bind the UV Move tool to the same grid-aware operator as G.

Only the Move tool's runtime gizmo binding is replaced, and restored on exit.
No native snap settings, selection, geometry or toolbar definitions are changed.
"""
import math
import bpy
from mathutils import Matrix
from . import uv_tools as uv
from . import uv_snap_log as snaplog

GROUP = 'INU_GGT_uv_grid_move'
NATIVE = 'IMAGE_GGT_gizmo2d_translate'
_bindings = {}


def _setup_arguments(tool, group):
    # WorkSpaceTool exposes widget, but setup's keymap/operator arguments are
    # not readable RNA properties. Read these from Blender's ToolDef instead.
    from bl_ui.space_toolsystem_common import ToolSelectPanelHelper
    cls = ToolSelectPanelHelper._tool_class_from_space_type('IMAGE_EDITOR')
    item, _ = cls._tool_get_by_id(bpy.context, tool.idname)
    fallback = None
    if tool.idname_fallback:
        fallback, _ = cls._tool_get_by_id(bpy.context, tool.idname_fallback)
    fallback_keymap = (fallback and fallback.keymap and fallback.keymap[0]) or ''
    return dict(idname=item.idname, keymap=item.keymap[0] if item.keymap else '',
                cursor=item.cursor or 'DEFAULT', options=item.options or set(),
                gizmo_group=group, operator=item.operator or '', index=tool.index,
                idname_fallback=tool.idname_fallback,
                keymap_fallback=fallback_keymap + ' (fallback)' if fallback_keymap else '')


@snaplog.trace_errors
def _setup(tool, group):
    snaplog.log('TOOL_BIND', tool=tool.idname, previous=tool.widget, target=group)
    tool.setup(**_setup_arguments(tool, group))


@snaplog.trace_errors
def update_bindings():
    wanted = set()
    # WorkSpaceTool.setup needs a window's initialized gizmo map, absent in -b.
    if bpy.app.background:
        return None
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type != 'IMAGE_EDITOR' or area.spaces.active.mode != 'UV':
                continue
            tool = window.workspace.tools.from_space_image_mode('UV', create=False)
            if tool is None or tool.idname != 'builtin.move':
                continue
            pointer = tool.as_pointer()
            enabled = (uv._uv_grid_visible
                       and 'VERTEX' in window.scene.tool_settings.snap_uv_element)
            if tool.widget == GROUP:
                _bindings[pointer] = (window, area, tool)
            if enabled:
                wanted.add(pointer)
            if enabled and tool.widget == NATIVE:
                with bpy.context.temp_override(window=window, area=area):
                    _setup(tool, GROUP)
                _bindings[pointer] = (window, area, tool)
                area.tag_redraw()
    for pointer in list(_bindings):
        if pointer in wanted:
            continue
        window, area, tool = _bindings.pop(pointer)
        try:
            if tool.idname == 'builtin.move' and tool.widget == GROUP:
                with bpy.context.temp_override(window=window, area=area):
                    _setup(tool, NATIVE)
                area.tag_redraw()
        except ReferenceError:
            pass  # The owning workspace/window was removed.
    return .2


def start():
    update_bindings()
    if not bpy.app.background and not bpy.app.timers.is_registered(update_bindings):
        bpy.app.timers.register(update_bindings, first_interval=.2, persistent=True)


def stop():
    if bpy.app.timers.is_registered(update_bindings):
        bpy.app.timers.unregister(update_bindings)
    visible = uv._uv_grid_visible
    uv._uv_grid_visible = False
    try:
        update_bindings()
    finally:
        uv._uv_grid_visible = visible


class INU_GGT_uv_grid_move(bpy.types.GizmoGroup):
    bl_idname = GROUP
    bl_label = 'INU UV Move'
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'WINDOW'
    bl_options = {'PERSISTENT'}

    @classmethod
    @snaplog.trace_errors
    def poll(cls, context):
        tool = context.workspace.tools.from_space_image_mode('UV', create=False)
        result = (uv._uv_grid_visible and context.mode == 'EDIT_MESH'
                and context.space_data.mode == 'UV'
                and context.space_data.show_gizmo
                and 'VERTEX' in context.scene.tool_settings.snap_uv_element
                and tool is not None and tool.idname == 'builtin.move'
                and tool.widget == GROUP)
        if uv._uv_grid_visible:
            snaplog.state('GIZMO_POLL', allowed=result, mode=context.mode,
                          show=context.space_data.show_gizmo,
                          tool=tool.idname if tool else None,
                          group=tool.widget if tool else None)
        return result

    @snaplog.trace_errors
    def setup(self, context):
        snaplog.log('GIZMO_SETUP')
        self.handles = []
        for axis, color in [('X', (1., .2, .2)), ('Y', (.3, 1., .3)),
                            ('FREE', (1., 1., 1.))]:
            handle = self.gizmos.new('GIZMO_GT_move_3d' if axis == 'FREE'
                                     else 'GIZMO_GT_arrow_3d')
            handle.color = color
            handle.alpha = .75
            handle.color_highlight = (1., 1., 1.)
            handle.alpha_highlight = 1.
            handle.use_draw_modal = False
            if axis == 'FREE':
                handle.draw_style = 'RING_2D'
                handle.scale_basis = 12
            else:
                handle.draw_style = 'NORMAL'
                handle.length = .8
                handle.scale_basis = 80
            props = handle.target_set_operator('gtatools.uv_grid_vertex_move')
            props.axis = axis
            props.release_confirm = True
            self.handles.append((axis, handle))
        snaplog.log('GIZMO_READY', axes=[axis for axis, _ in self.handles])

    @snaplog.trace_errors
    def draw_prepare(self, context):
        points = [tuple(data.uv) for _, data, selected in uv.iter_visible_uv_loops(context)
                  if selected]
        snaplog.state('GIZMO_SELECTION', count=len(points), hidden=not bool(points))
        for _, handle in self.handles:
            handle.hide = not points
        if not points:
            return
        # Match the UV editor's cursor, bounding-box and median pivots.
        pivot = context.space_data.pivot_point
        if pivot == 'CURSOR':
            center = context.space_data.cursor_location
        elif pivot in {'BOUNDING_BOX_CENTER', 'CENTER'}:
            center = tuple((min(p[i] for p in points) + max(p[i] for p in points)) / 2
                           for i in range(2))
        else:
            center = tuple(sum(p[i] for p in points) / len(points) for i in range(2))
        x, y = context.region.view2d.view_to_region(*center, clip=False)
        origin = Matrix.Translation((x, y, 0))
        for axis, handle in self.handles:
            rotation = (Matrix.Rotation(math.pi / 2, 4, 'Y') if axis == 'X' else
                        Matrix.Rotation(-math.pi / 2, 4, 'X') if axis == 'Y' else
                        Matrix.Identity(4))
            handle.matrix_basis = origin @ rotation
