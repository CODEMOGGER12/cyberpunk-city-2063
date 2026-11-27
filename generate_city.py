"""
generate_city.py - procedural cyberpunk city, year 2063.

A city split by class: a dense slum drowning in smog below, and a cluster of
sky-blue luxury towers rising above the smog into clear air. The city has a
ragged, organic outline: its edges fray into shack towns and empty lots, then a
barren desert of dunes and distant mountains runs out to the horizon. The smog
sits over the slums only, so the desert stays clear. A huge concrete wall with
watchtowers rings the whole city, with a fortified gate on every desert highway.

DAYTIME = True (default) gives the final midday look: sunlit towers and desert,
while the slums sit in gloom under the smog, with amber light seeping through.
DAYTIME = False gives the neon night version.

Run (opens Blender, builds the scene, renders both cameras):
    blender --python generate_city.py
Run headless (no window):
    blender -b --python generate_city.py

Outputs, saved next to this script:
    cyberpunk_city.blend, render_street.png, render_wide.png

Targets Blender 4.2+ (EEVEE Next); tested on Blender 5.2.
"""

import bpy
import bmesh
import math
import os
import random
from mathutils import Vector
from mathutils import noise as mnoise      # Perlin noise for the desert terrain

# =============================================================================
# SETTINGS - tweak these
# =============================================================================
SEED                = 2063
DAYTIME             = True      # True = final midday look, False = neon night
SLUM_BUILDING_COUNT = 2200      # roughly the lots in the city (lots in the elite plaza and
                                # some at the frayed edge stay empty, some hold 2 buildings)
EDGE_ROUGHNESS      = 1.0       # how ragged the city outline is (0 = a plain circle)
TOWER_COUNT         = 9         # elite skyscrapers in the central cluster
HAZE_HEIGHT         = 85.0      # metres: top of the smog layer (slums top out around 45 m)
HAZE_DENSITY        = 0.011     # smog thickness (higher = thicker)
HAZE_GLOW           = 0.006     # grayish-purple self-glow of the smog (fakes neon scatter)
SMOG_TOP_LUMPS      = 0.0       # 0 = flat, crisp top line on the smog; ~0.5 = lumpy, soft top

LOT_SIZE            = 12.0      # metres: one building lot
ALLEY_WIDTH         = 4.0       # metres: narrow alleys between lots inside a block
STREET_WIDTH        = 10.0      # metres: streets between city blocks
BLOCK_LOTS          = 3         # a city block is BLOCK_LOTS x BLOCK_LOTS lots
SLUM_FLOORS         = (4, 12)
FLAT_ROOF_SHARE     = 0.30      # share of lots with tidier flat-roof buildings (parapets, stair huts)
SHANTY_SHARE        = 0.22      # share of city blocks that are classic tin-shack districts
SHANTY_SCATTER      = 0.08      # extra share of single shack lots scattered everywhere else
                                # (the rest are the messy stacked rundown blocks)
TOWER_FLOORS        = (60, 150)
SLUM_FLOOR_H        = 3.0       # metres per floor
TOWER_FLOOR_H       = 3.5
CLUSTER_RADIUS      = 95.0      # metres: radius of the elite cluster in the city centre
SKY_BRIDGES         = 4
SKY_PLATFORMS       = 3         # gated-community discs around towers

SIGNS_PER_BUILDING  = 3.0       # average neon signs per slum building
LIGHT_CHANCE_NEAR   = 0.6       # chance a sign near the street camera also gets a real light
LIGHT_CHANCE_FAR    = 0.06      # chance elsewhere (real lights cost render time)
FIRE_COUNT          = 16        # burning-waste barrels
SMOKESTACKS         = 0         # old factories with tall chimneys (0 = none)
CHIMNEY_SMOKE       = False     # black smoke plumes from the chimneys

MOON_STRENGTH       = 3.5       # cold moonlight: the desert glows blue-gray, building shapes read
MOON_COLOR          = (0.42, 0.56, 1.0)
NIGHT_ZENITH        = (0.002, 0.003, 0.01)    # night sky overhead
NIGHT_HORIZON       = (0.025, 0.03, 0.06)     # faint blue glow at the horizon
STAR_DENSITY        = 0.35      # 0 = no stars, 1 = lots

# ---- the desert around the city ----
DESERT_RADIUS       = 9000.0    # metres of desert terrain around the city centre
DUNE_HEIGHT         = 14.0      # metres: height of the sand dune ridges
MOUNTAIN_HEIGHT     = 320.0     # metres: the bare rocky ranges on the horizon
DESERT_ROADS        = 4         # dusty highways leading out of the city
DESERT_ROCKS        = 220       # scattered boulders
SMOG_SPILL          = 0.08      # share of the smog left just outside the slums (it thins out
                                # over the edge of town and is gone a few hundred metres out)

# ---- the wall around the city ----
CITY_WALL           = True      # False = no wall, the city frays straight into the desert
WALL_HEIGHT         = 46.0      # metres: top of the wall walk (the fringe slums are far lower)
WALL_MARGIN         = 1.07      # wall distance from the centre, as a share of the slum edge...
WALL_GAP            = 18.0      # ...plus this many metres, so no slum lot pokes through it
WALL_TOWER_EVERY    = 170.0     # metres of wall between watchtowers
GATE_WIDTH          = 20.0      # metres: width of the opening in each gatehouse
SQUATTER_CAMPS      = 10        # shack towns huddled against the outside of the wall

# ---- daytime look (used when DAYTIME = True) ----
CLOUD_DECK          = False     # True = no smog, a huge dark cloud deck hangs over the slums instead
CLOUD_BASE          = 72.0      # metres: underside of the cloud deck (just above the slum roofs)
CLOUD_TOP           = 118.0     # metres: lumpy top of the deck (towers rise through it)
CLOUD_DENSITY       = 0.1       # thickness of the cloud (higher = more solid)
CLOUD_COVER_DECK    = 0.7       # 0..1: how closed the deck is (lower = more holes)
CLOUD_COLOR         = (0.4, 0.38, 0.36)   # heavy dirty gray: lighter on top, dark underneath
# (the SMOG_* / DAY_HAZE_* settings below are only used when CLOUD_DECK = False)
DAY_HAZE_DENSITY    = 0.02      # thick: a real lid of smog over the slums
DAY_HAZE_GLOW       = 0.0018    # the smog glows faintly amber (sun scattered inside it)
SMOG_COLOR          = (0.2, 0.18, 0.16) # dark brown-gray, absorbs a lot of light
SMOG_GLOW_COLOR     = (1.0, 0.5, 0.12) # colour of the smog's own faint glow (amber)
SMOG_SHADE          = 0.85      # how much direct sun the smog layer blocks (0 = none, 1 = all)
SHADE_HEIGHT        = 1.0       # where in the smog the sun gets blocked (share of HAZE_HEIGHT):
                                # 1.0 = at the very top, giving a hard shade line on the smog;
                                # lower values light the top of the smog (softer, hazier look)
SUN_STRENGTH        = 7.0
SUN_DIRECTION       = (-0.6, -0.4, 0.6)      # direction towards the sun (~37 deg up: dunes cast shadows)
SEEP_COLOR          = (1.0, 0.5, 0.12)       # orangish dark yellow: sunlight filtered by smog
SEEP_GLOW           = 500000.0  # watts of the dim amber glow under the whole smog layer
SHAFT_COUNT         = 14        # slanted shafts of sun breaking through gaps in the smog (0 = none)
SHAFT_POWER         = 15000000.0  # watts per shaft (the smog swallows ~98% on the way down)
SHAFT_WIDTH         = 9.0       # cone angle of each shaft in degrees
SKY_ZENITH          = (0.02, 0.12, 0.6)      # deep blue overhead
SKY_HORIZON         = (0.95, 0.8, 0.62)      # pale warm haze at the horizon
CLOUD_COVER         = 0.35      # 0 = clear sky, 1 = overcast
CLOUD_SCALE         = 1.5       # bigger number = smaller clouds
SKY_LIGHT           = 0.6       # how strongly the sky lights the scene (lower = darker slums)
CONTRAST_LOOK       = "AgX - High Contrast"

RESOLUTION          = (1920, 1080)
RENDER_SAMPLES      = 64
RENDER_ON_RUN       = True      # render the street + wide shots when the script runs
RENDER_ALL_VIEWS    = False     # also render all 21 camera views into a views/ folder
SAVE_BLEND          = True      # save cyberpunk_city.blend next to the script

# Neon palette (linear RGB)
NEON_COLORS = {
    "pink":  (1.0, 0.03, 0.35),
    "green": (0.35, 1.0, 0.02),
    "blue":  (0.02, 0.30, 1.0),
}
# Lit-window colours: 50% first, 35% second, 15% third
WARM_WINDOWS = [(1.0, 0.45, 0.12), (1.0, 0.75, 0.42), (0.65, 0.8, 1.0)]
COOL_WINDOWS = [(0.55, 0.78, 1.0), (0.85, 0.93, 1.0), (1.0, 0.82, 0.55)]
GOLD = (1.0, 0.62, 0.2)
ICE = (0.6, 0.85, 1.0)

try:
    OUT_DIR = os.path.dirname(os.path.abspath(__file__))
except NameError:               # pasted into Blender's text editor
    OUT_DIR = os.getcwd()

if DAYTIME:                     # the daytime smog is a thicker, dirtier lid
    HAZE_DENSITY, HAZE_GLOW = DAY_HAZE_DENSITY, DAY_HAZE_GLOW

random.seed(SEED)
U = random.uniform              # short alias, used a lot below


# =============================================================================
# SCENE HELPERS
# =============================================================================
def clear_scene():
    """Delete everything in the file so each run starts clean."""
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)
    for data in (bpy.data.meshes, bpy.data.materials, bpy.data.lights,
                 bpy.data.cameras, bpy.data.worlds, bpy.data.node_groups):
        for block in list(data):
            data.remove(block)


def make_collection(name):
    coll = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(coll)
    return coll


def make_mesh(name, build):
    """Build a unit-sized mesh (1 x 1 x 1, centred) with bmesh. Every object shares
    one of these and is sized with its scale, which keeps the script fast."""
    bm = bmesh.new()
    build(bm)
    for f in bm.faces:                       # smooth the round sides of cylinders/spheres
        f.smooth = abs(f.normal.z) < 0.99 and len(bm.faces) > 6
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(None)                # one slot; each object fills it in
    return me


def add(name, mesh, coll, loc, size, mat, rot=(0.0, 0.0, 0.0)):
    """Place a shared unit mesh as a new object with its own material."""
    ob = bpy.data.objects.new(name, mesh)
    ob.location = loc
    ob.scale = size
    ob.rotation_euler = rot
    coll.objects.link(ob)
    ob.material_slots[0].link = "OBJECT"     # material per object, mesh stays shared
    ob.material_slots[0].material = mat
    return ob


def add_light(name, coll, loc, color, power, radius=0.3, shadow=False):
    ld = bpy.data.lights.new(name, "POINT")
    ld.color = color
    ld.energy = power
    ld.shadow_soft_size = radius
    ld.use_shadow = shadow
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    coll.objects.link(ob)
    return ob


def add_camera(name, coll, loc, target, lens):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_start = 0.1
    cd.clip_end = 25000                      # the desert runs out to the horizon
    ob = bpy.data.objects.new(name, cd)
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    coll.objects.link(ob)
    return ob


# =============================================================================
# MATERIAL HELPERS (small node-building toolkit)
# =============================================================================
def new_material(name):
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:                # Blender 4.x needs nodes switched on
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    return mat, nt, out


def node(nt, kind, **inputs):
    """Create a node and set input defaults by name (underscores become spaces)."""
    n = nt.nodes.new(kind)
    for key, val in inputs.items():
        n.inputs[key.replace("_", " ")].default_value = val
    return n


def _connect(nt, value, socket):
    if isinstance(value, bpy.types.NodeSocket):
        nt.links.new(value, socket)
    else:
        socket.default_value = value


def mnode(nt, op, a, b=0.0):
    """Math node; a and b may be sockets or plain numbers. Returns the output socket."""
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    _connect(nt, a, n.inputs[0])
    _connect(nt, b, n.inputs[1])
    return n.outputs[0]


def vnode(nt, op, a, b=None, scale=None):
    """Vector Math node (also used for colours). Returns the vector output socket."""
    n = nt.nodes.new("ShaderNodeVectorMath")
    n.operation = op
    _connect(nt, a, n.inputs[0])
    if b is not None:
        _connect(nt, b, n.inputs[1])
    if scale is not None:
        _connect(nt, scale, n.inputs["Scale"])
    return n.outputs["Vector"]


def xyz(nt, socket):
    """Separate a vector socket into X, Y, Z output sockets."""
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(socket, sep.inputs[0])
    return sep.outputs["X"], sep.outputs["Y"], sep.outputs["Z"]


def between(nt, s, lo, hi):
    """1 where lo < s < hi, else 0."""
    return mnode(nt, "MULTIPLY", mnode(nt, "GREATER_THAN", s, lo), mnode(nt, "LESS_THAN", s, hi))


def facade_material(name, wall_dark, wall_light, metallic=0.0, rough=0.85, windows=True,
                    floor_h=SLUM_FLOOR_H, col_w=2.0, win=(0.3, 0.7, 0.4, 0.78),
                    lit_ratio=0.35, win_strength=1.1, palette=WARM_WINDOWS,
                    glass=(0.01, 0.012, 0.018), sky_glow=0.0, band=None, band_every=5):
    """Building facade: grimy noise-coloured wall plus a grid of windows on every
    vertical face (world-space, so floors line up). About lit_ratio of the windows
    are lit, each in a random colour from `palette` with random brightness.
      win       = (left, right, bottom, top) of a window inside its grid cell, 0..1
      sky_glow  = unlit panes glow softly in the glass colour (sky-blue towers)
      band      = colour of thin glowing trim lines every `band_every` floors"""
    mat, nt, out = new_material(name)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    bsdf.inputs["Metallic"].default_value = metallic
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    info = nt.nodes.new("ShaderNodeObjectInfo")

    # dirty wall colour from noise, shifted per object so neighbours differ
    noise = node(nt, "ShaderNodeTexNoise", Scale=0.35, Detail=8.0)
    nt.links.new(geo.outputs["Position"], noise.inputs["Vector"])
    shift = mnode(nt, "ADD", mnode(nt, "MULTIPLY", info.outputs["Random"], 0.6), 0.7)
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color = 0.3, (*wall_dark, 1)
    ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = 0.7, (*wall_light, 1)
    nt.links.new(mnode(nt, "MULTIPLY", noise.outputs["Fac"], shift), ramp.inputs["Fac"])
    wall_col = ramp.outputs["Color"]
    wall_rough = mnode(nt, "ADD", mnode(nt, "MULTIPLY", noise.outputs["Fac"], 0.25), rough - 0.12)
    if not windows:
        nt.links.new(wall_col, bsdf.inputs["Base Color"])
        nt.links.new(wall_rough, bsdf.inputs["Roughness"])
        return mat

    # window grid: u runs along the wall, v counts floors
    x, y, z = xyz(nt, geo.outputs["Position"])
    u = mnode(nt, "DIVIDE", mnode(nt, "ADD", x, y), col_w)
    v = mnode(nt, "DIVIDE", z, floor_h)
    walls = mnode(nt, "LESS_THAN", mnode(nt, "ABSOLUTE", xyz(nt, geo.outputs["Normal"])[2]), 0.5)
    fu, fv = mnode(nt, "FRACT", u), mnode(nt, "FRACT", v)
    mid = (win[0] + win[1]) / 2
    mullion = between(nt, fu, mid - 0.02, mid + 0.02)              # thin frame splitting each window
    panes = mnode(nt, "MULTIPLY", between(nt, fu, win[0], win[1]), between(nt, fv, win[2], win[3]))
    mask = mnode(nt, "MULTIPLY", walls, mnode(nt, "MULTIPLY", panes, mnode(nt, "SUBTRACT", 1.0, mullion)))
    ceiling = node(nt, "ShaderNodeMapRange", From_Min=win[2], From_Max=win[3], To_Min=0.45, To_Max=1.2)
    nt.links.new(fv, ceiling.inputs["Value"])                    # interiors lit from the ceiling

    # three random numbers per window: lit?, which colour, how bright
    cell = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(mnode(nt, "FLOOR", u), cell.inputs["X"])
    nt.links.new(mnode(nt, "FLOOR", v), cell.inputs["Y"])
    nt.links.new(mnode(nt, "MULTIPLY", info.outputs["Random"], 100.0), cell.inputs["Z"])
    rnd = nt.nodes.new("ShaderNodeTexWhiteNoise")
    rnd.noise_dimensions = "3D"
    nt.links.new(cell.outputs[0], rnd.inputs["Vector"])
    r_lit, r_col, r_bright = xyz(nt, rnd.outputs["Color"])
    lit = mnode(nt, "MULTIPLY", mask, mnode(nt, "GREATER_THAN", r_lit, 1.0 - lit_ratio))
    pal = nt.nodes.new("ShaderNodeValToRGB")
    pal.color_ramp.interpolation = "CONSTANT"
    els = pal.color_ramp.elements
    els[0].position, els[0].color = 0.0, (*palette[0], 1)
    els[1].position, els[1].color = 0.5, (*palette[1], 1)
    e = els.new(0.85)
    e.color = (*palette[2], 1)
    nt.links.new(r_col, pal.inputs["Fac"])
    brightness = mnode(nt, "MULTIPLY", mnode(nt, "MULTIPLY", mnode(nt, "ADD", r_bright, 0.4), win_strength),
                       ceiling.outputs["Result"])
    emission = vnode(nt, "SCALE", pal.outputs["Color"], scale=mnode(nt, "MULTIPLY", lit, brightness))

    if sky_glow:                           # unlit glass glows sky-blue, brighter higher up
        height = node(nt, "ShaderNodeMapRange", From_Min=0.0, From_Max=450.0, To_Min=0.35, To_Max=1.0)
        nt.links.new(z, height.inputs["Value"])
        unlit = mnode(nt, "SUBTRACT", mask, lit)
        glow = mnode(nt, "MULTIPLY", mnode(nt, "MULTIPLY", unlit, height.outputs["Result"]), sky_glow)
        emission = vnode(nt, "ADD", emission, vnode(nt, "SCALE", glass, scale=glow))
    if band:                               # thin luxury trim lines
        stripe = mnode(nt, "LESS_THAN", mnode(nt, "FRACT", mnode(nt, "DIVIDE", z, floor_h * band_every)), 0.04)
        emission = vnode(nt, "ADD", emission, vnode(nt, "SCALE", band, scale=mnode(nt, "MULTIPLY", stripe, 4.0)))
    nt.links.new(emission, bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 1.0

    # windows are smooth glass, walls are rough
    base = vnode(nt, "ADD", wall_col, vnode(nt, "SCALE", vnode(nt, "SUBTRACT", glass, wall_col), scale=mask))
    nt.links.new(base, bsdf.inputs["Base Color"])
    nt.links.new(mnode(nt, "ADD", wall_rough, mnode(nt, "MULTIPLY", mnode(nt, "SUBTRACT", 0.06, wall_rough), mask)),
                 bsdf.inputs["Roughness"])
    return mat


def emission_material(name, color, strength, pattern=False, transparent=0.0):
    """Glowing material. Strength varies per object (0.4x - 1.6x) for variety.
    pattern=True adds scan bands, used for holographic ads."""
    mat, nt, out = new_material(name)
    info = nt.nodes.new("ShaderNodeObjectInfo")
    em = node(nt, "ShaderNodeEmission", Color=(*color, 1.0))
    s = mnode(nt, "MULTIPLY", mnode(nt, "ADD", mnode(nt, "MULTIPLY", info.outputs["Random"], 1.2), 0.4), strength)
    if pattern:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        wave = node(nt, "ShaderNodeTexWave", Scale=6.0, Distortion=4.0)
        wave.bands_direction = "Z"
        nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])
        s = mnode(nt, "MULTIPLY", s, mnode(nt, "ADD", mnode(nt, "MULTIPLY", wave.outputs["Fac"], 0.8), 0.3))
    nt.links.new(s, em.inputs["Strength"])
    shader = em.outputs[0]
    if transparent > 0:
        mix = node(nt, "ShaderNodeMixShader", Fac=transparent)
        clear = nt.nodes.new("ShaderNodeBsdfTransparent")
        nt.links.new(shader, mix.inputs[1])
        nt.links.new(clear.outputs[0], mix.inputs[2])
        shader = mix.outputs[0]
    nt.links.new(shader, out.inputs["Surface"])
    return mat


def wet_material(name, color):
    """Dark, metallic, low-roughness surface; noise makes mirror-like puddles."""
    mat, nt, out = new_material(name)
    bsdf = node(nt, "ShaderNodeBsdfPrincipled", Base_Color=(*color, 1.0), Metallic=0.6)
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    noise = node(nt, "ShaderNodeTexNoise", Scale=0.08, Detail=6.0)
    nt.links.new(geo.outputs["Position"], noise.inputs["Vector"])
    puddles = node(nt, "ShaderNodeMapRange", From_Min=0.45, From_Max=0.55, To_Min=0.02, To_Max=0.45)
    nt.links.new(noise.outputs["Fac"], puddles.inputs["Value"])
    nt.links.new(puddles.outputs["Result"], bsdf.inputs["Roughness"])
    return mat


def corrugated_material(name):
    """Corrugated tin for shacks: ribbed bump, a patchwork colour picked per object
    (rust, faded blue, red, green, gray) and dirty noise on top."""
    mat, nt, out = new_material(name)
    bsdf = node(nt, "ShaderNodeBsdfPrincipled", Metallic=0.5, Roughness=0.55)
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    info = nt.nodes.new("ShaderNodeObjectInfo")
    x, y, z = xyz(nt, geo.outputs["Position"])
    along = nt.nodes.new("ShaderNodeCombineXYZ")              # ribs run along every wall
    nt.links.new(mnode(nt, "ADD", x, y), along.inputs["X"])
    ribs = node(nt, "ShaderNodeTexWave", Scale=2.0)
    ribs.bands_direction = "X"
    nt.links.new(along.outputs[0], ribs.inputs["Vector"])
    bump = node(nt, "ShaderNodeBump", Strength=0.5, Distance=0.03)
    nt.links.new(ribs.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    patch = nt.nodes.new("ShaderNodeValToRGB")
    patch.color_ramp.interpolation = "CONSTANT"
    colors = [(0.3, 0.1, 0.04), (0.08, 0.16, 0.25), (0.27, 0.06, 0.04), (0.08, 0.17, 0.09), (0.2, 0.2, 0.2)]
    els = patch.color_ramp.elements
    els[0].position, els[0].color = 0.0, (*colors[0], 1)
    els[1].position, els[1].color = 0.2, (*colors[1], 1)
    for i, c in enumerate(colors[2:], start=2):
        e = els.new(i * 0.2)
        e.color = (*c, 1)
    nt.links.new(info.outputs["Random"], patch.inputs["Fac"])
    grime = node(nt, "ShaderNodeTexNoise", Scale=0.8, Detail=6.0)
    nt.links.new(geo.outputs["Position"], grime.inputs["Vector"])
    dirt = mnode(nt, "ADD", mnode(nt, "MULTIPLY", grime.outputs["Fac"], 0.9), 0.3)
    nt.links.new(vnode(nt, "SCALE", patch.outputs["Color"], scale=dirt), bsdf.inputs["Base Color"])
    return mat


def smog_material():
    """Principled Volume: grayish-purple smog, thicker near the ground, fading out
    at HAZE_HEIGHT. It follows the city's ragged outline: full strength over the
    slums, thinning to a faint SMOG_SPILL over the edge of town, gone over the
    open desert. Faint purple glow down low."""
    mat, nt, out = new_material("Smog")
    vol = node(nt, "ShaderNodeVolumePrincipled", Color=(0.4, 0.37, 0.46, 1.0),
               Anisotropy=0.3, Emission_Color=(0.42, 0.3, 0.6, 1.0))
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    x, y, z = xyz(nt, geo.outputs["Position"])
    H = HAZE_HEIGHT

    def ramp(value, a, b, c, d):
        m = node(nt, "ShaderNodeMapRange", From_Min=a, From_Max=b, To_Min=c, To_Max=d)
        nt.links.new(value, m.inputs["Value"])
        return m.outputs["Result"]

    ground = ramp(z, 0.0, 0.5 * H, 1.4, 1.0)                    # thicker at street level
    noise = node(nt, "ShaderNodeTexNoise", Scale=0.015, Detail=3.0)
    nt.links.new(geo.outputs["Position"], noise.inputs["Vector"])
    # clear air above the smog: a crisp flat top line, or lumpy with SMOG_TOP_LUMPS
    lumpy = mnode(nt, "ADD", z, mnode(nt, "MULTIPLY", mnode(nt, "SUBTRACT", noise.outputs["Fac"], 0.5),
                                      SMOG_TOP_LUMPS * H))
    top_fade = ramp(lumpy, (0.8 - 0.35 * SMOG_TOP_LUMPS) * H, H, 1.0, 0.0)
    clumps = ramp(noise.outputs["Fac"], 0.3, 0.7, 0.4, 1.6)     # big drifting smog clumps

    # t = distance from the centre / city edge radius in that direction (same formula
    # as edge_radius() below): t < 1 over the slums, t > 1 over the desert
    r = mnode(nt, "SQRT", mnode(nt, "ADD", mnode(nt, "MULTIPLY", x, x), mnode(nt, "MULTIPLY", y, y)))
    angle = mnode(nt, "ARCTAN2", y, x)
    wobble = 1.0
    for k, a, p in EDGE_WAVES:
        wave = mnode(nt, "MULTIPLY", mnode(nt, "SINE", mnode(nt, "ADD", mnode(nt, "MULTIPLY", angle, k), p)), a)
        wobble = mnode(nt, "ADD", wobble, wave)
    t = mnode(nt, "DIVIDE", r, mnode(nt, "MULTIPLY", wobble, city_r))
    t = mnode(nt, "ADD", t, mnode(nt, "MULTIPLY", mnode(nt, "SUBTRACT", noise.outputs["Fac"], 0.5), 0.2))
    thin = ramp(t, 0.88, 1.15, 1.0, SMOG_SPILL)                  # thins out where the slums end
    gone = ramp(t, 1.2, 1.7, 1.0, 0.0)                          # clear air over the desert
    edge_fade = mnode(nt, "MULTIPLY", thin, gone)

    shape = mnode(nt, "MULTIPLY", mnode(nt, "MULTIPLY", top_fade, edge_fade), clumps)
    nt.links.new(mnode(nt, "MULTIPLY", mnode(nt, "MULTIPLY", shape, ground), HAZE_DENSITY),
                 vol.inputs["Density"])
    low = ramp(z, 0.0, H, 1.0, 0.0)
    glow = mnode(nt, "MULTIPLY", mnode(nt, "MULTIPLY", mnode(nt, "POWER", low, 1.5), shape), HAZE_GLOW)
    nt.links.new(glow, vol.inputs["Emission Strength"])
    return mat


def cloud_deck_material():
    """A thick, puffy cloud deck over the slums: flat-ish dark base, lumpy sunlit top,
    a few holes, fading out where the slums end (same outline as the smog)."""
    mat, nt, out = new_material("Cloud_Deck")
    vol = node(nt, "ShaderNodeVolumePrincipled", Color=(*CLOUD_COLOR, 1.0), Anisotropy=0.4)
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    x, y, z = xyz(nt, pos)

    def ramp(value, a, b, c, d):
        m = node(nt, "ShaderNodeMapRange", From_Min=a, From_Max=b, To_Min=c, To_Max=d)
        nt.links.new(value, m.inputs["Value"])
        return m.outputs["Result"]

    big = node(nt, "ShaderNodeTexNoise", Scale=0.012, Detail=6.0, Roughness=0.6)    # cloud masses
    nt.links.new(pos, big.inputs["Vector"])
    fine = node(nt, "ShaderNodeTexNoise", Scale=0.07, Detail=8.0, Roughness=0.65)   # fluffy detail
    nt.links.new(pos, fine.inputs["Vector"])
    lo = 0.62 - 0.3 * CLOUD_COVER_DECK
    puffs = ramp(big.outputs["Fac"], lo, lo + 0.1, 0.0, 1.0)
    fluff = ramp(fine.outputs["Fac"], 0.3, 0.7, 0.15, 1.6)
    base = ramp(mnode(nt, "ADD", z, mnode(nt, "MULTIPLY", mnode(nt, "SUBTRACT", fine.outputs["Fac"], 0.5), 8.0)),
                CLOUD_BASE, CLOUD_BASE + 8, 0.0, 1.0)            # fairly flat underside
    lumps = mnode(nt, "ADD", z, mnode(nt, "MULTIPLY", mnode(nt, "SUBTRACT", big.outputs["Fac"], 0.5), 60.0))
    top = ramp(lumps, CLOUD_TOP - 25, CLOUD_TOP, 1.0, 0.0)      # billowing top

    # follow the city outline: t < 1 over the slums, gone a little past the edge
    r = mnode(nt, "SQRT", mnode(nt, "ADD", mnode(nt, "MULTIPLY", x, x), mnode(nt, "MULTIPLY", y, y)))
    angle = mnode(nt, "ARCTAN2", y, x)
    wobble = 1.0
    for k, a, p in EDGE_WAVES:
        wave = mnode(nt, "MULTIPLY", mnode(nt, "SINE", mnode(nt, "ADD", mnode(nt, "MULTIPLY", angle, k), p)), a)
        wobble = mnode(nt, "ADD", wobble, wave)
    t = mnode(nt, "DIVIDE", r, mnode(nt, "MULTIPLY", wobble, city_r))
    t = mnode(nt, "ADD", t, mnode(nt, "MULTIPLY", mnode(nt, "SUBTRACT", big.outputs["Fac"], 0.5), 0.3))
    edge = ramp(t, 0.95, 1.15, 1.0, 0.0)

    shape = mnode(nt, "MULTIPLY", mnode(nt, "MULTIPLY", puffs, fluff), mnode(nt, "MULTIPLY", base, top))
    nt.links.new(mnode(nt, "MULTIPLY", mnode(nt, "MULTIPLY", shape, edge), CLOUD_DENSITY), vol.inputs["Density"])
    return mat


def smoke_material():
    """Black smoke for chimney plumes: thick in the middle of each puff, ragged
    and wispy at the edges (a noisy ball in the puff's own coordinates)."""
    mat, nt, out = new_material("Black_Smoke")
    vol = node(nt, "ShaderNodeVolumePrincipled", Color=(0.05, 0.045, 0.04, 1.0),
               Absorption_Color=(0.0, 0.0, 0.0, 1.0))
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    tc = nt.nodes.new("ShaderNodeTexCoord")
    obj = tc.outputs["Object"]
    noise = node(nt, "ShaderNodeTexNoise", Scale=3.0, Detail=8.0, Roughness=0.7, Distortion=0.6)
    nt.links.new(obj, noise.inputs["Vector"])
    dist = nt.nodes.new("ShaderNodeVectorMath")
    dist.operation = "LENGTH"
    nt.links.new(obj, dist.inputs[0])
    # unit sphere has radius 0.5: noise pushes the edge in and out
    edge = mnode(nt, "ADD", dist.outputs["Value"], mnode(nt, "MULTIPLY", mnode(nt, "SUBTRACT",
                                                                              noise.outputs["Fac"], 0.5), 0.7))
    ball = node(nt, "ShaderNodeMapRange", From_Min=0.0, From_Max=0.48, To_Min=1.0, To_Max=0.0)
    nt.links.new(edge, ball.inputs["Value"])
    wisp = mnode(nt, "POWER", ball.outputs["Result"], 2.0)          # soft, wispy edges
    nt.links.new(mnode(nt, "MULTIPLY", wisp, 0.4), vol.inputs["Density"])
    return mat


# =============================================================================
# BUILD
# =============================================================================
clear_scene()
scene = bpy.context.scene

SLUMS = make_collection("Slums")
TOWERS = make_collection("Towers")
NEON = make_collection("Neon")
HAZE = make_collection("Haze")
CAMS = make_collection("Cameras")

CUBE = make_mesh("unit_cube", lambda bm: bmesh.ops.create_cube(bm, size=1.0))
CYL = make_mesh("unit_cylinder", lambda bm: bmesh.ops.create_cone(
    bm, cap_ends=True, segments=24, radius1=0.5, radius2=0.5, depth=1.0))
SPHERE = make_mesh("unit_sphere", lambda bm: bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.5))

# ---- materials ----
SLUM_MATS = [
    facade_material("Concrete_Gray", (0.03, 0.03, 0.03), (0.12, 0.115, 0.11), col_w=1.8, lit_ratio=0.3),
    facade_material("Concrete_Brown", (0.035, 0.022, 0.014), (0.13, 0.09, 0.06), col_w=2.2,
                    win=(0.25, 0.75, 0.35, 0.8), lit_ratio=0.35),
    facade_material("Rusty_Metal", (0.03, 0.012, 0.006), (0.2, 0.08, 0.03), metallic=0.6, rough=0.7,
                    col_w=1.5, win=(0.3, 0.7, 0.45, 0.75), lit_ratio=0.25),
    facade_material("Grime_Dark", (0.012, 0.012, 0.014), (0.06, 0.055, 0.05), col_w=2.0, lit_ratio=0.4,
                    palette=[(1.0, 0.5, 0.2), (0.9, 0.85, 0.7), (0.5, 0.9, 0.85)]),
]
RUST = facade_material("Rust", (0.03, 0.012, 0.006), (0.22, 0.09, 0.03), metallic=0.7, rough=0.65, windows=False)
CABLE = facade_material("Cable", (0.005, 0.005, 0.005), (0.02, 0.02, 0.02), rough=0.5, windows=False)
SIGN_BACK = facade_material("Sign_Board", (0.006, 0.006, 0.008), (0.02, 0.02, 0.025), metallic=0.5,
                            rough=0.4, windows=False)
PLINTH = facade_material("Elite_Wall", (0.04, 0.045, 0.06), (0.1, 0.11, 0.14), metallic=0.4, rough=0.35,
                         windows=False)
VILLA = facade_material("Villa", (0.5, 0.5, 0.52), (0.8, 0.8, 0.82), rough=0.3, col_w=2.5,
                        win=(0.1, 0.9, 0.2, 0.9), lit_ratio=0.7, win_strength=2.5)
ASPHALT = wet_material("Wet_Asphalt", (0.012, 0.012, 0.016))
PAVEMENT = wet_material("Wet_Pavement", (0.03, 0.03, 0.035))

# tidier flat-roof buildings: brick, light concrete and tan office facades (like old downtown)
FLAT_MATS = [
    facade_material("Brick", (0.07, 0.025, 0.015), (0.19, 0.075, 0.045), col_w=1.6,
                    win=(0.25, 0.75, 0.35, 0.8), lit_ratio=0.4),
    facade_material("Concrete_Light", (0.09, 0.09, 0.09), (0.22, 0.21, 0.2), col_w=2.0,
                    win=(0.15, 0.85, 0.3, 0.85), lit_ratio=0.45),
    facade_material("Office_Tan", (0.1, 0.075, 0.05), (0.26, 0.19, 0.12), col_w=2.4,
                    win=(0.1, 0.9, 0.25, 0.85), lit_ratio=0.5),
]
ROOF_CONCRETE = facade_material("Roof_Concrete", (0.04, 0.04, 0.042), (0.12, 0.12, 0.12), windows=False)
METAL_GRAY = facade_material("Metal_Gray", (0.05, 0.05, 0.055), (0.18, 0.18, 0.19), metallic=0.8,
                             rough=0.45, windows=False)
TIN = corrugated_material("Corrugated_Tin")

# luxury towers: sky-blue glass curtain walls, lit offices, gold or ice trim lines
TOWER_MATS = [
    facade_material(f"Tower_Sky_{label}", (0.04, 0.12, 0.3), (0.1, 0.26, 0.55), metallic=0.9, rough=0.14,
                    floor_h=TOWER_FLOOR_H, col_w=2.2, win=(0.06, 0.94, 0.12, 0.94), lit_ratio=0.22,
                    win_strength=1.6, palette=COOL_WINDOWS, glass=(0.2, 0.5, 1.0), sky_glow=1.0,
                    band=trim, band_every=6)
    for label, trim in (("Gold", GOLD), ("Ice", ICE))
]
TRIM_MATS = [emission_material("Trim_Gold", GOLD, 10.0), emission_material("Trim_Ice", ICE, 10.0)]

NEON_MATS = {k: emission_material(f"Neon_{k}", c, 14.0) for k, c in NEON_COLORS.items()}
HOLO_MATS = {k: emission_material(f"Holo_{k}", c, 5.0, pattern=True, transparent=0.25)
             for k, c in NEON_COLORS.items()}
BULB = emission_material("Bulb_Yellow", (1.0, 0.7, 0.25), 12.0)
SHACK_LIGHT = emission_material("Shack_Window", (1.0, 0.55, 0.22), 5.0)
FIRE = emission_material("Fire", (1.0, 0.25, 0.04), 30.0)
SMOKE = smoke_material()
BEACON = emission_material("Beacon_Red", (1.0, 0.02, 0.01), 40.0)

# ---- city outline: a wobbly, organic blob instead of a square tile ----
block_size = BLOCK_LOTS * LOT_SIZE + (BLOCK_LOTS - 1) * ALLEY_WIDTH
block_pitch = block_size + STREET_WIDTH
lot_area = (block_pitch / BLOCK_LOTS) ** 2                     # ground per lot incl. streets
city_r = math.sqrt(SLUM_BUILDING_COUNT * lot_area / math.pi)   # average city radius
half = city_r                                                  # used to place the cameras
_edge_rng = random.Random(SEED + 1)
EDGE_WAVES = [(k, a * EDGE_ROUGHNESS, _edge_rng.uniform(0, math.tau))   # (lobes, size, phase)
              for k, a in ((2, 0.13), (3, 0.09), (5, 0.06), (9, 0.03))]
EDGE_MAX = 1 + sum(a for _, a, _ in EDGE_WAVES)


def edge_radius(angle):
    """Distance from the centre to where the slums end, in a given direction."""
    return city_r * (1 + sum(a * math.sin(k * angle + p) for k, a, p in EDGE_WAVES))


def edge_t(x, y):
    """0 at the centre, 1 at the city edge, >1 out in the desert."""
    return math.hypot(x, y) / edge_radius(math.atan2(y, x))


def smoothstep(a, b, v):
    v = max(0.0, min(1.0, (v - a) / (b - a)))
    return v * v * (3 - 2 * v)


# ---- desert highways: they run straight out from the centre, through the wall gates ----
_road_rng = random.Random(SEED + 2)
ROAD_ANGLES = []
while len(ROAD_ANGLES) < DESERT_ROADS:                      # spread out, never side by side
    a = _road_rng.uniform(0, math.tau)
    if all(abs((a - b + math.pi) % math.tau - math.pi) > 1.0 for b in ROAD_ANGLES):
        ROAD_ANGLES.append(a)


def road_distance(x, y):
    """Distance to the nearest desert highway (they run straight out from the centre)."""
    best = 1e9
    for a in ROAD_ANGLES:
        ca, sa = math.cos(a), math.sin(a)
        if x * ca + y * sa > 0:
            best = min(best, abs(-sa * x + ca * y))
    return best


def angle_gap(a, b):
    """Smallest signed difference between two angles."""
    return (a - b + math.pi) % math.tau - math.pi


def wall_radius(angle):
    """Distance from the centre to the city wall. It follows the slum outline, and runs
    square across each highway so the gatehouses face straight down the road."""
    r = edge_radius(angle) * WALL_MARGIN + WALL_GAP
    for ra in ROAD_ANGLES:
        straight = 1 - smoothstep(30, 90, abs(angle_gap(angle, ra)) * r)
        r += (edge_radius(ra) * WALL_MARGIN + WALL_GAP - r) * straight
    return r


# ---- city grid: blocks of BLOCK_LOTS x BLOCK_LOTS lots, big enough for the widest lobe ----
blocks = math.ceil(2 * city_r * EDGE_MAX / block_pitch) + 1
grid_half = blocks * block_pitch / 2


def block_start(b):
    """Left/bottom edge of block number b."""
    return -grid_half + STREET_WIDTH / 2 + b * block_pitch


def lot_center(b, l):
    return block_start(b) + l * (LOT_SIZE + ALLEY_WIDTH) + LOT_SIZE / 2


# x of every narrow north-south alley; the street camera stands in the one nearest x=0
alleys = [block_start(b) + LOT_SIZE + ALLEY_WIDTH / 2 + k * (LOT_SIZE + ALLEY_WIDTH)
          for b in range(blocks) for k in range(BLOCK_LOTS - 1)]
alley_x = min(alleys, key=abs)
street_cam = Vector((alley_x, -(CLUSTER_RADIUS + 100), 1.7))


def light_chance(p):
    return LIGHT_CHANCE_NEAR if (Vector(p) - street_cam).length < 130 else LIGHT_CHANCE_FAR


# The four directions a wall can face
SIDES = [Vector((1, 0, 0)), Vector((-1, 0, 0)), Vector((0, 1, 0)), Vector((0, -1, 0))]


def face_frame(b, n):
    """For building b and wall normal n: point on the wall at z=0, wall tangent,
    half wall length. Objects use local X = wall normal, local Y = along wall."""
    depth = b["w"] / 2 if n.x else b["d"] / 2
    half_len = b["d"] / 2 if n.x else b["w"] / 2
    base = Vector((b["x"], b["y"], 0)) + n * depth
    return base, Vector((-n.y, n.x, 0)), half_len


def face_rot(n):
    return (0.0, 0.0, math.atan2(n.y, n.x))


# =============================================================================
# LOWER LAYER - THE SLUMS
# =============================================================================
def slum_building(cx, cy, max_w, max_d):
    """One rundown building: main block, stacked boxes, wall add-ons, roof clutter."""
    w, d = max_w * U(0.75, 1.0), max_d * U(0.75, 1.0)
    x = cx + U(-1, 1) * (max_w - w) / 2
    y = cy + U(-1, 1) * (max_d - d) / 2
    h = random.randint(*SLUM_FLOORS) * SLUM_FLOOR_H
    add("Slum", CUBE, SLUMS, (x, y, h / 2), (w, d, h), random.choice(SLUM_MATS))
    b = {"x": x, "y": y, "w": w, "d": d, "h": h}

    # extra boxes stacked on the roof, each smaller and off-centre (setbacks)
    tx, ty, tw, td, tz = x, y, w, d, h
    for _ in range(random.randint(0, 3)):
        nw, nd = tw * U(0.4, 0.85), td * U(0.4, 0.85)
        tx += U(-1, 1) * (tw - nw) / 2
        ty += U(-1, 1) * (td - nd) / 2
        nh = random.randint(1, 3) * SLUM_FLOOR_H
        add("Slum_Stack", CUBE, SLUMS, (tx, ty, tz + nh / 2), (nw, nd, nh), random.choice(SLUM_MATS))
        tw, td, tz = nw, nd, tz + nh

    # shanty add-ons bolted to the walls, sticking out over the alley
    for _ in range(random.randint(0, 2)):
        n = random.choice(SIDES)
        base, t, half_len = face_frame(b, n)
        out, ew, eh = U(0.5, 1.0), U(2, 5), U(2, 6)
        if h - eh < 5:
            continue
        z = U(4, h - eh) + eh / 2
        loc = base + n * (out / 2) + t * U(-half_len, half_len) + Vector((0, 0, z))
        add("Slum_Addon", CUBE, SLUMS, loc, (out, ew, eh), random.choice(SLUM_MATS), face_rot(n))

    # rooftop clutter on the main roof: water tanks, AC boxes, pipes; antenna on top stack
    def roof_spot():
        return x + U(-0.4, 0.4) * w, y + U(-0.4, 0.4) * d

    for _ in range(random.randint(0, 2)):                              # water tank on a stand
        rx, ry = roof_spot()
        r, th = U(1.6, 3.0), U(1.5, 3.0)
        add("Stand", CUBE, SLUMS, (rx, ry, h + 0.5), (r * 0.8, r * 0.8, 1.0), RUST)
        add("WaterTank", CYL, SLUMS, (rx, ry, h + 1 + th / 2), (r, r, th), RUST)
    for _ in range(random.randint(0, 3)):                              # AC units / junk boxes
        rx, ry = roof_spot()
        s = U(0.8, 1.8)
        add("Junk", CUBE, SLUMS, (rx, ry, h + s / 2), (s, s * U(0.6, 1.4), s * 0.7), RUST)
    for _ in range(random.randint(0, 2)):                              # pipes lying across roof
        rx, ry = roof_spot()
        along_x = random.random() < 0.5
        length = (w if along_x else d) * U(0.5, 1.0)
        rot = (0, math.pi / 2, 0) if along_x else (math.pi / 2, 0, 0)
        add("Pipe", CYL, SLUMS, (rx, ry, h + 0.4), (0.35, 0.35, length), RUST, rot)
    if random.random() < 0.6:                                           # antenna mast
        ah = U(3, 12)
        add("Antenna", CYL, SLUMS, (tx, ty, tz + ah / 2), (0.12, 0.12, ah), RUST)
    return b


def parapet(x, y, w, d, z, mat, t=0.3, ph=1.0):
    """Low wall around the edge of a flat roof at height z."""
    for sy in (-1, 1):
        add("Parapet", CUBE, SLUMS, (x, y + sy * (d - t) / 2, z + ph / 2), (w, t, ph), mat)
    for sx in (-1, 1):
        add("Parapet", CUBE, SLUMS, (x + sx * (w - t) / 2, y, z + ph / 2), (t, d - 2 * t, ph), mat)


def flat_roof_building(cx, cy, max_w, max_d):
    """Tidier old building: clean box, parapet, stair hut and AC units on a flat
    roof, sometimes one setback storey on top."""
    w, d = max_w * U(0.85, 1.0), max_d * U(0.85, 1.0)
    x = cx + U(-1, 1) * (max_w - w) / 2
    y = cy + U(-1, 1) * (max_d - d) / 2
    h = random.randint(*SLUM_FLOORS) * SLUM_FLOOR_H
    mat = random.choice(FLAT_MATS)
    add("FlatRoof", CUBE, SLUMS, (x, y, h / 2), (w, d, h), mat)
    parapet(x, y, w, d, h, mat)
    b = {"x": x, "y": y, "w": w, "d": d, "h": h}

    tx, ty, tw, td, tz = x, y, w, d, h
    if random.random() < 0.35:                                         # setback storeys
        tw, td = w * U(0.55, 0.8), d * U(0.55, 0.8)
        tx += U(-1, 1) * (w - tw) / 2
        ty += U(-1, 1) * (d - td) / 2
        sh = random.randint(2, 4) * SLUM_FLOOR_H
        add("FlatRoof_Setback", CUBE, SLUMS, (tx, ty, tz + sh / 2), (tw, td, sh), mat)
        tz += sh
        parapet(tx, ty, tw, td, tz, mat)

    hw, hd = min(U(2.5, 4), tw * 0.4), min(U(2.5, 4), td * 0.4)        # stair / lift hut
    hx = tx + U(-1, 1) * (tw - hw) / 2 * 0.7
    hy = ty + U(-1, 1) * (td - hd) / 2 * 0.7
    add("StairHut", CUBE, SLUMS, (hx, hy, tz + 1.5), (hw, hd, 3.0), ROOF_CONCRETE)
    for _ in range(random.randint(1, 4)):                              # AC units
        s = U(0.8, 1.4)
        add("AC_Unit", CUBE, SLUMS, (tx + U(-0.35, 0.35) * tw, ty + U(-0.35, 0.35) * td, tz + s * 0.35),
            (s, s * 0.8, s * 0.7), METAL_GRAY)
    if random.random() < 0.3:                                          # rooftop water tank
        r = U(1.8, 2.8)
        rx, ry = tx + U(-0.3, 0.3) * tw, ty + U(-0.3, 0.3) * td
        add("WaterTank", CYL, SLUMS, (rx, ry, tz + 1.6), (r, r, 2.4), RUST)
    return b


def shanty_cluster(cx, cy, lot_w, lot_d):
    """Classic slum lot: a tight grid of small shacks stacked 1-4 high, each
    topped with a tilted corrugated-tin roof, some with a glowing window."""
    nx, ny = max(1, round(lot_w / 3.6)), max(1, round(lot_d / 3.6))
    cw, cd = lot_w / nx, lot_d / ny
    for i in range(nx):
        for j in range(ny):
            if random.random() < 0.12:                                 # a gap = tiny courtyard
                continue
            sx = cx - lot_w / 2 + (i + 0.5) * cw
            sy = cy - lot_d / 2 + (j + 0.5) * cd
            z = 0.0
            for _ in range(random.choice((1, 1, 2, 2, 3, 4))):
                sw, sd, sh = cw * U(0.75, 1.0), cd * U(0.75, 1.0), U(2.3, 3.0)
                px, py = sx + U(-0.3, 0.3), sy + U(-0.3, 0.3)          # wobbly stacking
                add("Shack", CUBE, SLUMS, (px, py, z + sh / 2), (sw, sd, sh), TIN)
                shack = {"x": px, "y": py, "w": sw, "d": sd, "h": sh}
                if random.random() < 0.6:                              # small lit window
                    n = random.choice(SIDES)
                    base, t, half_len = face_frame(shack, n)
                    loc = base + n * 0.03 + t * U(-0.4, 0.4) * half_len + Vector((0, 0, z + sh * 0.55))
                    add("Shack_Window", CUBE, SLUMS, loc, (0.05, U(0.5, 0.9), U(0.4, 0.6)), SHACK_LIGHT, face_rot(n))
                    if random.random() < light_chance(loc) * 0.3:
                        add_light("Shack_Light", SLUMS, loc + n * 0.6, (1.0, 0.6, 0.3), U(15, 40))
                z += sh
            tilt = U(0.06, 0.18) * random.choice((-1, 1))              # lean-to tin roof
            rot = (tilt, 0, 0) if random.random() < 0.5 else (0, tilt, 0)
            add("Tin_Roof", CUBE, SLUMS, (sx, sy, z + 0.25), (cw * 1.02, cd * 1.02, 0.1), TIN, rot)
            shack_roofs.append(Vector((sx, sy, z)))
            if random.random() < 0.12:                                 # bare bulb on the roof edge
                bl = Vector((sx + cw * 0.45, sy, z + 0.6))
                add("Bulb", SPHERE, SLUMS, bl, (0.22, 0.22, 0.22), BULB)
                if random.random() < light_chance(bl) * 0.3:
                    add_light("Bulb_Light", SLUMS, bl, (1.0, 0.65, 0.25), U(15, 40))
            if random.random() < 0.15:                                 # junk on top
                add("Barrel", CYL, SLUMS, (sx + U(-0.5, 0.5), sy + U(-0.5, 0.5), z + 0.8), (0.7, 0.7, 0.9), RUST)


def neon_board(loc, n, width, height, color, depth=0.2):
    """Dark sign board with a glowing neon outline and rows of glyph-like tubes
    (reads as unreadable neon lettering). Board faces direction n."""
    rot = face_rot(n)
    t = Vector((-n.y, n.x, 0))
    mat = NEON_MATS[color]
    add("Sign_Board", CUBE, NEON, loc, (depth, width, height), SIGN_BACK, rot)
    add("Neon_Outline", CUBE, NEON, loc, (depth * 0.5, width + 0.14, height + 0.14), mat, rot)
    if height > width:                                    # vertical sign: stacked short bars
        rows = max(1, int(height / 0.45))
        for r in range(rows):
            length = width * U(0.3, 0.8)
            off = t * U(-1, 1) * (width - length) * 0.4
            z = -height / 2 + (r + 0.5) * height / rows
            add("Neon_Tube", CUBE, NEON, loc + off + Vector((0, 0, z)), (depth + 0.06, length, 0.09), mat, rot)
    else:                                                 # horizontal sign: side-by-side "letters"
        cols = max(1, int(width / 0.45))
        for c in range(cols):
            length = height * U(0.3, 0.8)
            off = t * (-width / 2 + (c + 0.5) * width / cols)
            z = U(-1, 1) * (height - length) * 0.4
            add("Neon_Tube", CUBE, NEON, loc + off + Vector((0, 0, z)), (depth + 0.06, 0.09, length), mat, rot)


def neon_sign(b):
    """A sign on a random wall: flat, a blade hanging over the alley, or a holo ad."""
    n = random.choice(SIDES)
    base, t, half_len = face_frame(b, n)
    color = random.choice(list(NEON_COLORS))
    along = t * U(-half_len + 0.5, half_len - 0.5)
    kind = random.random()
    if kind < 0.4:                                        # flat sign on the wall
        sw, sh = (U(0.6, 1.1), U(2, 6)) if random.random() < 0.5 else (U(2, 5), U(0.7, 1.5))
        z = U(3.5 + sh / 2, max(3.6 + sh / 2, min(b["h"], 18) - sh / 2))
        loc = base + n * 0.12 + along + Vector((0, 0, z))
        neon_board(loc, n, sw, sh, color)
    elif kind < 0.85:                                     # blade sign hanging over the alley
        out, sh = U(1.0, 1.8), U(2, 5)
        z = U(3.5 + sh / 2, max(3.6 + sh / 2, min(b["h"], 18) - sh / 2))
        loc = base + n * (out / 2 + 0.1) + along + Vector((0, 0, z))
        neon_board(loc, t, out, sh, color)                # board faces along the alley
    else:                                                 # holographic ad panel
        if b["h"] < 18 or half_len < 3:
            return
        pw = U(4, min(10, 2 * half_len))
        ph = pw * U(0.5, 0.8)
        z = U(10, max(10.1, b["h"] - ph / 2))
        loc = base + n * 0.6 + along * 0.3 + Vector((0, 0, z))
        add("Holo_Ad", CUBE, NEON, loc, (0.05, pw, ph), HOLO_MATS[color], face_rot(n))
    # a real light in front of the sign so it spills onto walls, puddles and smog
    if random.random() < light_chance(loc):
        add_light("Neon_Light", NEON, loc + n * 1.2, NEON_COLORS[color], U(150, 600), radius=0.5)


def street_details(b):
    """Dim yellow bulbs and cables strung across the alleys."""
    if random.random() < 0.5:
        n = random.choice(SIDES)
        base, t, half_len = face_frame(b, n)
        loc = base + n * 0.3 + t * U(-half_len, half_len) + Vector((0, 0, U(2.6, 3.4)))
        add("Bulb", SPHERE, SLUMS, loc, (0.25, 0.25, 0.25), BULB)
        if random.random() < light_chance(loc) * 0.6:
            add_light("Bulb_Light", SLUMS, loc + n * 0.3, (1.0, 0.65, 0.25), U(15, 40))
    for _ in range(random.randint(0, 3)):
        n = random.choice(SIDES)
        base, t, half_len = face_frame(b, n)
        length = ALLEY_WIDTH + 3
        z = U(5, min(b["h"], 22))
        loc = base + n * (length / 2) + t * U(-half_len, half_len) + Vector((0, 0, z))
        add("Cable", CYL, SLUMS, loc, (0.07, 0.07, length), CABLE, (0, math.pi / 2, math.atan2(n.y, n.x)))


def fire_barrel(x, y):
    """Burning waste: rusty barrel, glowing embers, orange light."""
    add("Barrel", CYL, SLUMS, (x, y, 0.55), (0.9, 0.9, 1.1), RUST)
    add("Fire", SPHERE, SLUMS, (x, y, 1.15), (0.75, 0.75, 0.35), FIRE)
    add_light("Fire_Light", SLUMS, (x, y, 1.9), (1.0, 0.3, 0.05), U(400, 900), radius=0.6, shadow=True)


def factory(x, y, size):
    """Old factory hall with a tall chimney pouring a plume of black smoke that
    drifts east on the wind and rises out through the top of the smog."""
    hh = U(8, 14)
    add("Factory", CUBE, SLUMS, (x, y, hh / 2), (size, size * U(0.7, 1.0), hh), random.choice(SLUM_MATS))
    for _ in range(random.randint(1, 3)):                          # vents / tanks on the roof
        add("Factory_Tank", CYL, SLUMS, (x + U(-0.3, 0.3) * size, y + U(-0.3, 0.3) * size, hh + 2),
            (3, 3, 4), RUST)
    cx, cy = x + size * 0.3, y - size * 0.25
    ch = U(45, 65)                                                 # sticks up out of the smog
    add("Chimney", CYL, SLUMS, (cx, cy, ch / 2), (3.2, 3.2, ch), RUST)
    add("Chimney_Band", CYL, SLUMS, (cx, cy, ch - 3), (3.6, 3.6, 1.2), BEACON)
    z, drift, r = ch + 2, 0.0, 4.0
    while z < HAZE_HEIGHT + 70:                                    # puffs grow and drift downwind
        wobble, spin = U(-2, 2), U(0, math.tau)                    # drawn even when off: same layout
        if CHIMNEY_SMOKE:
            add("Smoke", SPHERE, HAZE, (cx + drift, cy + wobble, z), (r * 2, r * 2, r * 1.6), SMOKE,
                (0, 0, spin))
        z += r * 0.5                                               # overlapping = one plume
        drift += r * 0.35
        r *= 1.12


def rubble(x, y, size):
    """An empty lot: a few broken slabs and rusty junk lying around."""
    for _ in range(random.randint(1, 4)):
        s = U(0.8, 2.5)
        mat = random.choice((ROOF_CONCRETE, RUST, METAL_GRAY))
        add("Rubble", CUBE, SLUMS, (x + U(-0.4, 0.4) * size, y + U(-0.4, 0.4) * size, s * 0.2),
            (s, s * U(0.5, 1.5), s * U(0.2, 0.6)), mat, (U(-0.2, 0.2), U(-0.2, 0.2), U(0, math.pi)))


buildings = []
shack_roofs = []                                          # remembered for the camera views
base_floors = SLUM_FLOORS
stacks = 0
for bi in range(blocks):
    for bj in range(blocks):
        bx, by = block_start(bi) + block_size / 2, block_start(bj) + block_size / 2
        if math.hypot(bx, by) > CLUSTER_RADIUS + 10 and edge_t(bx, by) < 0.9:
            add("Pavement", CUBE, SLUMS, (bx, by, 0.1), (block_size + 3, block_size + 3, 0.2), PAVEMENT)
        # whole shanty district, or a normal block with a few shack lots mixed in
        shanty_chance = 0.9 if random.random() < SHANTY_SHARE else SHANTY_SCATTER
        for li in range(BLOCK_LOTS):
            for lj in range(BLOCK_LOTS):
                cx, cy = lot_center(bi, li), lot_center(bj, lj)
                if math.hypot(cx, cy) < CLUSTER_RADIUS + 18:     # elite plaza, no slums here
                    continue
                # the edge of town frays: past ~75% of the way out, lots get emptier,
                # lower and more often tin shacks, until the desert takes over
                t = edge_t(cx, cy) + U(-0.05, 0.05)
                if t > 1.0:
                    continue
                fringe = smoothstep(0.72, 1.0, t)
                if random.random() < fringe * 0.55:
                    if random.random() < 0.5:
                        rubble(cx, cy, LOT_SIZE)
                    continue
                if stacks < SMOKESTACKS and fringe < 0.4 and random.random() < 0.02:
                    factory(cx, cy, LOT_SIZE)
                    stacks += 1
                    continue
                lo, hi = base_floors
                SLUM_FLOORS = (lo, max(lo, round(hi - (hi - lo) * fringe * 0.9)))
                if random.random() < 0.3:                         # split lot into 2 cramped buildings
                    sub = (LOT_SIZE - 1.2) / 2
                    off = (sub + 1.2) / 2
                    if random.random() < 0.5:
                        lots = [(cx - off, cy, sub, LOT_SIZE), (cx + off, cy, sub, LOT_SIZE)]
                    else:
                        lots = [(cx, cy - off, LOT_SIZE, sub), (cx, cy + off, LOT_SIZE, sub)]
                else:
                    lots = [(cx, cy, LOT_SIZE, LOT_SIZE)]
                for lx, ly, lw, ld in lots:                       # pick a building type per lot
                    if random.random() < max(shanty_chance, fringe * 0.85):
                        shanty_cluster(lx, ly, lw, ld)              # too low for big neon signs
                    elif random.random() < FLAT_ROOF_SHARE:
                        buildings.append(flat_roof_building(lx, ly, lw, ld))
                    else:
                        buildings.append(slum_building(lx, ly, lw, ld))
SLUM_FLOORS = base_floors

# squatter shacks spilling out past the edge of town onto the bare ground
for _ in range(int(city_r * 0.12)):
    a = random.random() * math.tau
    spill = U(0.0, 1.0)
    if CITY_WALL:                                         # shut out: huddled against the outside
        r = wall_radius(a) + 22 + spill ** 1.5 * 70
        for ra in ROAD_ANGLES:                            # ...but never blocking a highway
            if abs(angle_gap(a, ra)) * r < 26:
                a = ra + math.copysign(26 / r, angle_gap(a, ra))
    else:
        r = edge_radius(a) * (1 + spill * 0.1)
    shanty_cluster(r * math.cos(a), r * math.sin(a), U(4, 9), U(4, 9))

for b in buildings:
    for _ in range(int(SIGNS_PER_BUILDING + random.random())):
        neon_sign(b)
    street_details(b)

# fires in random alleys, plus two right in front of the street camera
fires = 0
while fires < FIRE_COUNT:
    x, y = random.choice(alleys), U(-grid_half + 5, grid_half - 5)
    if math.hypot(x, y) > CLUSTER_RADIUS + 20 and edge_t(x, y) < 0.85:
        fire_barrel(x, y)
        fires += 1
fire_barrel(alley_x + 1.3, street_cam.y + 14)
fire_barrel(alley_x - 1.2, street_cam.y + 38)


# =============================================================================
# UPPER LAYER - THE ELITE TOWERS
# =============================================================================
towers = []
tries = 0
while len(towers) < TOWER_COUNT and tries < 5000:          # scatter towers without overlap
    tries += 1
    r, a = CLUSTER_RADIUS * math.sqrt(random.random()), random.random() * math.tau
    p = Vector((r * math.cos(a), r * math.sin(a), 0))
    w = U(22, 36)
    if all((p - t["p"]).length > (w + t["w"]) / 2 + 14 for t in towers):
        towers.append({"p": p, "w": w})

for k, t in enumerate(towers):
    h = max(random.randint(*TOWER_FLOORS) * TOWER_FLOOR_H, HAZE_HEIGHT + 120)   # always pierce the smog
    t["h"] = h
    style = k % 2                                           # alternate gold / ice trim
    mesh = CYL if random.random() < 0.3 else CUBE
    tiers = random.randint(1, 3)
    fracs = [U(0.5, 1.0) for _ in range(tiers)]
    tw, td, z = t["w"], t["w"] * U(0.8, 1.2), 0.0
    for f in fracs:                                          # setback tiers, each slimmer
        th = h * f / sum(fracs)
        add("Tower", mesh, TOWERS, (t["p"].x, t["p"].y, z + th / 2), (tw, td, th), TOWER_MATS[style])
        add("Tower_Crown", mesh, TOWERS, (t["p"].x, t["p"].y, z + th - 1.5), (tw + 0.6, td + 0.6, 1.2),
            TRIM_MATS[style])
        z += th
        tw, td = tw * U(0.65, 0.85), td * U(0.65, 0.85)
    spire = U(20, 60)                                        # spire with a red aircraft beacon
    add("Spire", CYL, TOWERS, (t["p"].x, t["p"].y, z + spire / 2), (1.2, 1.2, spire), PLINTH)
    add("Beacon", SPHERE, TOWERS, (t["p"].x, t["p"].y, z + spire), (2.5, 2.5, 2.5), BEACON)

# walled podium the towers stand on - the gate between the two worlds
pr = CLUSTER_RADIUS + 14
add("Elite_Wall", CYL, TOWERS, (0, 0, 8), (2 * pr, 2 * pr, 16), PLINTH)
add("Elite_Wall_Light", CYL, TOWERS, (0, 0, 15.5), (2 * pr + 1, 2 * pr + 1, 0.6), TRIM_MATS[1])

# sky bridges between the closest tower pairs, high above the smog
pairs = sorted(((a, b) for ai, a in enumerate(towers) for b in towers[ai + 1:]),
               key=lambda ab: (ab[0]["p"] - ab[1]["p"]).length)
for a, b in [ab for ab in pairs if (ab[0]["p"] - ab[1]["p"]).length < 130][:SKY_BRIDGES]:
    mid = (a["p"] + b["p"]) / 2
    vec = b["p"] - a["p"]
    z = U(HAZE_HEIGHT + 30, min(a["h"], b["h"]) * 0.6)
    rot = (0, 0, math.atan2(vec.y, vec.x))
    add("SkyBridge", CUBE, TOWERS, (mid.x, mid.y, z), (vec.length, 6, 4), TOWER_MATS[0], rot)
    add("SkyBridge_Light", CUBE, TOWERS, (mid.x, mid.y, z - 2.1), (vec.length, 6.4, 0.35), TRIM_MATS[0], rot)

# gated-community platforms: discs wrapped around towers with villas on top
platforms = []
for t in random.sample(towers, min(SKY_PLATFORMS, len(towers))):
    x, y = t["p"].x, t["p"].y
    z = U(HAZE_HEIGHT + 25, t["h"] * 0.5)
    R = t["w"] / 2 + U(14, 26)
    platforms.append({"x": x, "y": y, "z": z, "R": R})
    add("Platform", CYL, TOWERS, (x, y, z), (2 * R, 2 * R, 2.5), PLINTH)
    add("Platform_Rim", CYL, TOWERS, (x, y, z - 0.6), (2 * R + 0.8, 2 * R + 0.8, 0.5), TRIM_MATS[0])
    for _ in range(random.randint(4, 7)):
        a, rr = random.random() * math.tau, U(t["w"] / 2 + 6, R - 6)
        vw, vd, vh = U(5, 9), U(5, 9), U(3.5, 6)
        add("Villa", CUBE, TOWERS, (x + rr * math.cos(a), y + rr * math.sin(a), z + 1.25 + vh / 2),
            (vw, vd, vh), VILLA, (0, 0, a))


# =============================================================================
# THE DESERT - barren dunes and bare mountains around the city
# =============================================================================
def ridges(p, octaves):
    """Ridged noise in 0..1: sharp crests, like eroded rock ranges or dune tops."""
    total, amp, norm = 0.0, 1.0, 0.0
    for _ in range(octaves):
        total += (1 - abs(mnoise.noise(p))) ** 2 * amp
        norm += amp
        p, amp = p * 2.03, amp * 0.5
    return total / norm


def desert_height(x, y):
    """Ground height: flat under the city, rolling dunes just outside, rocky
    mountain ranges far away. Roads flatten a corridor through everything."""
    r = math.hypot(x, y)
    e = edge_radius(math.atan2(y, x))
    flat = e * WALL_MARGIN + WALL_GAP + 95 if CITY_WALL else e + 40
    near = smoothstep(flat, flat + 360, r)                  # flat city ground, then dunes
    if near <= 0:
        return 0.0
    far = smoothstep(e + 200, e + 2000, r)                  # bigger landforms further out
    road = smoothstep(8, max(45, r * 0.03), road_distance(x, y))
    p = Vector((x, y, 0.0))
    swell = mnoise.noise(p / 900) * 32 * far + mnoise.noise(p / 280 + Vector((0, 0, 5))) * 6 * road
    # dunes: long crests across the wind (from the west), gently warped
    warp = mnoise.noise(p / 600 + Vector((0, 0, 9))) * 1.6
    crest = (1 - abs(mnoise.noise(Vector((x / 170 + warp, y / 460, 1.7)))) ) ** 3
    dunes = crest * DUNE_HEIGHT * (0.45 + 0.55 * (mnoise.noise(p / 800 + Vector((0, 0, 3))) * 0.5 + 0.5))
    # bare mountain ranges on the horizon, in a few separate massifs
    hills = smoothstep(2200, 5000, r)
    mountains = 0.0
    if hills > 0:
        massif = smoothstep(-0.15, 0.35, mnoise.noise(p / 3500 + Vector((0, 0, 11))))
        rock = max(0.0, ridges(p / 1400 + Vector((0, 0, 21)), 5) - 0.3) / 0.7
        mountains = rock ** 1.6 * MOUNTAIN_HEIGHT * hills * (0.25 + 0.75 * massif)
    return near * (swell + (dunes + mountains) * road)


def ground_kind(x, y):
    """0 = city asphalt, 0.5 = dusty packed dirt at the edge of town, 1 = clean sand."""
    jitter = mnoise.noise(Vector((x / 40, y / 40, 4.0))) * 0.05
    t = edge_t(x, y) + jitter
    return 0.5 * smoothstep(0.9, 1.0, t) + 0.5 * smoothstep(1.05, 1.35, t)


def desert_material():
    """Asphalt in the city, packed dirt at its edge, rippled sand outside (picked by
    the mesh's 'ground' attribute). Far away it fades towards the horizon haze."""
    mat, nt, out = new_material("Desert_Ground")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    pos = geo.outputs["Position"]
    kind = nt.nodes.new("ShaderNodeAttribute")
    kind.attribute_name = "ground"

    # wet city asphalt with mirror puddles (same look as the old street slab)
    asphalt = node(nt, "ShaderNodeBsdfPrincipled", Base_Color=(0.012, 0.012, 0.016, 1), Metallic=0.6)
    puddle = node(nt, "ShaderNodeTexNoise", Scale=0.08, Detail=6.0)
    nt.links.new(pos, puddle.inputs["Vector"])
    pr_ = node(nt, "ShaderNodeMapRange", From_Min=0.45, From_Max=0.55, To_Min=0.02, To_Max=0.45)
    nt.links.new(puddle.outputs["Fac"], pr_.inputs["Value"])
    nt.links.new(pr_.outputs["Result"], asphalt.inputs["Roughness"])

    # packed dirt with dark oily stains
    dirt = node(nt, "ShaderNodeBsdfPrincipled", Roughness=0.95)
    stain = node(nt, "ShaderNodeTexNoise", Scale=0.12, Detail=8.0)
    nt.links.new(pos, stain.inputs["Vector"])
    dramp = nt.nodes.new("ShaderNodeValToRGB")
    dramp.color_ramp.elements[0].color = (0.025, 0.02, 0.016, 1)
    dramp.color_ramp.elements[1].color = (0.13, 0.095, 0.065, 1)
    dramp.color_ramp.elements[0].position, dramp.color_ramp.elements[1].position = 0.35, 0.65
    nt.links.new(stain.outputs["Fac"], dramp.inputs["Fac"])
    nt.links.new(dramp.outputs["Color"], dirt.inputs["Base Color"])

    # sand: warm, with darker reddish streaks and small wind ripples
    sand = node(nt, "ShaderNodeBsdfPrincipled", Roughness=0.9)
    tint = node(nt, "ShaderNodeTexNoise", Scale=0.006, Detail=8.0, Roughness=0.65)
    nt.links.new(pos, tint.inputs["Vector"])
    sramp = nt.nodes.new("ShaderNodeValToRGB")
    sels = sramp.color_ramp.elements
    sels[0].position, sels[0].color = 0.3, (0.13, 0.055, 0.022, 1)
    sels[1].position, sels[1].color = 0.75, (0.36, 0.2, 0.085, 1)
    e = sels.new(0.52)
    e.color = (0.27, 0.13, 0.05, 1)
    nt.links.new(tint.outputs["Fac"], sramp.inputs["Fac"])
    nt.links.new(sramp.outputs["Color"], sand.inputs["Base Color"])
    ripples = node(nt, "ShaderNodeTexWave", Scale=0.6, Distortion=4.0, Detail=3.0)
    ripples.bands_direction = "X"
    nt.links.new(pos, ripples.inputs["Vector"])
    bump = node(nt, "ShaderNodeBump", Strength=0.35, Distance=0.05)
    nt.links.new(ripples.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], sand.inputs["Normal"])

    def mix(a, b, fac):
        m = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(fac, m.inputs["Fac"])
        nt.links.new(a, m.inputs[1])
        nt.links.new(b, m.inputs[2])
        return m.outputs[0]

    to_dirt = node(nt, "ShaderNodeMapRange", From_Min=0.0, From_Max=0.5)
    to_sand = node(nt, "ShaderNodeMapRange", From_Min=0.5, From_Max=1.0)
    nt.links.new(kind.outputs["Fac"], to_dirt.inputs["Value"])
    nt.links.new(kind.outputs["Fac"], to_sand.inputs["Value"])
    ground = mix(mix(asphalt.outputs[0], dirt.outputs[0], to_dirt.outputs["Result"]),
                 sand.outputs[0], to_sand.outputs["Result"])

    # aerial perspective: distant dunes and mountains fade into the horizon colour
    dist = nt.nodes.new("ShaderNodeVectorMath")
    dist.operation = "LENGTH"
    nt.links.new(pos, dist.inputs[0])
    haze_amt = node(nt, "ShaderNodeMapRange", From_Min=2500.0, From_Max=DESERT_RADIUS, To_Min=0.0,
                    To_Max=0.6)
    nt.links.new(dist.outputs["Value"], haze_amt.inputs["Value"])
    far_color = tuple(c * 1.2 for c in SKY_HORIZON) if DAYTIME else NIGHT_HORIZON
    haze = node(nt, "ShaderNodeEmission", Color=(*far_color, 1), Strength=1.0)
    nt.links.new(mix(ground, haze.outputs[0], haze_amt.outputs["Result"]), out.inputs["Surface"])
    return mat


def build_terrain():
    """One big polar-grid mesh: rings packed tight near the city edge (dune detail),
    spreading out towards the horizon. Height and ground type are baked per vertex."""
    segs = 720
    radii = [0.0, 40.0, 80.0, 120.0]
    while radii[-1] < DESERT_RADIUS:
        radii.append(radii[-1] + max(4.0, radii[-1] * 0.012))
    verts, kinds, faces = [(0.0, 0.0, 0.0)], [0.0], []
    for r in radii[1:]:
        for i in range(segs):
            a = i / segs * math.tau
            x, y = r * math.cos(a), r * math.sin(a)
            verts.append((x, y, desert_height(x, y)))
            kinds.append(ground_kind(x, y))
    for i in range(segs):                                   # centre fan
        faces.append((0, 1 + i, 1 + (i + 1) % segs))
    for ring in range(len(radii) - 2):
        a0, b0 = 1 + ring * segs, 1 + (ring + 1) * segs
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((a0 + i, a0 + j, b0 + j, b0 + i))
    me = bpy.data.meshes.new("Desert")
    me.from_pydata(verts, [], faces)
    attr = me.attributes.new("ground", "FLOAT", "POINT")
    attr.data.foreach_set("value", kinds)
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.materials.append(desert_material())
    me.update()
    ob = bpy.data.objects.new("Desert", me)
    SLUMS.objects.link(ob)
    return ob


build_terrain()

# dusty highways leading out of town, half buried by sand far away
ROAD_MAT = facade_material("Desert_Road", (0.03, 0.027, 0.024), (0.16, 0.12, 0.08), rough=0.85,
                           windows=False)
for a in ROAD_ANGLES:
    ca, sa = math.cos(a), math.sin(a)
    nx, ny = -sa, ca
    rverts, rfaces, w = [], [], 6.5
    r = edge_radius(a) * 0.82
    while r < DESERT_RADIUS * 0.6:
        cx, cy = r * ca, r * sa
        z = desert_height(cx, cy) + 0.15 + r * 0.0004
        rverts += [(cx - nx * w, cy - ny * w, z), (cx + nx * w, cy + ny * w, z)]
        r += max(6.0, r * 0.01)
    for i in range(len(rverts) // 2 - 1):
        rfaces.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
    me = bpy.data.meshes.new("Desert_Road")
    me.from_pydata(rverts, [], rfaces)
    me.materials.append(ROAD_MAT)
    ob = bpy.data.objects.new("Desert_Road", me)
    SLUMS.objects.link(ob)

# boulders and rusting wrecks scattered over the sand
ROCK = facade_material("Desert_Rock", (0.07, 0.04, 0.025), (0.24, 0.15, 0.09), rough=0.9, windows=False)
for _ in range(DESERT_ROCKS):
    a = random.random() * math.tau
    r = edge_radius(a) + 120 + random.random() ** 1.5 * 2500
    x, y = r * math.cos(a), r * math.sin(a)
    if road_distance(x, y) < 12:
        continue
    s = U(1.5, 9) * (1 + r / 3000)
    add("Boulder", SPHERE, SLUMS, (x, y, desert_height(x, y) + s * 0.15), (s * U(0.8, 1.6), s, s * U(0.5, 0.9)),
        ROCK, (U(-0.3, 0.3), U(-0.3, 0.3), U(0, math.pi)))
for _ in range(int(city_r * 0.15)):
    a = random.random() * math.tau
    r = edge_radius(a) * U(1.02, 1.3)
    if CITY_WALL and abs(r - wall_radius(a)) < 20:            # nothing parked inside the wall
        r = wall_radius(a) + 20
    x, y = r * math.cos(a), r * math.sin(a)
    big = random.random() < 0.4                               # shipping container or car hulk
    size = (U(6, 12), 2.5, 2.6) if big else (U(3.5, 4.5), 1.8, 1.3)
    add("Wreck", CUBE, SLUMS, (x, y, desert_height(x, y) + size[2] * 0.4), size, RUST,
        (U(-0.08, 0.08), U(-0.08, 0.08), U(0, math.pi)))


# =============================================================================
# THE WALL - a concrete ring around the whole city, with watchtowers and gates
# =============================================================================
def wall_concrete():
    """Poured concrete: horizontal pour joints, long vertical rain and rust stains,
    pale desert dust banked up against the foot."""
    mat, nt, out = new_material("Wall_Concrete")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    bsdf.inputs["Roughness"].default_value = 0.9
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    x, y, z = xyz(nt, geo.outputs["Position"])

    def noise_at(fx, fz, detail):
        p = nt.nodes.new("ShaderNodeCombineXYZ")
        nt.links.new(mnode(nt, "MULTIPLY", x, fx), p.inputs[0])
        nt.links.new(mnode(nt, "MULTIPLY", y, fx), p.inputs[1])
        nt.links.new(mnode(nt, "MULTIPLY", z, fz), p.inputs[2])
        n = node(nt, "ShaderNodeTexNoise", Scale=1.0, Detail=detail)
        nt.links.new(p.outputs[0], n.inputs["Vector"])
        return n.outputs["Fac"]

    def ramp(value, a, b, c, d):
        m = node(nt, "ShaderNodeMapRange", From_Min=a, From_Max=b, To_Min=c, To_Max=d)
        nt.links.new(value, m.inputs["Value"])
        return m.outputs["Result"]

    base = nt.nodes.new("ShaderNodeValToRGB")                    # blotchy gray-brown concrete
    els = base.color_ramp.elements
    els[0].position, els[0].color = 0.32, (0.05, 0.046, 0.04, 1)
    els[1].position, els[1].color = 0.68, (0.19, 0.17, 0.145, 1)
    nt.links.new(noise_at(0.09, 0.09, 6.0), base.inputs["Fac"])
    streak = ramp(noise_at(0.35, 0.012, 3.0), 0.4, 0.62, 0.35, 1.0)  # long vertical stains
    joint = mnode(nt, "GREATER_THAN", mnode(nt, "MODULO", z, 6.0), 0.18)  # dark line every 6 m
    shade = mnode(nt, "MULTIPLY", streak, mnode(nt, "ADD", mnode(nt, "MULTIPLY", joint, 0.55), 0.45))
    col = vnode(nt, "SCALE", base.outputs["Color"], scale=shade)
    dust = ramp(z, 0.0, 9.0, 0.75, 0.0)                          # sand drifted against the foot
    col = vnode(nt, "ADD", col, vnode(nt, "SCALE", vnode(nt, "SUBTRACT", (0.42, 0.3, 0.19), col), scale=dust))
    nt.links.new(col, bsdf.inputs["Base Color"])
    return mat


def build_city_wall():
    """The whole wall is one mesh (fast, however many merlons it has). A sweep of the
    wall's cross-section round the city, plus boxes for towers, gates and details."""
    WALL = make_collection("City_Wall")
    H = WALL_HEIGHT
    lamp_power = 1.5 if DAYTIME else 28.0                        # daylight washes the lamps out
    mats = [wall_concrete(), METAL_GRAY, RUST, CABLE,
            emission_material("Wall_Lamp", (0.75, 0.88, 1.0), lamp_power),
            emission_material("Wall_Slit", (1.0, 0.62, 0.28), 1.0 if DAYTIME else 9.0),
            emission_material("Gate_Warning", (1.0, 0.32, 0.03), 3.0 if DAYTIME else 16.0)]
    CONCRETE, STEEL, RUSTY, DARK, LAMP, SLIT, WARN = range(7)
    verts, faces, face_mats = [], [], []

    def box(p, n, along, out0, out1, z0, z1, mat):
        """Box in the wall's local frame: p = point on the wall line, n = outward normal,
        `along` = half width along the wall, out0..out1 = span outwards, z0..z1 = height."""
        t = Vector((-n.y, n.x, 0))
        i = len(verts)
        for o, l in ((out0, -along), (out1, -along), (out1, along), (out0, along)):
            q = p + n * o + t * l
            verts.append((q.x, q.y, z0))
        for o, l in ((out0, -along), (out1, -along), (out1, along), (out0, along)):
            q = p + n * o + t * l
            verts.append((q.x, q.y, z1))
        faces.extend([(i + 3, i + 2, i + 1, i), (i + 4, i + 5, i + 6, i + 7), (i, i + 1, i + 5, i + 4),
                      (i + 1, i + 2, i + 6, i + 5), (i + 2, i + 3, i + 7, i + 6), (i + 3, i, i + 4, i + 7)])
        face_mats.extend([mat] * 6)

    # ---- the line of the wall: points and outward normals, roughly every 14 m ----
    def line_point(a):
        r = wall_radius(a)
        return Vector((r * math.cos(a), r * math.sin(a), 0))

    perimeter = sum((line_point((i + 1) / 720 * math.tau) - line_point(i / 720 * math.tau)).length
                    for i in range(720))
    N = int(perimeter / 14)
    angles = [i / N * math.tau for i in range(N)]
    points = [line_point(a) for a in angles]
    normals = []
    for i in range(N):
        tangent = points[(i + 1) % N] - points[i - 1]
        normals.append(Vector((tangent.y, -tangent.x, 0)).normalized())
    gates = []
    for ra in ROAD_ANGLES:
        g = line_point(ra)
        gates.append((g, Vector((math.cos(ra), math.sin(ra), 0))))
    gate_dist = [min((p - g).length for g, _ in gates) for p in points]
    towers_half = GATE_WIDTH / 2 + 13                             # centre of a gate tower

    # ---- the sweep: battered outer face with a plinth and a mid-height band, a walkway
    # behind a parapet, a plain inner face (offset outwards from the line, height) ----
    profile = [(11.0, -5.0), (10.0, 5.0), (8.2, 6.0), (6.8, H * 0.55), (8.0, H * 0.55 + 0.6), (8.0, H * 0.55 + 1.8),
               (6.2, H * 0.55 + 2.4), (5.4, H), (5.9, H + 0.4), (5.9, H + 2.2), (4.4, H + 2.2), (4.4, H + 1.0),
               (-4.4, H + 1.0), (-4.4, H + 2.6), (-5.8, H + 2.6), (-5.8, -5.0)]
    m = len(profile)
    for p, n in zip(points, normals):
        for o, z in profile:
            q = p + n * o
            verts.append((q.x, q.y, z))
    for i in range(N):
        j = (i + 1) % N
        if min(gate_dist[i], gate_dist[j]) < towers_half - 1:    # a gatehouse stands here
            continue
        for k in range(m):
            l = (k + 1) % m
            faces.append((i * m + k, j * m + k, j * m + l, i * m + l))
            face_mats.append(CONCRETE)

    # ---- details along the wall ----
    tower_step = max(4, round(WALL_TOWER_EVERY / (perimeter / N)))
    tower_spots = []
    for i in range(N):
        p, n = points[i], normals[i]
        j = (i + 1) % N
        if gate_dist[i] < towers_half + 12:
            continue
        mid = (p + points[j]) / 2
        nm = (n + normals[j]).normalized()
        # pilaster up the outer face
        box(p, n, 0.9, 4.0, 9.2, 6.0, H * 0.55, CONCRETE)
        box(p, n, 0.7, 4.0, 7.4, H * 0.55, H - 0.5, CONCRETE)
        # crenellations on the outer parapet and a service pipe on the inner face
        if gate_dist[j] >= towers_half + 12:
            for f in (0.17, 0.5, 0.83):
                q = p.lerp(points[j], f)
                box(q, nm, 1.25, 4.4, 5.9, H + 2.2, H + 4.6, CONCRETE)
            box(mid, nm, 7.2, -6.9, -5.9, 21.0, 22.0, RUSTY)
            box(mid, nm, 7.2, -6.6, -5.9, 12.5, 13.1, DARK)
            # cold strip light tucked under the band on the outer face
            box(mid, nm, 4.5, 7.6, 8.1, H * 0.55 - 0.15, H * 0.55 + 0.45, LAMP)
            box(mid, nm, 4.5, -6.3, -5.8, H * 0.55 - 0.15, H * 0.55 + 0.45, LAMP)
        # lamp post on the walkway
        if i % 3 == 0:
            box(p, n, 0.18, 2.9, 3.25, H + 1.0, H + 8.0, DARK)
            box(p, n, 0.8, 2.6, 3.7, H + 8.0, H + 8.4, LAMP)
        if i % tower_step == 0 and gate_dist[i] > 75:
            tower_spots.append(i)

    def tower(p, n, half_t, depth_in, depth_out, height, slits=3):
        box(p, n, half_t + 1.5, depth_in - 1.5, depth_out + 1.5, -5.0, 6.5, CONCRETE)        # plinth
        box(p, n, half_t, depth_in, depth_out, 6.5, height, CONCRETE)
        box(p, n, half_t + 1.6, depth_in - 1.6, depth_out + 1.6, height, height + 1.8, STEEL)  # overhanging deck
        for side in (-1, 1):                                                                 # deck rail
            box(p + Vector((-n.y, n.x, 0)) * side * (half_t + 1.3), n, 0.25, depth_in - 1.6, depth_out + 1.6,
                height + 1.8, height + 3.0, DARK)
        for off in (depth_in - 1.3, depth_out + 1.3):
            box(p, n, half_t + 1.6, off - 0.25, off + 0.25, height + 1.8, height + 3.0, DARK)
        for row in range(slits):                                                             # gun slits, lit
            z = height - 4.0 - row * 8.0
            for col in (-0.6, 0.0, 0.6):
                box(p + Vector((-n.y, n.x, 0)) * col * half_t, n, 0.5, depth_out - 0.1, depth_out + 0.12, z, z + 2.6, SLIT)
                box(p + Vector((-n.y, n.x, 0)) * col * half_t, n, 0.5, depth_in - 0.12, depth_in + 0.1, z, z + 2.6, SLIT)

    def hazard(p, n, half_w, out, z):
        """Row of warning-orange chevron blocks across a lintel."""
        t = Vector((-n.y, n.x, 0))
        count = max(2, int(half_w))
        for c in range(count):
            off = (-half_w + (c + 0.5) * 2 * half_w / count)
            box(p + t * off, n, half_w / count * 0.45, out, out + 0.25, z, z + 1.1, WARN)

    # ---- watchtowers ----
    for i in tower_spots:
        p, n = points[i], normals[i]
        top = H + 15
        tower(p, n, 10.0, -8.0, 13.0, top)
        box(p, n, 4.0, -2.0, 5.0, top + 1.8, top + 6.5, STEEL)                # guard cabin
        box(p, n, 3.4, 5.0, 5.08, top + 3.6, top + 5.4, SLIT)
        box(p, n, 4.6, -2.6, 5.6, top + 6.5, top + 7.0, DARK)
        box(p, n, 0.2, 1.3, 1.7, top + 7.0, top + 15.0, DARK)                 # radio mast
        add("Wall_Beacon", SPHERE, WALL, p + n * 1.5 + Vector((0, 0, top + 15.4)), (1.4, 1.4, 1.4), BEACON)
        box(p, n, 2.0, 11.0, 13.4, top + 1.8, top + 3.6, LAMP)                # searchlight
        neon_board(p - n * 8.3 + Vector((0, 0, H * 0.62)), -n, 5.0, 15.0, random.choice(list(NEON_MATS)), depth=0.4)
        if not DAYTIME:                                                       # floodlight on the desert below
            ld = bpy.data.lights.new("Wall_Flood", "SPOT")
            ld.energy, ld.color, ld.use_shadow = 170000.0, (0.72, 0.84, 1.0), False
            ld.spot_size, ld.spot_blend, ld.shadow_soft_size = math.radians(85), 0.7, 1.0
            ob = bpy.data.objects.new("Wall_Flood", ld)
            ob.location = p + n * 15 + Vector((0, 0, top + 2))
            ob.rotation_euler = (-(n * 0.55 + Vector((0, 0, -1)))).normalized().to_track_quat("Z", "Y").to_euler()
            WALL.objects.link(ob)

    # ---- gatehouses: two huge towers, a lintel over the road, blast doors standing open ----
    for g, n in gates:
        t = Vector((-n.y, n.x, 0))
        top = H + 22
        w = GATE_WIDTH / 2
        for side in (-1, 1):
            c = g + t * side * (w + 13)
            tower(c, n, 13.0, -13.0, 17.0, top, slits=4)
            box(c, n, 5.0, -4.0, 8.0, top + 1.8, top + 7.0, STEEL)
            box(c, n, 4.2, 8.0, 8.08, top + 3.8, top + 6.0, SLIT)
            add("Wall_Beacon", SPHERE, WALL, c + n * 2 + Vector((0, 0, top + 7.8)), (1.6, 1.6, 1.6), BEACON)
            box(c, n, 3.0, 15.0, 18.4, top + 1.8, top + 3.8, LAMP)
            # blast door, rolled most of the way aside (the road runs through the gap)
            box(g + t * side * (w - 1.2), n, 1.2, -1.5, 1.5, 0.0, 26.0, RUSTY)
            box(g + t * side * (w - 1.2), n, 1.25, 1.5, 1.6, 2.0, 2.8, WARN)
            box(g + t * side * (w + 0.4), n, 0.5, -13.0, 17.0, 0.0, 26.0, DARK)  # reveal of the opening
        box(g, n, w + 0.5, -11.0, 15.0, 26.0, top - 5.0, CONCRETE)              # lintel
        box(g, n, w + 0.5, 15.0, 15.8, 30.0, 40.0, STEEL)                        # armour plate
        hazard(g, n, w - 0.5, 15.8, 34.0)
        hazard(g, -n, w - 0.5, 11.0, 34.0)
        box(g, n, w + 0.2, -9.0, 13.0, 25.3, 26.0, LAMP)                          # lit soffit over the road
        neon_board(g + n * 16.1 + Vector((0, 0, top - 12)), n, GATE_WIDTH * 0.8, 5.0, "blue", depth=0.4)
        neon_board(g - n * 11.2 + Vector((0, 0, top - 12)), -n, GATE_WIDTH * 0.8, 5.0,
                   random.choice(list(NEON_MATS)), depth=0.4)
        for side in (-1, 1):                                                       # checkpoint huts on the road
            box(g + t * side * 12.0, n, 2.0, 24.0, 30.0, 0.0, 3.2, STEEL)
            box(g + t * side * 12.0, n, 2.0, 30.0, 30.06, 1.5, 2.6, SLIT)
        if not DAYTIME:
            ld = bpy.data.lights.new("Gate_Flood", "SPOT")
            ld.energy, ld.color, ld.use_shadow = 220000.0, (0.78, 0.86, 1.0), False
            ld.spot_size, ld.spot_blend, ld.shadow_soft_size = math.radians(100), 0.7, 1.0
            ob = bpy.data.objects.new("Gate_Flood", ld)
            ob.location = g + n * 40 + Vector((0, 0, top - 3))
            ob.rotation_euler = (-(n * -0.7 + Vector((0, 0, -1)))).normalized().to_track_quat("Z", "Y").to_euler()
            WALL.objects.link(ob)

    me = bpy.data.meshes.new("City_Wall")
    me.from_pydata(verts, [], faces)
    me.polygons.foreach_set("material_index", face_mats)
    for mat in mats:
        me.materials.append(mat)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.update()
    wall = bpy.data.objects.new("City_Wall", me)
    WALL.objects.link(wall)
    return points, normals, gates, tower_spots


WALL_POINTS, WALL_NORMALS, WALL_GATES, WALL_TOWERS, WALL_CAMPS = [], [], [], [], []
if CITY_WALL:
    # clear a strip for the wall itself and a corridor for each highway up to its gate
    # (done on the finished slums, so the layout of everything else stays where it was)
    def _in_the_way(x, y):
        r = math.hypot(x, y)
        wr = wall_radius(math.atan2(y, x))
        if wr - 10 < r < wr + 14:
            return True
        return edge_radius(math.atan2(y, x)) * 0.82 < r < wr + 14 and road_distance(x, y) < 13

    in_the_way = [o for coll in (SLUMS, NEON) for o in coll.objects
                  if not o.name.startswith(("Pavement", "Desert")) and _in_the_way(o.location.x, o.location.y)]
    bpy.data.batch_remove(in_the_way)
    buildings = [b for b in buildings if not _in_the_way(b["x"], b["y"])]
    shack_roofs = [p for p in shack_roofs if not _in_the_way(p.x, p.y)]

    # the wall gets its own random stream, so the rest of the city does not reshuffle
    _main_random = random.getstate()
    random.seed(SEED + 3)
    _roofs_before = list(shack_roofs)
    # lean-to shacks crammed against the inside of the wall
    a = 0.0
    while a < math.tau:
        wr = wall_radius(a)
        r = wr - 11 - random.random() ** 1.5 * 16
        x, y = r * math.cos(a), r * math.sin(a)
        if road_distance(x, y) > 16:
            shanty_cluster(x, y, U(5, 11), U(5, 11))
        a += U(7, 15) / wr
    # squatter camps outside the wall, kept off the highways
    for c in range(SQUATTER_CAMPS):
        a = c / SQUATTER_CAMPS * math.tau + U(-0.15, 0.15)
        for ra in ROAD_ANGLES:
            if abs(angle_gap(a, ra)) * wall_radius(a) < 90:
                a = ra + math.copysign(90 / wall_radius(a), angle_gap(a, ra))
        wr = wall_radius(a)
        out = Vector((math.cos(a), math.sin(a), 0))
        side = Vector((-out.y, out.x, 0))
        WALL_CAMPS.append(out * (wr + 52))
        for _ in range(random.randint(14, 26)):
            q = out * (wr + 52 + max(-30.0, min(36.0, random.gauss(0, 18)))) + side * random.gauss(0, 34)
            if road_distance(q.x, q.y) > 16:
                shanty_cluster(q.x, q.y, U(5, 10), U(5, 10))
    shack_roofs = _roofs_before                            # the shanty camera keeps its view
    WALL_POINTS, WALL_NORMALS, WALL_GATES, WALL_TOWERS = build_city_wall()
    random.setstate(_main_random)


# =============================================================================
# ATMOSPHERE - SMOG, EMPTY DARK SKY, MOONLIGHT
# =============================================================================
SMOG_HALF = city_r * EDGE_MAX * 1.75                      # the smog fades out well inside this
add("Smog", CUBE, HAZE, (0, 0, HAZE_HEIGHT / 2), (2 * SMOG_HALF, 2 * SMOG_HALF, HAZE_HEIGHT), smog_material())

# weak cold key light from high up so the building shapes read
moon_data = bpy.data.lights.new("Moon", "SUN")
moon_data.energy = MOON_STRENGTH
moon_data.color = MOON_COLOR
moon_data.angle = math.radians(2.0)
moon = bpy.data.objects.new("Moon", moon_data)
moon.rotation_euler = (math.radians(50), 0, math.radians(-150))
HAZE.objects.link(moon)

# night sky: deep blue-black, a faint glow at the horizon, stars and the moon itself
# (in the direction its light comes from). The camera sees the stars; the scene is
# lit only by the plain gradient, the moonlight comes from the Moon lamp.
moon_dir = moon.rotation_euler.to_matrix() @ Vector((0, 0, 1))
world = bpy.data.worlds.new("Night_2063")
scene.world = world
if world.node_tree is None:
    world.use_nodes = True
wt = world.node_tree
wt.nodes.clear()
wout = wt.nodes.new("ShaderNodeOutputWorld")
tc = wt.nodes.new("ShaderNodeTexCoord")
direction = vnode(wt, "NORMALIZE", tc.outputs["Generated"])
dz = xyz(wt, direction)[2]
height = node(wt, "ShaderNodeMapRange", From_Min=0.0, From_Max=0.6, To_Min=0.0, To_Max=1.0)
wt.links.new(dz, height.inputs["Value"])
sky = wt.nodes.new("ShaderNodeValToRGB")
els = sky.color_ramp.elements
els[0].position, els[0].color = 0.0, (*NIGHT_HORIZON, 1)
els[1].position, els[1].color = 1.0, (*NIGHT_ZENITH, 1)
e = els.new(0.15)
e.color = (0.008, 0.01, 0.025, 1)
wt.links.new(height.outputs["Result"], sky.inputs["Fac"])

stars = node(wt, "ShaderNodeTexVoronoi", Scale=350.0)                # one cell = maybe one star
wt.links.new(direction, stars.inputs["Vector"])
dot_ = node(wt, "ShaderNodeMapRange", From_Min=0.0, From_Max=0.09, To_Min=1.0, To_Max=0.0)
wt.links.new(stars.outputs["Distance"], dot_.inputs["Value"])
pick = xyz(wt, stars.outputs["Color"])                               # random per cell
keep = mnode(wt, "GREATER_THAN", pick[0], 1.0 - STAR_DENSITY)
bright = mnode(wt, "MULTIPLY", mnode(wt, "POWER", pick[1], 3.0), 6.0)  # few bright, many faint
above = node(wt, "ShaderNodeMapRange", From_Min=0.02, From_Max=0.15, To_Min=0.0, To_Max=1.0)
wt.links.new(dz, above.inputs["Value"])                              # haze hides stars near horizon
star = mnode(wt, "MULTIPLY", mnode(wt, "MULTIPLY", dot_.outputs["Result"], keep),
             mnode(wt, "MULTIPLY", bright, above.outputs["Result"]))

mdot = wt.nodes.new("ShaderNodeVectorMath")                          # the moon: disc + soft halo
mdot.operation = "DOT_PRODUCT"
wt.links.new(direction, mdot.inputs[0])
mdot.inputs[1].default_value = moon_dir
facing = mnode(wt, "MAXIMUM", mdot.outputs["Value"], 0.0)
disc = mnode(wt, "MULTIPLY", mnode(wt, "GREATER_THAN", facing, math.cos(math.radians(1.2))), 12.0)
halo = mnode(wt, "MULTIPLY", mnode(wt, "POWER", facing, 400.0), 0.3)
glow = mnode(wt, "ADD", mnode(wt, "ADD", disc, halo), star)
night_sky = vnode(wt, "ADD", sky.outputs["Color"], vnode(wt, "SCALE", (0.85, 0.9, 1.0), scale=glow))

seen = wt.nodes.new("ShaderNodeBackground")
wt.links.new(night_sky, seen.inputs["Color"])
bg = wt.nodes.new("ShaderNodeBackground")                            # lighting: plain gradient
wt.links.new(sky.outputs["Color"], bg.inputs["Color"])
split = wt.nodes.new("ShaderNodeMixShader")
wt.links.new(wt.nodes.new("ShaderNodeLightPath").outputs["Is Camera Ray"], split.inputs["Fac"])
wt.links.new(bg.outputs[0], split.inputs[1])
wt.links.new(seen.outputs[0], split.inputs[2])
wt.links.new(split.outputs[0], wout.inputs["Surface"])

# =============================================================================
# CAMERAS - 21 views. Numbered so they sort in order in the outliner and renders.
# =============================================================================
def cam(name, loc, target, lens):
    return add_camera(name, CAMS, Vector(loc), Vector(target), lens)


# 01 street: low in an alley, tilted ~18 degrees up so both puddles and towers are in view
cam_street = cam("Cam_01_Street_Alley", street_cam, (alley_x, 0, 1.7 - street_cam.y * 0.33), 14)
def above_ground(x, y, z, clearance=25.0):
    """Keep cameras out in the desert above the dunes."""
    return (x, y, max(z, desert_height(x, y) + clearance))


# 02 wide aerial: the whole city, towers rising out of the smog, desert to the horizon
cam_wide = cam("Cam_02_Wide_Aerial", (-half * 2.1, -half * 3.2, 600), (0, 0, 200), 28)
# 03 straight down: the ragged city outline in the sand
cam("Cam_03_Top_Down", (0, 0, half * 4.3), (0, 0.01, 0), 30)
# 04 wide aerial from the opposite side
cam("Cam_04_Wide_Opposite", (half * 2.1, half * 3.2, 600), (0, 0, 200), 28)
# 05 from out in the desert, level with the smog top: the two layers of the city
cam("Cam_05_Side_Layers", above_ground(-half * 3.2, -half * 0.3, 45), (0, 0, 170), 28)
# 06 low flight over the slum roofs towards the towers
cam("Cam_06_Low_Flyover", (half * 1.25, -half * 0.35, 110), (0, 0, 220), 24)

# 07 drone hovering over the tallest slum roof in the south-west, facing the towers
spot = Vector((-half * 0.45, -half * 0.55, 0))
nearby = sorted(buildings, key=lambda b: (Vector((b["x"], b["y"], 0)) - spot).length)[:25]
roof = max(nearby, key=lambda b: b["h"])
cam("Cam_07_Rooftop_Drone", (roof["x"], roof["y"], roof["h"] + 12), (0, 0, 160), 20)

def open_direction(p):
    """Horizontal direction from point p that points furthest away from every other
    tower, so a camera placed that way has a clear view (no glass wall in the frame)."""
    others = [t["p"] - p for t in towers if (t["p"] - p).length > 1]

    def gap(a):
        d = Vector((math.cos(a), math.sin(a), 0))
        return min((abs(d.angle(o.normalized())) for o in others), default=math.pi)
    a = max((i / 120 * math.tau for i in range(120)), key=gap)
    return Vector((math.cos(a), math.sin(a), 0))


# 08 from beside the top of the tallest tower, looking down onto the smog and slums
top = max(towers, key=lambda t: t["h"])
out = open_direction(top["p"])
cam("Cam_08_Tower_Top_Lookdown", top["p"] + out * (top["w"] / 2 + 25) + Vector((0, 0, top["h"] + 15)),
    top["p"] + out * 350, 22)

# 09 hovering just off a gated sky platform: villas, glowing rim, its tower, smog below
plat = platforms[0]
centre = Vector((plat["x"], plat["y"], 0))
pout = open_direction(centre)
cam("Cam_09_Sky_Platform", centre + pout * (plat["R"] + 55) + Vector((0, 0, plat["z"] + 22)),
    centre + pout * plat["R"] * 0.3 + Vector((0, 0, plat["z"] + 2)), 22)

# 10 down the middle of a wide street between blocks
streets = [block_start(b) - STREET_WIDTH / 2 for b in range(1, blocks)]
street_y = min(streets, key=lambda y: abs(y + half * 0.5))
west_end = min((b["x"] - b["w"] / 2 for b in buildings if abs(b["y"] - street_y) < 20), default=-half)
cam("Cam_10_Main_Street", (west_end + 6, street_y, 1.7), (west_end + 400, street_y, 25), 20)

# 11 close aerial over the densest tin-shack district
if shack_roofs:
    dense = max(shack_roofs[::5], key=lambda p: sum((q - p).length < 30 for q in shack_roofs))
    dense = Vector((dense.x, dense.y, 0))
    cam("Cam_11_Shanty_District", dense + Vector((-25, -35, 40)), dense, 28)

# 12 long, straight alley on the west side, eye level
far_alley = min(alleys, key=lambda x: abs(x + half * 0.45))
south_end = min((b["y"] - b["d"] / 2 for b in buildings if abs(b["x"] - far_alley) < 10), default=-half)
cam("Cam_12_Long_Alley", (far_alley, south_end + 8, 1.7), (far_alley, south_end + 400, 12), 18)

# 13 standing on the elite wall, looking up at the towers (spot with most room around it)
def clearance(a):
    p = Vector((math.cos(a), math.sin(a), 0)) * (pr - 4)
    return min((p - t["p"]).length - t["w"] * 0.75 for t in towers)
gate_a = max((i / 72 * math.tau for i in range(72)), key=clearance)
gate = Vector((math.cos(gate_a), math.sin(gate_a), 0)) * (pr - 4) + Vector((0, 0, 16 + 1.7))
cam("Cam_13_Elite_Wall", gate, (0, 0, 250), 16)

if WALL_GATES:
    # 14 on the highway outside the sunniest gate, looking up at the gatehouse
    sun_side = Vector(SUN_DIRECTION).to_2d().normalized()
    g, n = max(WALL_GATES, key=lambda gn: gn[1].to_2d().dot(sun_side))
    spot14 = g + n * 190
    cam("Cam_14_City_Gate", (spot14.x, spot14.y, desert_height(spot14.x, spot14.y) + 4.0), g + Vector((0, 0, 42)), 26)

    # 15 up on the wall walk: the slums on one hand, open desert on the other
    # (just past one watchtower, on the straightest stretch, looking at the next one)
    def stretch(k):
        a, b = WALL_TOWERS[k] + 2, WALL_TOWERS[k + 1]
        line = (WALL_POINTS[b] - WALL_POINTS[a]).normalized()
        side = Vector((-line.y, line.x, 0))
        return max(abs((WALL_POINTS[i] - WALL_POINTS[a]).dot(side)) for i in range(a, b))
    k15 = min((k for k in range(len(WALL_TOWERS) - 1) if WALL_TOWERS[k + 1] - WALL_TOWERS[k] < 20), key=stretch)
    p15, q15 = WALL_POINTS[WALL_TOWERS[k15] + 2], WALL_POINTS[WALL_TOWERS[k15 + 1]]
    cam("Cam_15_Wall_Walk", p15 + Vector((0, 0, WALL_HEIGHT + 6)), q15 + Vector((0, 0, WALL_HEIGHT + 2)), 16)

    def clear_height(x, y, target, eye):
        """Camera height at (x, y): eye height above the sand, raised just enough that
        no dune blocks the line of sight to the target."""
        z = desert_height(x, y) + eye
        for i in range(1, 36):
            f = i / 40
            ground = desert_height(x + (target.x - x) * f, y + (target.y - y) * f)
            z = max(z, (ground + 1.5 - target.z * f) / (1 - f))
        return z

    # 16 out in the open desert, looking back across the dunes at the walled city
    sun_a = math.atan2(sun_side.y, sun_side.x)
    a16 = max((sun_a + 0.12 * i for i in range(-8, 9)), key=lambda a: min(abs(angle_gap(a, r)) for r in ROAD_ANGLES))
    r16 = wall_radius(a16) + 750
    x16, y16 = r16 * math.cos(a16), r16 * math.sin(a16)
    wall16 = Vector((wall_radius(a16) * math.cos(a16), wall_radius(a16) * math.sin(a16), 30))
    cam("Cam_16_Desert_Dunes", (x16, y16, clear_height(x16, y16, wall16, 4.0)), (0, 0, 190), 30)

    # 17 far down a highway, the road running straight to the city on the horizon
    a17 = max(ROAD_ANGLES, key=lambda r: abs(angle_gap(r, sun_a)) if abs(angle_gap(r, sun_a)) < 2.2 else -1)
    r17 = wall_radius(a17) + 2100
    x17, y17 = r17 * math.cos(a17), r17 * math.sin(a17)
    wall17 = Vector((wall_radius(a17) * math.cos(a17), wall_radius(a17) * math.sin(a17), 30))
    cam("Cam_17_Desert_Highway", (x17, y17, clear_height(x17, y17, wall17, 9.0)), (0, 0, 150), 65)

    # 18 at the edge of the squatter camp outside the wall, its shacks against the concrete
    # (the camp and the stretch of wall lit by both the sun and the moon)
    moon_side = Vector((-0.385, 0.667))
    lit_side = (sun_side + moon_side.normalized()).normalized()
    camp = max(WALL_CAMPS, key=lambda p: p.to_2d().normalized().dot(lit_side))
    a18 = math.atan2(camp.y, camp.x)
    spot18 = camp + Vector((math.cos(a18), math.sin(a18), 0)) * 62
    cam("Cam_18_Squatter_Camp", (spot18.x, spot18.y, desert_height(spot18.x, spot18.y) + 2.2),
        camp.normalized() * wall_radius(a18) + Vector((0, 0, 24)), 22)

    # 19 at the foot of the sunlit wall, looking up its face towards the next watchtower
    k19 = max((k for k in range(len(WALL_TOWERS) - 1) if WALL_TOWERS[k + 1] - WALL_TOWERS[k] < 20),
              key=lambda k: WALL_NORMALS[WALL_TOWERS[k] + 3].to_2d().dot(lit_side))
    i19 = WALL_TOWERS[k19] + 3
    p19, n19 = WALL_POINTS[i19], WALL_NORMALS[i19]
    j19 = WALL_TOWERS[k19 + 1]
    cam("Cam_19_Wall_Foot", p19 + n19 * 21 + Vector((0, 0, 1.7)), WALL_POINTS[j19] + WALL_NORMALS[j19] * 8
        + Vector((0, 0, WALL_HEIGHT * 0.7)), 15)

    # 20 from inside the slums: the wall shutting off the end of the town
    def blockers(i):
        p, n = WALL_POINTS[i], WALL_NORMALS[i]
        total = 0.0
        for b in buildings:
            v = Vector((b["x"], b["y"], 0)) - p
            if abs(v.dot(Vector((-n.y, n.x, 0)))) < 30 and -110 < v.dot(n) < 0:
                total += b["h"]
        return total
    i20 = min(WALL_TOWERS, key=blockers)
    p20, n20 = WALL_POINTS[i20], WALL_NORMALS[i20]
    cam("Cam_20_Inside_The_Wall", p20 - n20 * 50 + Vector((0, 0, 12)), p20 + Vector((0, 0, WALL_HEIGHT * 0.48)), 18)

    # 21 low drone just outside another gate: wall, gatehouse, camp and the slums behind
    g21, n21 = sorted(WALL_GATES, key=lambda gn: -gn[1].to_2d().dot(sun_side))[1]
    t21 = Vector((-n21.y, n21.x, 0))
    cam("Cam_21_Gate_Aerial", g21 + n21 * 240 + t21 * 170 + Vector((0, 0, 135)), g21 - n21 * 40 - t21 * 120, 26)


VOLUME_TOP = HAZE_HEIGHT                                   # top of the smog (or cloud deck)


def volume_range(camera):
    """Smog sampling range for a camera: from where the smog starts to its far side."""
    p = camera.location
    S = city_r * EDGE_MAX * 1.5                            # where the smog has faded away
    nearest = Vector((max(-S, min(S, p.x)), max(-S, min(S, p.y)), max(0, min(VOLUME_TOP, p.z))))
    far = math.hypot(math.hypot(p.x, p.y) + S, p.z)
    return max(0.5, (p - nearest).length * 0.9), far + 50


def render_views(folder, cameras=None):
    """Render every camera (or the given ones) to <folder>/<camera name>.png."""
    os.makedirs(folder, exist_ok=True)
    for c in cameras or sorted(CAMS.objects, key=lambda o: o.name):
        scene.camera = c
        scene.eevee.volumetric_start, scene.eevee.volumetric_end = volume_range(c)
        scene.render.filepath = os.path.join(folder, f"{c.name}.png")
        print(f"[city] rendering {c.name} ...")
        bpy.ops.render.render(write_still=True)
    scene.camera = cam_street
    scene.eevee.volumetric_start, scene.eevee.volumetric_end = volume_range(cam_street)


# =============================================================================
# RENDER SETUP
# =============================================================================
engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
ee = scene.eevee
ee.taa_render_samples = RENDER_SAMPLES
ee.volumetric_tile_size = "4"
ee.volumetric_samples = 96
ee.volumetric_sample_distribution = 0.9
ee.use_volumetric_shadows = True
for prop, val in (("use_raytracing", True),           # 4.2+: screen-space reflections in puddles
                  ("ray_tracing_method", "SCREEN"),
                  ("use_ssr", True),                  # 4.0/4.1 legacy EEVEE equivalents
                  ("use_bloom", True)):
    if hasattr(ee, prop):
        setattr(ee, prop, val)

scene.render.resolution_x, scene.render.resolution_y = RESOLUTION
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.use_compositing = True

# AgX colour transform with a punchy look for strong contrast
scene.view_settings.view_transform = "AgX"
for look in ("AgX - Punchy", "AgX - High Contrast", "Punchy"):
    try:
        scene.view_settings.look = look
        break
    except TypeError:
        pass


def setup_bloom():
    """Compositor Glare node = bloom on the neon (EEVEE Next has no built-in bloom)."""
    if hasattr(scene, "compositing_node_group"):          # Blender 5.x
        tree = bpy.data.node_groups.new("Bloom", "CompositorNodeTree")
        tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        scene.compositing_node_group = tree
        out = tree.nodes.new("NodeGroupOutput")
    else:                                                 # Blender 4.x
        scene.use_nodes = True
        tree = scene.node_tree
        tree.nodes.clear()
        out = tree.nodes.new("CompositorNodeComposite")
    rl = tree.nodes.new("CompositorNodeRLayers")
    glare = tree.nodes.new("CompositorNodeGlare")
    settings = {"Type": "Bloom", "Quality": "High", "Threshold": 0.7, "Strength": 0.5, "Size": 0.6}
    if "Type" in glare.inputs:                            # 4.5+/5.x: settings are sockets
        for name, val in settings.items():
            if name in glare.inputs:
                glare.inputs[name].default_value = val
    else:                                                 # older: settings are properties
        for prop, val in (("glare_type", "BLOOM"), ("quality", "HIGH"), ("threshold", 0.7),
                          ("mix", 0.0), ("size", 8)):
            try:
                setattr(glare, prop, val)
            except (TypeError, AttributeError):
                if prop == "glare_type":
                    glare.glare_type = "FOG_GLOW"         # 4.0/4.1 have no BLOOM type
    tree.links.new(rl.outputs["Image"], glare.inputs["Image"])
    tree.links.new(glare.outputs["Image"], out.inputs[0])


setup_bloom()
scene.camera = cam_street


# =============================================================================
# DAYTIME - the final look: the towers and the desert in bright sun, the slums in
# gloom under the smog, with some orangish dark-yellow sunlight seeping through
# =============================================================================
def apply_daytime():
    sun_dir = Vector(SUN_DIRECTION).normalized()

    # the moon becomes a strong, slightly warm midday sun
    sun = bpy.data.objects["Moon"]
    sun.name = sun.data.name = "Sun"
    sun.data.energy = SUN_STRENGTH
    sun.data.color = (1.0, 0.95, 0.88)
    sun.data.angle = math.radians(0.53)
    sun.rotation_euler = (-sun_dir).to_track_quat("-Z", "Y").to_euler()

    global VOLUME_TOP
    if CLOUD_DECK:
        # no smog at all: a huge cloud deck over the slums gives the shade instead
        bpy.data.objects.remove(bpy.data.objects["Smog"], do_unlink=True)
        add("Cloud_Deck", CUBE, HAZE, (0, 0, (CLOUD_BASE + CLOUD_TOP) / 2),
            (2 * SMOG_HALF, 2 * SMOG_HALF, CLOUD_TOP - CLOUD_BASE), cloud_deck_material())
        VOLUME_TOP = CLOUD_TOP
    else:
        # dirty daytime smog in SMOG_COLOR, glowing faintly in SMOG_GLOW_COLOR
        for n in bpy.data.materials["Smog"].node_tree.nodes:
            if n.type == "PRINCIPLED_VOLUME":
                n.inputs["Color"].default_value = (*SMOG_COLOR, 1)
                n.inputs["Emission Color"].default_value = (*SMOG_GLOW_COLOR, 1)

    # EEVEE fog/cloud does not shade surfaces behind it, so an invisible, mostly opaque
    # sheet (at the cloud base, or the top of the smog) casts the slums into gloom. It follows the city outline
    # (shifted towards the sun so its shadow lands on the slums) and fades out at the
    # edge of town together with the smog, so the desert stays in full sun.
    shade = bpy.data.materials.new("Smog_Shade")
    if shade.node_tree is None:
        shade.use_nodes = True
    nt = shade.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    amount = nt.nodes.new("ShaderNodeAttribute")
    amount.attribute_name = "shade"
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(amount.outputs["Fac"], mix.inputs["Fac"])
    nt.links.new(nt.nodes.new("ShaderNodeBsdfTransparent").outputs[0], mix.inputs[1])
    nt.links.new(nt.nodes.new("ShaderNodeBsdfDiffuse").outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    if hasattr(shade, "use_transparent_shadow"):
        shade.use_transparent_shadow = True
    H = HAZE_HEIGHT
    SH = CLOUD_BASE if CLOUD_DECK else HAZE_HEIGHT * SHADE_HEIGHT
    shift = Vector((sun_dir.x, sun_dir.y, 0)) * (SH / sun_dir.z)
    segs, ts = 240, (0.3, 0.6, 0.8, 0.88, 0.95, 1.02, 1.1, 1.15, 1.25, 1.4, 1.6)
    verts, amounts, faces = [(shift.x, shift.y, SH)], [SMOG_SHADE], []
    for t in ts:
        thin = SMOG_SPILL + (1 - SMOG_SPILL) * (1 - smoothstep(0.88, 1.15, t))
        for i in range(segs):
            a = i / segs * math.tau
            r = t * edge_radius(a)
            verts.append((shift.x + r * math.cos(a), shift.y + r * math.sin(a), SH))
            amounts.append(SMOG_SHADE * thin * (1 - smoothstep(1.2, 1.6, t)))
    for i in range(segs):
        faces.append((0, 1 + i, 1 + (i + 1) % segs))
    for k in range(len(ts) - 1):
        a0, b0 = 1 + k * segs, 1 + (k + 1) * segs
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((a0 + i, a0 + j, b0 + j, b0 + i))
    me = bpy.data.meshes.new("Smog_Shade")
    me.from_pydata(verts, [], faces)
    me.attributes.new("shade", "FLOAT", "POINT").data.foreach_set("value", amounts)
    me.materials.append(shade)
    sheet = bpy.data.objects.new("Smog_Shade", me)
    HAZE.objects.link(sheet)
    sheet.visible_camera = False                 # casts shadow only, never seen
    sheet.visible_glossy = False

    # sunlight seeping through the smog, tinted orangish dark yellow:
    # a) a huge, dim disc light just under the smog lid lights the slums and the smog itself
    seep = bpy.data.lights.new("Smog_Seep", "AREA")
    seep.shape = "DISK"
    seep.size = 2 * city_r
    seep.energy = SEEP_GLOW
    seep.color = SEEP_COLOR
    seep.use_shadow = False      # it sits inside the tower cluster; shadows would block it all
    seep_ob = bpy.data.objects.new("Smog_Seep", seep)
    seep_ob.location = (0, 0, SH - 3)            # area lights shine straight down
    HAZE.objects.link(seep_ob)

    # b) narrow spot lights slanting along the sun direction = light shafts through smog gaps
    rng = random.Random(7)
    spots = [Vector((street_cam.x + 1.0, street_cam.y + 25, 0)), Vector((street_cam.x - 1.0, street_cam.y + 60, 0))]
    spots = spots[:SHAFT_COUNT]
    while len(spots) < SHAFT_COUNT:                               # random spots over the slums
        p = Vector((rng.uniform(-city_r, city_r), rng.uniform(-city_r, city_r), 0))
        if p.length > CLUSTER_RADIUS + 30 and edge_t(p.x, p.y) < 0.85:
            spots.append(p)
    for i, ground in enumerate(spots):
        shaft = bpy.data.lights.new(f"Sun_Shaft_{i:02d}", "SPOT")
        shaft.energy = SHAFT_POWER * rng.uniform(0.6, 1.2)
        shaft.color = SEEP_COLOR
        shaft.spot_size = math.radians(SHAFT_WIDTH * rng.uniform(0.7, 1.3))
        shaft.spot_blend = 0.6
        shaft.shadow_soft_size = 0.5
        shaft.use_shadow = True                                   # buildings cut the beams
        ob = bpy.data.objects.new(f"Sun_Shaft_{i:02d}", shaft)
        ob.location = ground + sun_dir * ((SH - 4) / sun_dir.z)
        ob.rotation_euler = (-sun_dir).to_track_quat("-Z", "Y").to_euler()
        HAZE.objects.link(ob)

    # towers in daylight: offices barely glow, the glass mostly reflects sun and sky
    for mat in bpy.data.materials:
        if mat.name.startswith("Tower_Sky"):
            bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            bsdf.inputs["Emission Strength"].default_value = 0.45
            bsdf.inputs["Metallic"].default_value = 0.7

    # bright sky: deep blue overhead, pale warm haze at the horizon (where it meets the
    # hazy far desert), drifting white clouds and a sun glow. The camera sees this
    # vivid sky, but the scene is lit by a dimmer copy so the slums stay dark.
    world = bpy.data.worlds.new("Day_Sky")
    if world.node_tree is None:
        world.use_nodes = True
    wt = world.node_tree
    wt.nodes.clear()
    wout = wt.nodes.new("ShaderNodeOutputWorld")
    tc = wt.nodes.new("ShaderNodeTexCoord")
    direction = vnode(wt, "NORMALIZE", tc.outputs["Generated"])
    dx, dy, dz = xyz(wt, direction)
    h = mnode(wt, "MAXIMUM", dz, 0.0)                    # below the horizon = horizon haze

    grad = wt.nodes.new("ShaderNodeValToRGB")
    els = grad.color_ramp.elements
    els[0].position, els[0].color = 0.0, (*SKY_HORIZON, 1)
    els[1].position, els[1].color = 1.0, (*SKY_ZENITH, 1)
    for pos, col in ((0.12, (0.45, 0.68, 1.0)), (0.45, (0.12, 0.38, 0.95))):
        e = els.new(pos)
        e.color = (*col, 1)
    wt.links.new(h, grad.inputs["Fac"])

    # clouds: noise projected onto a flat cloud layer, thinning out towards the horizon
    flat = wt.nodes.new("ShaderNodeCombineXYZ")
    spread = mnode(wt, "DIVIDE", 0.6, mnode(wt, "ADD", h, 0.12))
    wt.links.new(mnode(wt, "MULTIPLY", dx, spread), flat.inputs["X"])
    wt.links.new(mnode(wt, "MULTIPLY", dy, spread), flat.inputs["Y"])
    clouds = node(wt, "ShaderNodeTexNoise", Scale=CLOUD_SCALE, Detail=8.0, Roughness=0.6)
    wt.links.new(flat.outputs[0], clouds.inputs["Vector"])
    puffs = node(wt, "ShaderNodeMapRange", From_Min=1.0 - CLOUD_COVER, From_Max=1.0 - CLOUD_COVER + 0.2,
                 To_Min=0.0, To_Max=0.9)
    wt.links.new(clouds.outputs["Fac"], puffs.inputs["Value"])
    fade = node(wt, "ShaderNodeMapRange", From_Min=0.0, From_Max=0.2, To_Min=0.0, To_Max=1.0)
    wt.links.new(dz, fade.inputs["Value"])
    cover = mnode(wt, "MULTIPLY", puffs.outputs["Result"], fade.outputs["Result"])
    sky = vnode(wt, "ADD", grad.outputs["Color"],
                vnode(wt, "SCALE", vnode(wt, "SUBTRACT", (1.0, 0.97, 0.94), grad.outputs["Color"]), scale=cover))

    # sun: soft glow plus a hot disc
    dot = wt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    wt.links.new(direction, dot.inputs[0])
    dot.inputs[1].default_value = sun_dir
    facing = mnode(wt, "MAXIMUM", dot.outputs["Value"], 0.0)
    glow = mnode(wt, "ADD", mnode(wt, "MULTIPLY", mnode(wt, "POWER", facing, 300.0), 2.0),
                 mnode(wt, "MULTIPLY", mnode(wt, "POWER", facing, 20000.0), 40.0))
    sky = vnode(wt, "ADD", sky, vnode(wt, "SCALE", (1.0, 0.85, 0.6), scale=glow))

    # light from below the horizon = dim bounce off the dusty ground
    below = node(wt, "ShaderNodeMapRange", From_Min=-0.04, From_Max=0.01, To_Min=1.0, To_Max=0.0)
    wt.links.new(dz, below.inputs["Value"])
    lit = grad.outputs["Color"]
    lit = vnode(wt, "ADD", lit, vnode(wt, "SCALE", vnode(wt, "SUBTRACT", (0.12, 0.08, 0.05), lit),
                                         scale=below.outputs["Result"]))

    seen = node(wt, "ShaderNodeBackground", Strength=1.2)              # what the camera sees
    wt.links.new(sky, seen.inputs["Color"])
    light = node(wt, "ShaderNodeBackground", Strength=SKY_LIGHT)       # what lights the scene
    wt.links.new(lit, light.inputs["Color"])
    split = wt.nodes.new("ShaderNodeMixShader")
    wt.links.new(wt.nodes.new("ShaderNodeLightPath").outputs["Is Camera Ray"], split.inputs["Fac"])
    wt.links.new(light.outputs[0], split.inputs[1])
    wt.links.new(seen.outputs[0], split.inputs[2])
    wt.links.new(split.outputs[0], wout.inputs["Surface"])
    scene.world = world

    # stronger contrast: bright sunlit towers and desert against deep slum shadow
    try:
        scene.view_settings.look = CONTRAST_LOOK
    except TypeError:                                    # look not available in this version
        pass

    # bloom only on really bright things in daylight (sun glints, neon in the gloom)
    tree = getattr(scene, "compositing_node_group", None) or scene.node_tree
    for n in tree.nodes:
        if n.bl_idname == "CompositorNodeGlare":
            if "Threshold" in n.inputs:
                n.inputs["Threshold"].default_value = 2.0
            elif hasattr(n, "threshold"):
                n.threshold = 2.0


if DAYTIME:
    apply_daytime()

# show the city nicely if Blender is open with a window
if bpy.context.screen:
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            area.spaces[0].clip_end = 25000

print(f"[city] {len(buildings)} slum buildings, {len(towers)} towers, "
      f"{len([o for o in bpy.data.objects if o.type == 'LIGHT'])} lights, {len(bpy.data.objects)} objects")

if SAVE_BLEND:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT_DIR, "cyberpunk_city.blend"))

if RENDER_ON_RUN:
    # each shot gets its own volume range so the smog is sampled where the camera looks
    for c, fname in ((cam_street, "render_street.png"), (cam_wide, "render_wide.png")):
        scene.camera = c
        ee.volumetric_start, ee.volumetric_end = volume_range(c)
        scene.render.filepath = os.path.join(OUT_DIR, fname)
        print(f"[city] rendering {fname} ...")
        bpy.ops.render.render(write_still=True)
    scene.camera = cam_street
    ee.volumetric_start, ee.volumetric_end = volume_range(cam_street)
    if RENDER_ALL_VIEWS:
        render_views(os.path.join(OUT_DIR, "views"))
    print(f"[city] done - renders saved in {OUT_DIR}")
