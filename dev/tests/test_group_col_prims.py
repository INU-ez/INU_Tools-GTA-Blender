"""Folder export keeps imported COL primitives, without moving scene objects.

Run without Blender: python -m pytest -q dev/tests/test_group_col_prims.py
Only mesh collection/RNA are stubbed; primitive collectors and COL/CST file
writers/readers run unchanged through the real group export engine.
"""

import ast
import math
from pathlib import Path
import re
import sys
import types

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'INU_tools'))
from core import col, cst, model_classify  # noqa: E402

PKG = '_group_col_test'


def _functions(filename, namespace, names=None):
    path = ROOT / 'INU_tools' / filename
    tree = ast.parse(path.read_text(encoding='utf-8'))
    body = [node for node in tree.body if isinstance(node, ast.FunctionDef)
            and (names is None or node.name in names)]
    exec(compile(ast.Module(body=body, type_ignores=[]), str(path), 'exec'),
         namespace)
    return namespace


class _Vector(tuple):
    x = property(lambda self: self[0])
    y = property(lambda self: self[1])
    z = property(lambda self: self[2])

    def copy(self):
        return _Vector(self)


class _Matrix:
    def __init__(self, location, scale):
        self.translation = _Vector(location)
        self.scale = _Vector(scale)

    def to_scale(self):
        return self.scale

    def decompose(self):
        rotation = types.SimpleNamespace(to_matrix=lambda: (
            (1, 0, 0), (0, 1, 0), (0, 0, 1)))
        return self.translation, rotation, self.scale

    def to_3x3(self):
        return types.SimpleNamespace(col=[
            tuple(self.scale[i] if i == j else 0 for j in range(3))
            for i in range(3)])


class _Object:
    def __init__(self, name, kind='EMPTY', parent=None, display='SPHERE',
                 location=(0, 0, 0), scale=(1, 1, 1), tag='OBJ', **props):
        self.name, self.type, self.parent = name, kind, parent
        self.location, self.scale = _Vector(location), _Vector(scale)
        self.empty_display_type, self.empty_display_size = display, 0.75
        self.children, self.material_slots, self.props = [], [], props
        self.inu = types.SimpleNamespace(type=tag, col_material=7, col_flags=1,
                                         col_brightness=2, col_light=0x4E)
        if parent is not None:
            parent.children.append(self)

    @property
    def matrix_world(self):
        if self.parent is None:
            return _Matrix(self.location, self.scale)
        pm = self.parent.matrix_world
        return _Matrix(
            [pm.translation[i] + self.location[i] * pm.scale[i]
             for i in range(3)],
            [self.scale[i] * pm.scale[i] for i in range(3)])

    def __contains__(self, key):
        return key in self.props

    def get(self, key, default=None):
        return self.props.get(key, default)


@pytest.fixture
def engine(monkeypatch):
    def module(name, **attrs):
        mod = types.ModuleType(PKG + '.' + name)
        mod.__dict__.update(attrs)
        monkeypatch.setitem(sys.modules, mod.__name__, mod)
        return mod

    for name in (PKG, PKG + '.ops', PKG + '.tools', PKG + '.core'):
        mod = types.ModuleType(name)
        mod.__path__ = []
        monkeypatch.setitem(sys.modules, name, mod)
    monkeypatch.setitem(sys.modules, PKG + '.core.col', col)
    monkeypatch.setitem(sys.modules, PKG + '.core.model_classify', model_classify)

    context = types.SimpleNamespace(
        scene=types.SimpleNamespace(objects=[], inu_settings=types.SimpleNamespace()),
        view_layer=types.SimpleNamespace(update=lambda: None),
        window_manager=types.SimpleNamespace(
            progress_begin=lambda *a: None, progress_update=lambda *a: None,
            progress_end=lambda: None),
        workspace=types.SimpleNamespace(status_text_set=lambda text: None))
    bpy = types.SimpleNamespace(context=context)
    groups = {}
    mu = module('tools.model_utils', bpy=bpy, re=re,
                _BLENDER_DUP_SUFFIX=re.compile(r'\.\d{3}$'))
    _functions('tools/model_utils.py', vars(mu), {
        '_get_suffixes', '_get_prefixes', '_strip_dup_suffix',
        '_mesh_has_textured_material', 'get_model_type'})
    mu.find_all_selected_model_groups = lambda: groups
    module('tools.prelight', setup_prelight_preview=lambda *a, **k: None)
    module('tools.txd_export', clear_dxt_cache=lambda: None)
    module('ops.map_link', lod_hd_names=lambda objs: {})
    img = module('ops.img_ops')
    _functions('ops/img_ops.py', vars(img), {'_col_prim_index', '_col_prims_of'})
    dff = module('ops.dff_export')
    _functions('ops/dff_export.py', vars(dff), {'_is_col_primitive_empty'})

    exp = module('ops.col_export', bpy=bpy, math=math, T=lambda s: s,
                 COL_EXPORT_WARNINGS=[])
    vars(exp).update({k: getattr(col, k) for k in (
        'ColModel', 'ColFace', 'ColSphere', 'ColBox', 'Bounds', 'Vec3',
        'Surface', 'write_col_file', 'write_col')})
    _functions('ops/col_export.py', vars(exp))
    # Holders have no mesh geometry; all sphere/box collection stays real.
    exp._collect_mesh = lambda *a: None
    exp._resolve_col_version = lambda context=None: 3
    exp._resolve_target_game = lambda context=None: 'SA'
    exp._col_light_settings = lambda: ('MATERIAL', 0, 0)
    exp.audit_col = lambda *a, **k: ([], [])
    cst_exp = module('ops.cst_export', ColModel=col.ColModel,
                     write_cst=cst.write_cst)
    for name in ('_collect_mesh', '_collect_shadow_mesh', '_collect_empty',
                 '_is_shadow_mesh', '_compute_bounds', '_prim_anchor',
                 '_refresh_for_prims'):
        setattr(cst_exp, name, getattr(exp, name))
    _functions('ops/cst_export.py', vars(cst_exp), {'export_cst'})
    import os
    group = module('ops.inu_export', os=os, T=lambda s: s)
    _functions('ops/inu_export.py', vars(group), {
        '_col_export_objects', '_export_model_group', 'run_group_export'})
    return types.SimpleNamespace(context=context, groups=groups, group=group,
                                 col=exp, cst=cst_exp, utils=mu)


def _model(engine, name='lamp', offset=(100, 200, 300)):
    mesh = _Object(name + '_COL', kind='MESH', tag='COL', location=offset)
    # Child renamed after import, old OBJ tag: ownership must still work.
    sphere = _Object('renamed_sphere', parent=mesh, location=(1, 2, 3))
    # Loose box from single-file import, moved to the model's placement.
    box = _Object(name + '_box_0', display='CUBE',
                  location=[offset[i] + (4, 5, 6)[i] for i in range(3)],
                  scale=(0.5, 1, 2), tag='COL')
    engine.context.scene.objects.extend([mesh, sphere, box])
    engine.groups[name] = {'DFF': None, 'LOD': None, 'COL': mesh}
    return mesh, sphere, box


def _run(engine, directory, **kwargs):
    return engine.group.run_group_export(
        engine.context, str(directory), skip_dff=True, skip_col=False,
        skip_lod=True, skip_txd=True, **kwargs)


def _assert_primitives(model, center=(1, 2, 3), radius=0.75):
    assert len(model.spheres) == len(model.boxes) == 1
    sphere, box = model.spheres[0], model.boxes[0]
    assert (sphere.center.x, sphere.center.y, sphere.center.z) == pytest.approx(center)
    assert sphere.radius == pytest.approx(radius)
    assert (box.bb_min.x, box.bb_min.y, box.bb_min.z) == (3.5, 4, 4)
    assert (box.bb_max.x, box.bb_max.y, box.bb_max.z) == (4.5, 6, 8)
    for surface in (sphere.surface, box.surface):
        assert (surface.material, surface.flags, surface.brightness,
                surface.light) == (7, 1, 2, 0x4E)


def test_folder_col_and_cst_keep_primitives_and_placement(engine, tmp_path):
    objects = _model(engine)
    before = [(o.location, o.scale, o.parent) for o in objects]
    exported, errors, *_ = _run(engine, tmp_path, skip_cst=False,
                                name_override='renamed')
    assert errors == []
    assert set(exported) == {'renamed.col', 'renamed.cst'}
    model = col.read_col((tmp_path / 'renamed.col').read_bytes())[0]
    _assert_primitives(model)
    text_model = cst.read_cst(str(tmp_path / 'renamed.cst'))[0]
    # CST cannot store all binary surface fields, but keeps both primitives.
    assert len(text_model.spheres) == len(text_model.boxes) == 1
    assert text_model.boxes[0].bb_max.z == 8
    assert [(o.location, o.scale, o.parent) for o in objects] == before


@pytest.mark.parametrize('with_cst', [False, True])
def test_library_keeps_each_models_primitives(engine, tmp_path, with_cst):
    a = _model(engine, 'a')
    b = _model(engine, 'b', (500, 600, 700))
    before = [(o.location, o.scale, o.parent) for o in (*a, *b)]
    exported, errors, *_ = _run(engine, tmp_path, col_library=True,
                                skip_cst=not with_cst)
    assert errors == []
    expected = ['a.cst', 'b.cst'] if with_cst else []
    assert exported == expected + ['collision.col (2 records)']
    models = col.read_col((tmp_path / 'collision.col').read_bytes())
    assert [m.model_name for m in models] == ['a', 'b']
    for model in models:
        _assert_primitives(model)
        if with_cst:
            text = cst.read_cst(str(tmp_path / (model.model_name + '.cst')))[0]
            assert len(text.spheres) == len(text.boxes) == 1
    assert [(o.location, o.scale, o.parent) for o in (*a, *b)] == before


def test_direct_group_export_collects_primitives(engine, tmp_path):
    _model(engine)
    exported, errors = engine.group._export_model_group(
        engine.context, str(tmp_path), 'lamp', engine.groups['lamp'],
        skip_dff=True, skip_col=False, skip_lod=True, skip_txd=True,
        backend='numpy', tri_warnings=[])
    assert errors == [] and exported == ['lamp.col']
    _assert_primitives(col.read_col((tmp_path / 'lamp.col').read_bytes())[0])


def test_child_primitives_keep_world_scale_without_placement(engine, tmp_path):
    mesh, sphere, box = _model(engine)
    mesh.scale = _Vector((2, 3, 4))
    exported, errors, *_ = _run(engine, tmp_path)
    assert errors == [] and exported == ['lamp.col']
    _assert_primitives(col.read_col((tmp_path / 'lamp.col').read_bytes())[0],
                       center=(2, 6, 12), radius=3)


def test_owned_primitives_exclude_other_imports_rigs_and_effects(engine):
    mesh, sphere, box = _model(engine)
    sphere.name = 'lamp_sphere_0'  # Both child and name lookup: collect once.
    other = _Object('lamp_COL.001', kind='MESH', tag='COL')
    wrong_parent = _Object('lamp_box_9', parent=other, display='CUBE')
    duplicate = _Object('lamp_box_0.001', display='CUBE')
    excluded = [
        _Object('frame', parent=mesh, inu_bone_id=0),
        _Object('dummy', parent=mesh, dff_frame_pos=(0, 0, 0)),
        _Object('effect', parent=mesh, tag='2DFX'),
        _Object('disabled', parent=mesh, tag='NON'),
        _Object('axes', parent=mesh, display='PLAIN_AXES'),
    ]
    scene = engine.context.scene.objects
    scene.extend([other, wrong_parent, duplicate, *excluded])
    idx = sys.modules[PKG + '.ops.img_ops']._col_prim_index(scene)
    assert engine.group._col_export_objects(mesh, idx) == [mesh, sphere, box]
    assert engine.group._col_export_objects(other, idx) == [
        other, wrong_parent, duplicate]


@pytest.mark.parametrize('library', [False, True])
def test_writer_error_preserves_scene(engine, tmp_path, monkeypatch, library):
    objects = _model(engine)
    before = [(o.location, o.scale, o.parent) for o in objects]

    def fail(*args, **kwargs):
        assert [(o.location, o.scale, o.parent) for o in objects] == before
        raise RuntimeError('write failed')

    monkeypatch.setattr(engine.col,
                        'export_col_library' if library else 'export_col', fail)
    exported, errors, *_ = _run(engine, tmp_path, col_library=library)
    assert exported == [] and len(errors) == 1
    assert 'write failed' in errors[0]
    assert [(o.location, o.scale, o.parent) for o in objects] == before


@pytest.mark.parametrize('library', [False, True])
def test_empty_col_still_omits_all_geometry(engine, tmp_path, monkeypatch, library):
    _model(engine)
    monkeypatch.setattr(engine.col, '_empty_col_bounds',
                        lambda *a: col.Bounds(col.Vec3(0, 0, 0), 1,
                                               col.Vec3(-1, -1, -1),
                                               col.Vec3(1, 1, 1)))
    exported, errors, *_ = _run(engine, tmp_path, col_library=library,
                                empty_col=True)
    assert exported and errors == []
    path = tmp_path / ('collision.col' if library else 'lamp.col')
    model = col.read_col(path.read_bytes())[0]
    assert not model.spheres and not model.boxes and not model.faces
