"""
make_progress.py - save the cyberpunk city as a series of build stages.

Builds the city at night with generate_city.py (DAYTIME = False), then strips it
back one layer at a time, saving a .blend and two renders (wide + street) for each:

    progress/01_blockout          plain gray clay massing: desert, slums, towers
    progress/02_facades           materials: windows, brick, tin, sky-blue glass, sand
    progress/03_neon_and_lights   neon signs, bulbs, fires, cables, point lights
    progress/04_night             smog, bloom, stars and moon: the full night city

The finished cities are made by make_final.py: 05_final (day, the main final look)
and 06_final_night (night), each with all 21 camera views.

Run:  blender -b --python make_progress.py
"""

import os
import re
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
GEN = os.path.join(HERE, "generate_city.py")
OUT = os.path.join(HERE, "progress")
os.makedirs(OUT, exist_ok=True)

# 1) build the finished city, but let this script handle saving and rendering
src = open(GEN).read()
src = re.sub(r"^RENDER_ON_RUN\s*=.*$", "RENDER_ON_RUN = False", src, flags=re.M)
src = re.sub(r"^SAVE_BLEND\s*=.*$", "SAVE_BLEND = False", src, flags=re.M)
src = re.sub(r"^DAYTIME\s*=.*$", "DAYTIME = False", src, flags=re.M)
city = {"__file__": GEN, "__name__": "__main__"}
exec(compile(src, GEN, "exec"), city)

scene = bpy.context.scene
ee = scene.eevee


def save_stage(name, all_views=False):
    """Save the current state as progress/<name>.blend plus wide and street renders.
    all_views=True also renders all 13 cameras into progress/<name>_views/."""
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, f"{name}.blend"), copy=True)
    for cam, shot in ((city["cam_wide"], "wide"), (city["cam_street"], "street")):
        scene.camera = cam
        ee.volumetric_start, ee.volumetric_end = city["volume_range"](cam)
        scene.render.filepath = os.path.join(OUT, f"{name}_{shot}.png")
        bpy.ops.render.render(write_still=True)
    if all_views:
        city["render_views"](os.path.join(OUT, f"{name}_views"))
    scene.camera = city["cam_street"]
    print(f"[progress] saved {name}")


def remove(objects):
    bpy.data.batch_remove(list(objects))


# 4) the full city at night
save_stage("04_night")

# 3) no smog, no bloom
remove(o for o in bpy.data.objects if o.name.startswith("Smog"))
scene.render.use_compositing = False
save_stage("03_neon_and_lights")

# 2) no neon, bulbs, fires, cables, point lights or wall floodlights - just the buildings' own materials
details = ("Bulb", "Fire", "Barrel", "Cable")
remove(o for o in bpy.data.objects
       if o.users_collection and o.users_collection[0].name == "Neon"
       or o.name.startswith(details)
       or (o.type == "LIGHT" and o.data.type in ("POINT", "SPOT")))
save_stage("02_facades")

# 1) clay blockout: every surface plain gray, lit by a brighter moon and a gray sky
clay = bpy.data.materials.new("Clay")
if clay.node_tree is None:
    clay.use_nodes = True
bsdf = clay.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Base Color"].default_value = (0.35, 0.35, 0.37, 1)
bsdf.inputs["Roughness"].default_value = 0.8
for o in bpy.data.objects:
    if o.type == "MESH":
        for slot in o.material_slots:
            slot.material = clay
bpy.data.objects["Moon"].data.energy = 4.0
world = bpy.data.worlds.new("Clay_Sky")
if world.node_tree is None:
    world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.25, 0.25, 0.27, 1)
scene.world = world
save_stage("01_blockout")

print(f"[progress] all stages saved in {OUT}")
