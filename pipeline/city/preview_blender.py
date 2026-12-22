"""Runs inside Blender: load the flattened mesh, light it with the world sun and sky, render every view."""
import json
import math
import sys
import tomllib
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

npz, views, out, size, samples = sys.argv[sys.argv.index("--") + 1:]
pipe = Path(__file__).resolve().parents[1]
world = tomllib.loads((pipe / "world.toml").read_text())
_table = tomllib.loads((pipe / "materials.toml").read_text())
lib, TINT = _table["material"], _table.get("tint", {})

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "METAL"
prefs.get_devices()
for d in prefs.devices:
    d.use = d.type == "METAL"
scene.cycles.device = "GPU"
scene.cycles.samples = int(samples)
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 6
scene.render.resolution_x, scene.render.resolution_y = map(int, size.split("x"))
scene.render.image_settings.file_format = "JPEG"
scene.render.image_settings.quality = 92
scene.view_settings.view_transform = "AgX"
scene.view_settings.exposure = 0.0

# --- look of each material: albedo, roughness, pattern, pattern size, bump, metallic. A stand-in for the real library. ---
LOOK = {
    "render_white": ((.74, .735, .71), .85, "noise", .5, .25), "render_warm": ((.73, .70, .63), .9, "noise", .4, .35), "precast_white": ((.70, .695, .67), .7, "noise", .8, .12),
    "concrete_raw": ((.44, .43, .40), .8, "noise", .5, .3), "concrete_screed": ((.47, .46, .43), .8, "noise", .6, .15), "gravel_roof": ((.46, .44, .40), .95, "voronoi", .035, 1.0),
    "membrane_white": ((.62, .62, .60), .55, "seams", 1.5, .05), "bitumen_mineral": ((.20, .20, .20), .9, "seams", 1.0, .3), "paver_roof": ((.50, .48, .44), .85, "grid", .5, .4),
    "asphalt": ((.10, .10, .10), .85, "voronoi", .012, .5), "calcada": ((.55, .53, .48), .6, "voronoi", .06, .5), "granite_kerb": ((.42, .41, .39), .7, "noise", .02, .2),
    "tile_white_glazed": ((.72, .73, .72), .15, "grid", .14, .3), "enamel_white": ((.76, .765, .76), .3, None, 1, 0), "galvanised": ((.52, .53, .54), .45, "noise", .06, .05, .8),
    "steel_painted_white": ((.72, .72, .70), .4, None, 1, 0), "steel_painted_dark": ((.055, .06, .065), .45, None, 1, 0), "aluminium_brushed": ((.6, .6, .6), .35, None, 1, 0, .9),
    "rust": ((.20, .10, .055), .85, "noise", .05, .3), "copper_patina": ((.23, .40, .34), .7, "noise", .2, .1), "timber_oak": ((.42, .29, .17), .5, "grain", .05, .1),
    "timber_deck": ((.36, .31, .25), .8, "planks", .12, .4), "plywood_form": ((.45, .33, .18), .7, "grain", .3, .1), "terrazzo": ((.60, .58, .54), .3, "voronoi", .02, 0),
    "plasterboard": ((.72, .71, .68), .8, None, 1, 0), "ceiling_tile": ((.68, .68, .66), .95, "grid", .6, .2), "carpet_office": ((.13, .145, .16), 1, "noise", .01, .3),
    "rubber_floor": ((.05, .05, .05), .8, None, 1, 0), "plastic_white": ((.68, .68, .65), .45, None, 1, 0), "soil": ((.12, .085, .055), 1, "noise", .05, 1), "fabric_awning": ((.6, .55, .45), .9, None, 1, 0),
    "brick_common": ((.38, .20, .13), .9, "brick", .25, .5), "solar_glass": ((.012, .016, .035), .1, None, 1, 0), "ballast_rail": ((.30, .28, .25), .95, "voronoi", .05, 1),
    "foliage": ((.10, .115, .055), .7, "noise", .05, 0), "bark": ((.22, .18, .14), .9, "noise", .05, .6), "terracotta": ((.40, .26, .19), .85, "noise", .1, .2), "paint_colour": ((.5, .5, .5), .4, None, 1, 0),
}


def material(name):
    m = bpy.data.materials.new(name)
    t = m.node_tree
    N, L = t.nodes, t.links
    bsdf = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    outn = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    attr = N.new("ShaderNodeAttribute")
    attr.attribute_name = "masks"
    rnd = N.new("ShaderNodeAttribute")
    rnd.attribute_name = "rnd"
    if name.startswith("glass"):
        tr, gl, mix, fr, dark, mix2 = (N.new(k) for k in ("ShaderNodeBsdfTransparent", "ShaderNodeBsdfGlossy", "ShaderNodeMixShader", "ShaderNodeFresnel", "ShaderNodeBsdfDiffuse", "ShaderNodeMixShader"))
        gl.inputs["Roughness"].default_value = .01
        fr.inputs["IOR"].default_value = 1.75 if name == "glass_facade" else 1.5
        if name == "glass_facade":
            ramp = N.new("ShaderNodeValToRGB")  # some rooms have pale curtains or blinds down
            ramp.color_ramp.interpolation = "CONSTANT"
            ramp.color_ramp.elements[0].color = (.012, .015, .018, 1)
            ramp.color_ramp.elements[1].position = .72
            ramp.color_ramp.elements[1].color = (.30, .29, .26, 1)
            L.new(rnd.outputs["Fac"], ramp.inputs[0])
            L.new(ramp.outputs[0], dark.inputs["Color"])
        base = dark if name == "glass_facade" else tr
        L.new(fr.outputs[0], mix.inputs[0])
        L.new(base.outputs[0], mix.inputs[1])
        L.new(gl.outputs[0], mix.inputs[2])
        L.new(mix.outputs[0], outn.inputs["Surface"])
        return m
    col, rough, pat, scale, bump, *metal = LOOK[name]
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal[0] if metal else 0
    uv = N.new("ShaderNodeUVMap")
    uv.uv_map = "metres"
    sep = N.new("ShaderNodeSeparateColor")
    L.new(attr.outputs["Color"], sep.inputs[0])
    val = None
    if pat in ("noise", "grain"):
        x = N.new("ShaderNodeTexNoise")
        x.inputs["Scale"].default_value = 1 / scale
        x.inputs["Detail"].default_value = 6
        if pat == "grain":
            mp = N.new("ShaderNodeMapping")
            mp.inputs["Scale"].default_value = (1, .06, 1)
            L.new(uv.outputs[0], mp.inputs[0])
            L.new(mp.outputs[0], x.inputs["Vector"])
        val = x.outputs[0]
    elif pat == "voronoi":
        x = N.new("ShaderNodeTexVoronoi")
        x.feature = "DISTANCE_TO_EDGE" if name == "calcada" else "F1"
        x.inputs["Scale"].default_value = 1 / scale
        val = x.outputs["Distance"]
    elif pat in ("grid", "brick", "seams", "planks"):
        x = N.new("ShaderNodeTexBrick")
        x.offset = .5 if pat in ("brick", "planks") else 0
        x.inputs["Scale"].default_value = 1
        x.inputs["Brick Width"].default_value = {"planks": 2.4}.get(pat, scale)
        x.inputs["Row Height"].default_value = {"brick": .07, "seams": 12, "planks": scale}.get(pat, scale)
        x.inputs["Mortar Size"].default_value = {"brick": .008, "seams": .02, "planks": .006}.get(pat, .004)
        x.inputs["Color1"].default_value = (1, 1, 1, 1)
        x.inputs["Color2"].default_value = (.8, .8, .8, 1)
        x.inputs["Mortar"].default_value = (.25, .25, .25, 1)
        if pat == "planks":
            mp = N.new("ShaderNodeMapping")
            mp.inputs["Rotation"].default_value = (0, 0, math.pi / 2)
            L.new(uv.outputs[0], mp.inputs[0])
            L.new(mp.outputs[0], x.inputs["Vector"])
        val = x.outputs["Color"]
    if val and not x.inputs["Vector"].is_linked:
        L.new(uv.outputs[0], x.inputs["Vector"])

    def math_(op, a, b):
        n = N.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L.new(v, n.inputs[i])
        return n.outputs[0]

    # Slow blotches stop flat paint from reading as plastic; the per-element random shifts tone between castings.
    blot = N.new("ShaderNodeTexNoise")
    blot.inputs["Scale"].default_value = .35
    blot.inputs["Detail"].default_value = 5
    geo = N.new("ShaderNodeNewGeometry")
    L.new(geo.outputs["Position"], blot.inputs["Vector"])
    tone = math_("ADD", math_("MULTIPLY", blot.outputs[0], .22), math_("MULTIPLY", rnd.outputs["Fac"], .10))
    tone = math_("ADD", tone, .82)
    if val:
        tone = math_("MULTIPLY", tone, math_("ADD", math_("MULTIPLY", val, .3 if pat != "noise" else .16), .78 if pat != "noise" else .9))
    streak = N.new("ShaderNodeTexNoise")
    mp = N.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (9, .5, 1)
    L.new(uv.outputs[0], mp.inputs[0])
    L.new(mp.outputs[0], streak.inputs["Vector"])
    streak.inputs["Detail"].default_value = 4
    g = math_("MULTIPLY", sep.outputs[1], math_("ADD", math_("MULTIPLY", streak.outputs[0], 1.4), .1))
    mixc = N.new("ShaderNodeMix")
    mixc.data_type = "RGBA"
    L.new(math_("MINIMUM", g, .75), mixc.inputs["Factor"])
    a, bb = [i for i in mixc.inputs if i.type == "RGBA"]
    sc = N.new("ShaderNodeVectorMath")
    sc.operation = "SCALE"
    sc.inputs[0].default_value = col
    L.new(tone, sc.inputs["Scale"])
    if name in TINT:  # one hue per element from the shared palette
        pal = N.new("ShaderNodeValToRGB")
        pal.color_ramp.interpolation = "CONSTANT"
        hues = TINT[name]
        while len(pal.color_ramp.elements) < len(hues):
            pal.color_ramp.elements.new(len(pal.color_ramp.elements) / len(hues))
        for i, hx in enumerate(hues):
            c = [int(hx[k:k + 2], 16) / 255 for k in (1, 3, 5)]
            pal.color_ramp.elements[i].position = i / len(hues)
            pal.color_ramp.elements[i].color = (*(((v + .055) / 1.055) ** 2.4 if v > .04 else v / 12.92 for v in c), 1)
        L.new(rnd.outputs["Fac"], pal.inputs[0])
        L.new(pal.outputs[0], sc.inputs[0])
    L.new(sc.outputs[0], a)
    bb.default_value = (col[0] * .36, col[1] * .34, col[2] * .29, 1)
    L.new(next(o for o in mixc.outputs if o.type == "RGBA"), bsdf.inputs["Base Color"])
    if bump and val:
        bm = N.new("ShaderNodeBump")
        bm.inputs["Strength"].default_value = min(1, bump)
        bm.inputs["Distance"].default_value = .01
        L.new(val, bm.inputs["Height"])
        L.new(bm.outputs[0], bsdf.inputs["Normal"])
    return m


d = np.load(npz)
F, M = d["F"].astype(np.int32), d["M"]
me = bpy.data.meshes.new("world")
me.vertices.add(len(d["P"]))
me.vertices.foreach_set("co", d["P"].astype(np.float32).ravel())
me.loops.add(F.size)
me.loops.foreach_set("vertex_index", F.ravel())
me.polygons.add(len(F))
me.polygons.foreach_set("loop_start", np.arange(0, F.size, 3, dtype=np.int32))
used = sorted(set(np.unique(M).tolist()))
slot = np.zeros(256, np.int32)
for k, i in enumerate(used):
    me.materials.append(material(next(m["name"] for m in lib if m["id"] == i)))
    slot[i] = k
me.polygons.foreach_set("material_index", slot[M[F[:, 0]]])
me.uv_layers.new(name="metres").data.foreach_set("uv", d["T"][F.ravel()].astype(np.float32).ravel())
at = me.attributes.new("masks", "FLOAT_COLOR", "POINT")
at.data.foreach_set("color", d["C"].astype(np.float32).ravel())
at = me.attributes.new("rnd", "FLOAT", "POINT")
at.data.foreach_set("value", d["C"][:, 2].astype(np.float32).copy())
me.update(calc_edges=True)
me.normals_split_custom_set_from_vertices(d["N"].astype(np.float32))
scene.collection.objects.link(bpy.data.objects.new("world", me))

az, el = math.radians(world["sun"]["azimuth_deg"]), math.radians(world["sun"]["elevation_deg"])
w = bpy.data.worlds.new("sky")
scene.world = w
w.use_nodes = True
sky = w.node_tree.nodes.new("ShaderNodeTexSky")
kinds = [i.identifier for i in sky.bl_rna.properties["sky_type"].enum_items]
sky.sky_type = next(k for k in ("MULTIPLE_SCATTERING", "NISHITA", "HOSEK_WILKIE") if k in kinds)
# The sky model carries its own sun, which keeps the ratio of sunlight to skylight physical.
sky.sun_disc = True
sky.sun_size = math.radians(world["sun"]["angular_diameter_deg"])
sky.altitude = world["site"]["altitude_m"]
sky.sun_elevation = el
sky.sun_rotation = az
bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs["Strength"].default_value = .055
w.node_tree.links.new(sky.outputs[0], bg.inputs[0])

cam = bpy.data.cameras.new("cam")
co = bpy.data.objects.new("cam", cam)
scene.collection.objects.link(co)
scene.camera = co
cam.clip_start, cam.clip_end = .05, 20000
for v in json.loads(Path(views).read_text()):
    y, p = math.radians(v["yaw"]), math.radians(v["pitch"])
    co.location = v["eye"]
    co.rotation_euler = Vector((math.cos(y) * math.cos(p), math.sin(y) * math.cos(p), math.sin(p))).to_track_quat("-Z", "Y").to_euler()
    cam.angle = math.radians(v.get("fov", 84))
    scene.render.filepath = str(Path(out) / f"{v['name']}.jpg")
    bpy.ops.render.render(write_still=True)
    print("rendered", v["name"], flush=True)
