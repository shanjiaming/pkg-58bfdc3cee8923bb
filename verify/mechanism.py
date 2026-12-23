"""Inspect an existing ORRA .blend in Blender 5.3.1. No object or key edits."""

import json
import math
import os
from pathlib import Path
from collections import Counter
import bpy
from mathutils import Vector, Matrix
from bpy_extras.object_utils import world_to_camera_view


def same(actual, expected, eps=0.00002):
    assert abs(actual - expected) <= eps, (
        bpy.context.scene.frame_current,
        actual,
        expected,
    )


def world(o):
    return o.matrix_world.copy()


def where(o):
    return o.matrix_world.translation


def matrix_error(A, B):
    return max(abs(x - y) for row_a, row_b in zip(A, B) for x, y in zip(row_a, row_b))


def rigid(group):
    inv = world(group).inverted()
    return {ob.name: inv @ world(ob) for ob in group.children_recursive}


def travel_error(group, reference):
    state = rigid(group)
    assert state.keys() == reference.keys()
    return max(matrix_error(m, reference[q]) for q, m in state.items())


def beam(ob, point, vector):
    mat = world(ob).inverted()
    origin = mat @ (Vector(point) / 1000)
    direction = (mat.to_3x3() @ Vector(vector)).normalized()
    return ob.ray_cast(origin, direction, distance=0.031)[0]


def test_vents(data):
    frame = bpy.data.objects["Cabinet | Rolled shell"].evaluated_get(data)
    assert (
        len(
            [
                m
                for m in frame.modifiers
                if m.type == "BOOLEAN" and m.show_render and m.show_viewport
            ]
        )
        == 2
    )
    count = 0
    for i in range(11):
        z = 82 + i * 9.7
        assert not beam(frame, (274, 30, z), (-1, 0, 0))
        if i < 10:
            assert beam(frame, (274, 30, z + 4.85), (-1, 0, 0))
        count += 1
    for i in range(13):
        x = 110 + i * 9.2
        assert not beam(frame, (x, 95, 330), (0, 0, -1))
        if i < 12:
            assert beam(frame, (x + 4.6, 95, 330), (0, 0, -1))
        count += 1
    reveal = bpy.data.objects["Cabinet | Reveal"].evaluated_get(data)
    for z in (88, 250):
        assert not beam(reveal, (142, -170, z), (0, 1, 0))
        assert beam(reveal, (142, -170, z + 16), (0, 1, 0))
    return count


def inspect():
    mode = os.environ.get("ORRA_MODE", "source")
    assert mode in {"source", "short"}
    pitch = 164 if mode == "source" else 132
    data = bpy.data
    s = bpy.context.scene
    s.frame_set(1)
    dg = bpy.context.evaluated_depsgraph_get()
    assert (
        s.frame_start == 1
        and s.frame_end == 120
        and s.render.fps == 24
        and s.render.fps_base == 1
    )
    assert s.camera.name == "01 / Review" and len(data.cameras) == 5
    assert len(data.materials) == 26 and all(m.users for m in data.materials)
    assert not data.libraries and not list(bpy.utils.blend_paths()) and not data.texts
    assert not data.node_groups and not data.armatures and s.rigidbody_world is None
    assert not any(an and an.drivers for an in [o.animation_data for o in data.objects])
    assert len(data.meshes) >= 370 and len(data.actions) == 12
    mods = Counter(m.type for o in data.objects for m in o.modifiers)
    assert mods["ARRAY"] == 10 and mods["BOOLEAN"] == 4 and mods["BEVEL"] >= 364
    n = test_vents(dg)
    objects = s.objects
    hinge = objects["Door | Hinge"]
    north = objects["Mount | North"]
    south = objects["Mount | South"]
    handle = objects["Pull | Rib"]
    table = objects["Table | Rotation"]
    cage = objects["Carrier | Spider"]
    timer = objects["Dial | Timer"]
    assert all(o.parent == hinge for o in [north, south, handle])
    assert len(north.children) == len(south.children) == 6
    assert len(hinge.children_recursive) == 39
    assert len(table.children_recursive) == 47
    assert len(cage.children_recursive) == 7
    assert len(timer.children_recursive) == 52
    cons = hinge.constraints["Swing | 108 degrees"]
    assert cons.type == "LIMIT_ROTATION" and cons.use_limit_z and not cons.mute
    same(cons.min_z, math.radians(-108))
    same(cons.max_z, 0)
    for obj, sign in [(north, 1), (south, -1)]:
        expected = Vector((0.117, -0.248, 0.169 + sign * pitch / 2000))
        assert (where(obj) - expected).length < 0.00001
    assert (where(handle) - Vector((0.117, -0.248, 0.169))).length < 0.00001
    for dim, target in zip(handle.dimensions, (20.28, 20.28, pitch)):
        same(1000 * dim, target, 0.04)
    rest = {g: rigid(g) for g in (hinge, table, cage, timer)}
    angle_track = []
    max_drift = 0
    closest = 1.0
    extrema = []
    vis = [
        o
        for o in s.objects
        if o.type in ("MESH", "FONT")
        and not o.hide_render
        and not o.name.startswith("Backdrop")
    ]
    proof = []
    for i in range(1, 121):
        s.frame_set(i)
        inv = world(hinge).inverted()
        actual = math.degrees(hinge.matrix_world.to_euler().z)
        angle_track.append(actual)
        if i <= 55:
            same(actual, 0, 0.001)
        if i >= 97:
            same(actual, -104, 0.001)
        assert -104.001 <= actual <= 0.001
        same(
            math.degrees(table.matrix_world.to_euler().z),
            -30 + min(i - 1, 48) * 2.5,
            0.001,
        )
        same(
            math.degrees(cage.matrix_world.to_euler().z),
            -18 + min(i - 1, 48) * 1.25,
            0.001,
        )
        same(
            math.degrees(timer.matrix_world.to_euler().y),
            36 - min(i - 1, 48) * 0.75,
            0.001,
        )
        lit = "".join(
            c for c in "abcdefg" if objects["Clock | Unit 3." + c].scale.x > 0.9
        )
        assert lit == ("abdeg" if i <= 24 else "bc" if i <= 48 else "abcdef"), (i, lit)
        for g, rel in rest.items():
            max_drift = max(max_drift, travel_error(g, rel))
        same((where(north) - where(south)).length * 1000, pitch, 0.03)
        for fixed, key, sign in [(north, "North", 1), (south, "South", -1)]:
            mount = objects[key + " | Elbow"]
            assert (where(fixed) - where(mount)).length < 0.00001
            tip = world(handle) @ Vector((0, 0, 0.082 * sign))
            assert (tip - where(fixed)).length < 0.00003
        assert (inv @ where(handle) - Vector((0.363, -0.05, 0))).length < 0.00001
        # Check every visible object's transformed local bounding box against
        # the main camera. The separate close-up cameras deliberately crop.
        margins = []
        for ob in vis:
            render = ob.evaluated_get(dg)
            for vertex in render.bound_box:
                u, v, distance = world_to_camera_view(
                    s, s.camera, world(render) @ Vector(vertex)
                )
                assert s.camera.data.clip_start < distance < s.camera.data.clip_end
                margins.append(min(u, 1 - u, v, 1 - v))
        near = min(margins)
        assert near > 0.035, (i, near)
        extrema.append(near)
        closest = min(closest, near)
        if i in (1, 24, 25, 48, 49, 55, 76, 97, 120):
            proof.append(
                [
                    i,
                    round(actual, 4),
                    round(1000 * where(north).x, 3),
                    round(1000 * where(north).y, 3),
                    lit,
                ]
            )
    assert max_drift < 0.00001
    assert all(x >= y - 0.0001 for x, y in zip(angle_track, angle_track[1:]))
    assert all(angle_track[j] > angle_track[j + 1] for j in range(54, 96))
    s.frame_set(1)
    return dict(
        version=bpy.app.version_string,
        mode=mode,
        frames=len(angle_track),
        span_mm=pitch,
        vents=n,
        receivers=2,
        display="02 / 01 / 00",
        modifiers=dict(mods),
        objects=len(s.objects),
        margin_fraction=round(closest, 6),
        closest_frame=extrema.index(closest) + 1,
        max_matrix_difference=round(max_drift, 9),
        children=sum(len(d) for d in rest.values()),
        samples=proof,
    )


report = inspect()
print("ORRA_AUDIT=" + json.dumps(report, sort_keys=True))
if os.environ.get("ORRA_OUTPUT"):
    Path(os.environ["ORRA_OUTPUT"]).write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
