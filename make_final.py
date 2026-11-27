"""
make_final.py - the finished city with all of its camera views, by day or by night.

Day (the main final look, DAYTIME = True):
    blender -b --python make_final.py
        progress/05_final.blend, 05_final_wide.png, 05_final_street.png, 05_final_views/

Night (same city: moonlit desert, stars, neon slums under a glowing smog lid):
    blender -b --python make_final.py -- night
        progress/06_final_night.blend, 06_final_night_wide.png, 06_final_night_street.png,
        06_final_night_views/

Quick low-res test of a few views (nothing saved):
    CITY_PREVIEW_DIR=/some/folder blender -b --python make_final.py [-- night]
"""

import os
import re
import sys
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
GEN = os.path.join(HERE, "generate_city.py")
OUT = os.path.join(HERE, "progress")
os.makedirs(OUT, exist_ok=True)
PREVIEW_DIR = os.environ.get("CITY_PREVIEW_DIR")
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
NIGHT = "night" in args
NAME = "06_final_night" if NIGHT else "05_final"

# build the finished city; this script does the saving and rendering
src = open(GEN).read()
for name, value in (("RENDER_ON_RUN", "False"), ("SAVE_BLEND", "False"), ("DAYTIME", str(not NIGHT))):
    src = re.sub(rf"^{name}\s*=.*$", f"{name} = {value}", src, flags=re.M)
city = {"__file__": GEN, "__name__": "__main__"}
exec(compile(src, GEN, "exec"), city)
scene = bpy.context.scene
ee = scene.eevee

if PREVIEW_DIR:
    scene.render.resolution_percentage = 50
    ee.taa_render_samples = 16
    names = ("Cam_01_Street_Alley", "Cam_02_Wide_Aerial", "Cam_03_Top_Down", "Cam_05_Side_Layers",
             "Cam_06_Low_Flyover", "Cam_10_Main_Street", "Cam_11_Shanty_District", "Cam_14_City_Gate",
             "Cam_15_Wall_Walk")
    city["render_views"](PREVIEW_DIR, [bpy.data.objects[n] for n in names if n in bpy.data.objects])
else:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, f"{NAME}.blend"), copy=True)
    for cam, shot in ((city["cam_wide"], "wide"), (city["cam_street"], "street")):
        scene.camera = cam
        ee.volumetric_start, ee.volumetric_end = city["volume_range"](cam)
        scene.render.filepath = os.path.join(OUT, f"{NAME}_{shot}.png")
        bpy.ops.render.render(write_still=True)
    city["render_views"](os.path.join(OUT, f"{NAME}_views"))
    print(f"[final] saved {NAME} in {OUT}")
