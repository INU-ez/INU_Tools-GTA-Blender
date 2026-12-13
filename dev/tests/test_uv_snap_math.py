"""Actual point-target snapping, not GRID/INCREMENT movement quantization."""
import importlib.util
from pathlib import Path
import unittest

PATH = Path(__file__).resolve().parents[2] / 'INU_tools/tools/uv_snap_math.py'
spec = importlib.util.spec_from_file_location('uv_snap_math', PATH)
snap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(snap)
project = lambda u, v: (u * 1000, v * 1000)


class VertexSnapMathTests(unittest.TestCase):
    def test_grid_node_attraction_is_local_not_incremental(self):
        targets = snap.build_targets([], 4, 4, project, 12)
        delta, hit = snap.snap_delta([(.1, .1)], (.145, .147), targets, project, 12)
        self.assertAlmostEqual(delta[0], .15)
        self.assertAlmostEqual(delta[1], .15)
        self.assertEqual(hit, (.25, .25))
        delta, hit = snap.snap_delta([(.1, .1)], (.245, .271), targets, project, 12)
        self.assertEqual(delta, (.245, .271))  # free movement away from targets
        self.assertIsNone(hit)

    def test_real_uv_vertices_still_snap(self):
        targets = snap.build_targets([(.44, .36)], 4, 4, project, 12)
        delta, hit = snap.snap_delta([(.1, .1)], (.338, .263), targets, project, 12)
        self.assertAlmostEqual(delta[0], .34)
        self.assertAlmostEqual(delta[1], .26)
        self.assertAlmostEqual(hit[0], .44)
        self.assertAlmostEqual(hit[1], .36)

    def test_rectangular_grid_and_outside_texture(self):
        targets = snap.build_targets([], 8, 2, project, 12)
        delta, hit = snap.snap_delta([(0., 0.)], (.371, .495), targets, project, 12)
        self.assertEqual(hit, (.375, .5))
        delta, hit = snap.snap_delta([(0., 0.)], (1.25, .5), targets, project, 12)
        self.assertIsNone(hit)  # no invisible grid targets beyond the overlay
        self.assertEqual(delta, (1.25, .5))

    def test_selected_vertices_move_together_and_axis_is_preserved(self):
        sources = [(.1, .1), (.3, .3)]
        targets = snap.build_targets([], 4, 4, project, 12)
        delta, hit = snap.snap_delta(sources, (.145, .147), targets, project, 12)
        self.assertAlmostEqual(delta[0], .15)
        self.assertAlmostEqual(delta[1], .15)
        targets = snap.build_targets([(.25, .105)], 4, 4, project, 12)
        delta, hit = snap.snap_delta([(.1, .1)], (.147, 0), targets, project, 12, axis=0)
        self.assertAlmostEqual(delta[0], .15)
        self.assertEqual(delta[1], 0)

    def test_axis_drag_projects_targets_onto_the_unlocked_axis(self):
        targets = snap.build_targets([], 4, 4, project, 12)
        delta, hit = snap.snap_delta([(.1, .1)], (.145, 0), targets, project, 12, axis=0)
        self.assertAlmostEqual(delta[0], .15)
        self.assertEqual(delta[1], 0)
        delta, hit = snap.snap_delta([(.1, .1)], (0, .395), targets, project, 12, axis=1)
        self.assertEqual(delta[0], 0)
        self.assertAlmostEqual(delta[1], .4)


if __name__ == '__main__':
    unittest.main()
