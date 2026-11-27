"""
make_building_samples.py - single-building samples from the cyberpunk city.

Uses the same building code and materials as generate_city.py, but builds each
building on its own, centred on a small wet pavement base, with its own camera.
Saves a .blend and a render for each into progress/building_samples/:

    1_skyscraper            elite sky-blue tower: setbacks, gold trim, spire, sky platform
    2a_slum_rundown_block   messy stacked slum block with neon signs, cables, bulbs
    2b_slum_tin_shacks      classic slum lot: stacked tin shacks
    3a_building_brick       flat-roof brick building
    3b_building_concrete    flat-roof light-concrete building
    3c_building_office      flat-roof tan office building
    0_lineup                all six side by side (shows the gap between the classes)

Run:  blender -b --python make_building_samples.py
"""

import math
import os
import random
import re
import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
GEN = os.path.join(HERE, "generate_city.py")
OUT = os.path.join(HERE, "progress", "building_samples")
os.makedirs(OUT, exist_ok=True)

# 1) load the city's building code and materials with a tiny throwaway city
src = open(GEN).read()
for name, value in (("RENDER_ON_RUN", "False"), ("SAVE_BLEND", "False"),
                    ("SLUM_BUILDING_COUNT", "100"), ("TOWER_COUNT", "1"), ("CLUSTER_RADIUS", "20.0"),
                    ("DAYTIME", "False"), ("DESERT_RADIUS", "600.0"), ("CITY_WALL", "False")):
    src = re.sub(rf"^{name}\s*=.*$", f"{name} = {value}", src, flags=re.M)
city = {"__file__": GEN, "__name__": "__main__"}
exec(compile(src, GEN, "exec"), city)
scene = bpy.context.scene
add, CUBE, CYL, SPHERE = city["add"], city["CUBE"], city["CYL"], city["SPHERE"]
city["SLUM_FLOORS"] = (7, 11)                    # a decent height for the showcase


def clear_objects():
    bpy.data.batch_remove(list(bpy.data.objects))


def build_skyscraper(x=0.0, y=0.0, floors=120, w=32.0):
    """Elite tower like the ones in the city, with a gated sky platform."""
    T = city["TOWERS"]
    h = floors * city["TOWER_FLOOR_H"]
    tw, td, z = w, w * 0.9, 0.0
    fracs = (1.0, 0.65, 0.4)
    for f in fracs:                                              # setback tiers
        th = h * f / sum(fracs)
        add("Tower", CUBE, T, (x, y, z + th / 2), (tw, td, th), city["TOWER_MATS"][0])
        add("Tower_Crown", CUBE, T, (x, y, z + th - 1.5), (tw + 0.6, td + 0.6, 1.2), city["TRIM_MATS"][0])
        z += th
        tw, td = tw * 0.78, td * 0.78
    add("Spire", CYL, T, (x, y, z + 22), (1.2, 1.2, 44), city["PLINTH"])
    add("Beacon", SPHERE, T, (x, y, z + 44), (2.5, 2.5, 2.5), city["BEACON"])
    pz, R = h * 0.35, w / 2 + 20                                  # gated sky platform + villas
    add("Platform", CYL, T, (x, y, pz), (2 * R, 2 * R, 2.5), city["PLINTH"])
    add("Platform_Rim", CYL, T, (x, y, pz - 0.6), (2 * R + 0.8, 2 * R + 0.8, 0.5), city["TRIM_MATS"][0])
    for i in range(6):
        a = i / 6 * math.tau + 0.3
        rr = (w / 2 + R) / 2 + 2
        vh = 4.5
        add("Villa", CUBE, T, (x + rr * math.cos(a), y + rr * math.sin(a), pz + 1.25 + vh / 2),
            (7, 6, vh), city["VILLA"], (0, 0, a))


def build_slum_block(x=0.0, y=0.0):
    b = city["slum_building"](x, y, 12, 12)
    for _ in range(4):
        city["neon_sign"](b)
    city["street_details"](b)
    city["fire_barrel"](x + 8, y - 4)


def build_shacks(x=0.0, y=0.0):
    city["shanty_cluster"](x, y, 14, 14)


def build_flat(material_name, x=0.0, y=0.0):
    city["FLAT_MATS"] = [bpy.data.materials[material_name]]     # force this facade
    b = city["flat_roof_building"](x, y, 12, 12)
    city["neon_sign"](b)


def bounds():
    """World-space bounding box of everything except lights/cameras."""
    bpy.context.view_layer.update()              # new objects get their real transforms here
    pts =[o.matrix_world @ Vector(c) for o in bpy.data.objects if o.type == "MESH" for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def stage_and_save(name):
    """Add a pavement base, studio lights and a framed camera, then save + render."""
    lo, hi = bounds()
    size = hi - lo
    centre = (lo + hi) / 2
    pad = max(size.x, size.y) * 0.5 + 6
    add("Base", CUBE, city["SLUMS"], (centre.x, centre.y, -0.5),
        (size.x + pad, size.y + pad, 1.0), city["PAVEMENT"])

    for lname, energy, color, rot in (("Key_Moon", 3.5, (0.7, 0.72, 0.95), (50, 0, -150)),
                                      ("Rim", 1.2, (0.9, 0.6, 1.0), (60, 0, 40))):
        ld = bpy.data.lights.new(lname, "SUN")
        ld.energy, ld.color = energy, color
        ob = bpy.data.objects.new(lname, ld)
        ob.rotation_euler = tuple(math.radians(v) for v in rot)
        city["HAZE"].objects.link(ob)

    # tall buildings get a portrait frame, the rest landscape
    footprint = max(size.x, size.y)
    portrait = size.z > footprint * 1.5 and name != "0_lineup"
    scene.render.resolution_x, scene.render.resolution_y = (1080, 1920) if portrait else (1920, 1080)

    # 3/4 view from the front-left, slightly above, just far enough to fit height and width
    lens = 50
    sensor = 36.0                                    # fits the longer side of the frame
    long_fov = 2 * math.atan(sensor / 2 / lens)
    short_fov = 2 * math.atan(sensor * 9 / 16 / 2 / lens)
    vfov, hfov = (long_fov, short_fov) if portrait else (short_fov, long_fov)
    dist = max(size.z * 0.55 / math.tan(vfov / 2),
               footprint * 0.85 / math.tan(hfov / 2)) + footprint * 0.6
    direction = Vector((-0.75, -1.0, 0.35)).normalized()
    cam = city["add_camera"](f"Cam_{name}", city["CAMS"], centre + direction * dist, centre, lens)
    scene.camera = cam
    scene.eevee.volumetric_start, scene.eevee.volumetric_end = 1.0, dist * 3

    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, f"{name}.blend"), copy=True)
    scene.render.filepath = os.path.join(OUT, f"{name}.png")
    bpy.ops.render.render(write_still=True)
    print(f"[samples] saved {name}")


samples = [
    ("1_skyscraper", lambda: build_skyscraper()),
    ("2a_slum_rundown_block", lambda: build_slum_block()),
    ("2b_slum_tin_shacks", lambda: build_shacks()),
    ("3a_building_brick", lambda: build_flat("Brick")),
    ("3b_building_concrete", lambda: build_flat("Concrete_Light")),
    ("3c_building_office", lambda: build_flat("Office_Tan")),
]

# 2) one file per building
for i, (name, build) in enumerate(samples):
    clear_objects()
    random.seed(city["SEED"] + i)
    build()
    stage_and_save(name)

# 3) all six in a row: the skyscraper towers over everything else
clear_objects()
for i, (name, build) in enumerate(samples):
    random.seed(city["SEED"] + i)
    if i == 0:
        build_skyscraper(x=0, y=0)
    else:
        x = 30 + i * 22
        {1: build_slum_block, 2: build_shacks}.get(i, lambda x, y: None)(x, 0)
        if i >= 3:
            build_flat(("Brick", "Concrete_Light", "Office_Tan")[i - 3], x, 0)
stage_and_save("0_lineup")
print(f"[samples] all saved in {OUT}")
