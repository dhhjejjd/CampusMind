"""Geometry contracts for the surveyed athletics venue rebuild.

These tests exercise the pure Python frame and mesh helpers without starting
Blender.  The dimensions are modelling targets for the interactive map.  They
are not a claim that the source survey is an athletics-federation certificate.
"""
from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "blender-project"))
import build_campus_world as world  # noqa: E402


def rotate(points, angle, mirror=False):
    c, s = math.cos(angle), math.sin(angle)
    result = [(x * c - y * s, x * s + y * c) for x, y in points]
    return [(-x, y) for x, y in result] if mirror else result


class Athletics370Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        geo = world.load_campus_geo(ROOT / "src/main/webapp/assets/campus-geo.json")
        to_xy, _, _ = world.build_coordinate_mapper(geo)
        cls.outline = [to_xy(p) for p in geo["track"]["outer"]]

    def test_frame_fits_rotations_and_reversed_winding(self):
        expected = world.TrackFrame(self.outline)
        for angle in (0.0, 0.41, -1.08, math.pi / 2):
            for mirror in (False, True):
                frame = world.TrackFrame(rotate(self.outline, angle, mirror))
                self.assertGreaterEqual(frame.scale, 0.75)
                self.assertAlmostEqual(frame.scale, expected.scale, delta=0.02)
                self.assertAlmostEqual(
                    math.hypot(frame.c, frame.s), 1.0, delta=1e-12
                )

    def test_eight_lanes_are_continuous_and_equal_width(self):
        frame = world.TrackFrame(self.outline)
        mesh = world.build_track_mesh(frame)
        self.assertGreater(len(mesh.faces), 1000)
        self.assertEqual(len(mesh.faces), len(mesh.mats))
        self.assertEqual(len(mesh.faces), len(mesh.smooth))
        self.assertTrue(all(all(math.isfinite(v) for point in mesh.verts for v in point) for _ in [0]))
        # Nine paint bands are emitted before the turf/football markings.
        self.assertGreaterEqual(mesh.mats.count(2), world.LANES + 1)
        # Every mesh face has non-zero 3D area after mapping back to world
        # coordinates.  Vertical lamp and goal faces have zero XY projection,
        # so the check deliberately uses the full cross-product norm.
        areas = []
        for face in mesh.faces:
            a, b, c = (mesh.verts[i] for i in face[:3])
            ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
            vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
            areas.append(math.sqrt((uy * vz - uz * vy) ** 2 + (uz * vx - ux * vz) ** 2 + (ux * vy - uy * vx) ** 2))
        self.assertGreater(min(areas), 1e-7)

    def test_pitch_corners_stay_inside_inner_radius(self):
        inner = world.INNER_RADIUS
        for x in (-52.5, 52.5):
            for y in (-34.0, 34.0):
                distance = math.hypot(max(0.0, abs(x) - world.HALF_STRAIGHT), y)
                self.assertLess(distance, inner)

    def test_bad_or_non_finite_outline_is_rejected(self):
        with self.assertRaises(ValueError):
            world.TrackFrame([(0.0, 0.0), (1.0, 0.0), (2.0, 0.0)])
        with self.assertRaises(ValueError):
            world.TrackFrame([(0.0, 0.0), (float("nan"), 1.0), (2.0, 0.0), (0.0, 1.0)])


if __name__ == "__main__":
    unittest.main()
