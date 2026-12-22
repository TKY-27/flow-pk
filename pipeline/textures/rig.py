"""Blender side of the evidence sheets. Run by sheet.py: blender -b --factory-startup -P rig.py -- jobs.json"""
import json
import math
import sys
import tomllib

import bpy

job = json.load(open(sys.argv[sys.argv.index("--") + 1]))
world_cfg = tomllib.load(open(job["world"], "rb"))
scene = bpy.context.scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)

scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "METAL"
prefs.get_devices()
for dev in prefs.devices:
    dev.use = dev.type == "METAL"
cy = scene.cycles
cy.device = "GPU"
cy.samples = job["samples"]
cy.use_adaptive_sampling = False
cy.use_denoising = True
cy.denoiser = "OPENIMAGEDENOISE"
cy.denoising_prefilter = "ACCURATE"
cy.max_bounces = 5
cy.dicing_rate = 1.0
cy.offscreen_dicing_scale = 8
scene.render.resolution_x, scene.render.resolution_y = job["size"]
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.view_settings.exposure = job["exposure"]

# The wall faces -Y. Its bearing decides how the sun rakes it. The floor uses the true sun.
sun = world_cfg["sun"]
elevation = math.radians(sun["elevation_deg"])

w = scene.world or bpy.data.worlds.new("w")
scene.world = w
nt = w.node_tree
sky = nt.nodes.new("ShaderNodeTexSky")
sky.sky_type = "MULTIPLE_SCATTERING"
sky.sun_elevation = elevation
sky.sun_size = math.radians(sun["angular_diameter_deg"])
sky.altitude = world_cfg["site"]["altitude_m"]
sky.aerosol_density = 0.6
bg = next(n for n in nt.nodes if n.type == "BACKGROUND")
nt.links.new(sky.outputs[0], bg.inputs[0])


def aim_sun(azimuth_from_minus_y_deg):
    # sun_rotation 0 puts the sun at +Y and turns clockwise seen from above
    sky.sun_rotation = math.radians(180 + azimuth_from_minus_y_deg)


def image(path, colour):
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = "sRGB" if colour else "Non-Color"
    return img


def material(m):
    mat = bpy.data.materials.new(m["name"])
    t = mat.node_tree
    N, L = t.nodes, t.links
    bsdf = next(n for n in N if n.type == "BSDF_PRINCIPLED")
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    uv = N.new("ShaderNodeUVMap")

    def tex(path, colour, tile, offset=(0, 0)):
        mp = N.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (1 / tile, 1 / tile, 1)
        mp.inputs["Location"].default_value = (offset[0], offset[1], 0)
        L.new(uv.outputs[0], mp.inputs[0])
        node = N.new("ShaderNodeTexImage")
        node.image = image(path, colour)
        node.interpolation = "Linear"
        L.new(mp.outputs[0], node.inputs[0])
        return node

    def math_node(op, a, b=None, c=None):
        n = N.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L.new(v, n.inputs[i])
        return n.outputs[0]

    colour = tex(m["albedo"], True, m["tile"]).outputs[0]
    if m.get("orm"):
        sep = N.new("ShaderNodeSeparateColor")
        L.new(tex(m["orm"], False, m["tile"]).outputs[0], sep.inputs[0])
        rough, metal = sep.outputs[1], sep.outputs[2]
        L.new(metal, bsdf.inputs["Metallic"])
    else:
        rough = tex(m["rough"], False, m["tile"]).outputs[0]
    sep = N.new("ShaderNodeSeparateColor")
    L.new(tex(m["normal"], False, m["tile"]).outputs[0], sep.inputs[0])
    nx, ny, nz = (math_node("MULTIPLY_ADD", s, 2.0, -1.0) for s in sep.outputs[:3])
    if m["displace"]:
        # geometry carries the base relief, so only the detail layer may bend the shading normal
        nx = ny = 0.0
        nz = 1.0
    if m.get("detail"):
        d = tex(m["detail"], False, m["detail_tile"], (0.37, 0.61))
        s = N.new("ShaderNodeSeparateColor")
        L.new(d.outputs[0], s.inputs[0])
        k = m.get("detail_strength", 1.0)
        nx = math_node("ADD", nx, math_node("MULTIPLY", math_node("SUBTRACT", s.outputs[0], 0.5), 2 * k))
        ny = math_node("ADD", ny, math_node("MULTIPLY", math_node("SUBTRACT", s.outputs[1], 0.5), 2 * k))
        gain = N.new("ShaderNodeVectorMath")
        gain.operation = "SCALE"
        L.new(colour, gain.inputs[0])
        L.new(math_node("MULTIPLY", s.outputs[2], 2.0), gain.inputs["Scale"])
        colour = gain.outputs[0]
        rough = math_node("ADD", rough, math_node("SUBTRACT", d.outputs[1], 0.5))
    L.new(colour, bsdf.inputs["Base Color"])
    L.new(rough, bsdf.inputs["Roughness"])
    comb = N.new("ShaderNodeCombineColor")
    for i, v in enumerate((nx, ny, nz)):
        L.new(math_node("MULTIPLY_ADD", v, 0.5, 0.5), comb.inputs[i])
    nm = N.new("ShaderNodeNormalMap")
    L.new(comb.outputs[0], nm.inputs["Color"])
    L.new(nm.outputs[0], bsdf.inputs["Normal"])
    if m["displace"]:
        disp = N.new("ShaderNodeDisplacement")
        disp.inputs["Midlevel"].default_value = 0.5
        disp.inputs["Scale"].default_value = m["relief_m"]
        L.new(tex(m["height"], False, m["tile"]).outputs[0], disp.inputs["Height"])
        L.new(disp.outputs[0], out.inputs["Displacement"])
        mat.displacement_method = "DISPLACEMENT"
    return mat


def panel(name, width, height, wall):
    me = bpy.data.meshes.new(name)
    a, b = width / 2, height / 2
    v = [(-a, 0, -b), (a, 0, -b), (a, 0, b), (-a, 0, b)] if wall else [(-a, -b, 0), (a, -b, 0), (a, b, 0), (-a, b, 0)]
    me.from_pydata(v, [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap")
    for loop, c in zip(uv.data, [(0, 0), (width, 0), (width, height), (0, height)]):
        loop.uv = c
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


cam_data = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
cam_data.clip_start = 0.01

aims = {}


def look(pos, target, hfov):
    from mathutils import Vector
    cam.location = pos
    cam.rotation_euler = (Vector(target) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
    cam_data.angle = math.radians(hfov)


ground = bpy.data.materials.new("ground")
g = next(n for n in ground.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
g.inputs["Base Color"].default_value = (0.36, 0.35, 0.33, 1)
g.inputs["Roughness"].default_value = 0.9

WALL = {  # position, target, hfov, panel width and height
    "near": ((0.12, -0.4, 1.55), (0.02, 0, 1.52), 62, 4, 4),
    "mid": ((0.3, -1.5, 1.6), (0.0, 0, 1.5), 62, 6, 6),
    "graze": ((-1.2, -0.34, 1.6), (0.9, 0.0, 1.45), 70, 9, 6),
    "far": ((1.0, -8, 1.7), (0.0, 0, 4.6), 74, 14, 12),
}
FLOOR = {
    "near": ((0, -0.18, 0.4), (0, 0.03, 0), 62, 4, 4),
    "mid": ((0, -0.7, 1.5), (0, 0.15, 0), 62, 6, 6),
    "graze": ((0, -2.0, 1.65), (0, 1.6, 0.0), 75, 14, 14),
    "far": ((0, -4.5, 6.6), (0, 0, 0), 74, 16, 16),
}

for m in job["materials"]:
    wall = m["wall"]
    mat = material(m)
    aim_sun(m.get("sun_azimuth", -52 if wall else -35))
    floor = panel("ground", 4000, 4000, False)
    floor.data.materials.append(ground)
    floor.location = (0, -2000, 0) if wall else (0, 0, -0.2)
    for view in m["views"]:
        pos, target, hfov, width, height = (WALL if wall else FLOOR)[view]
        ob = panel("panel", width, height, wall)
        if wall:
            ob.location.z = height / 2 - 0.0
        ob.data.materials.append(mat)
        if m["displace"]:
            ob.data.polygons[0].use_smooth = True
            sub = ob.modifiers.new("dice", "SUBSURF")
            sub.subdivision_type = "SIMPLE"
            sub.use_adaptive_subdivision = True
            sub.adaptive_pixel_size = 1.0
        look(pos, target, hfov)
        scene.render.filepath = f"{job['out']}/{m['name']}_{view}.png"
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(ob)
    bpy.data.objects.remove(floor)
