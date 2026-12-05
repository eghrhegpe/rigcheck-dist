"""面部形态键演示：渲染中性/半闭/闭眼/张嘴/微笑/圆口（可加挑眉）。

跑法：
    blender -b --factory-startup --python face_states.py -- <split.blend> <outdir>

**坑（2026-12-05 实测）**：每态必须先把所有键清零再设值。否则上一态的键值会带到下一态，
渲染出来的"圆口"其实是"圆口 + 上一步的 blink_half"，眼睛白一片，看着像卡片坏了。
"""
import os
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
blend, outdir = argv[0], argv[1]
os.makedirs(outdir, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=blend)
scene = bpy.context.scene
parts = [o for o in scene.objects if o.type == "MESH" and not o.name.startswith(("WGT-", "MCH-"))]

scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x = 640
scene.view_settings.view_transform = "Standard"
scene.render.resolution_y = 640
w = bpy.data.worlds[0] if bpy.data.worlds else bpy.data.worlds.new("W")
scene.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.66, 0.66, 0.68, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 1.3

camd = bpy.data.cameras.new("C")
cam = bpy.data.objects.new("C", camd)
scene.collection.objects.link(cam)
scene.camera = cam
camd.type = "ORTHO"
camd.ortho_scale = 0.30
tgt = bpy.data.objects.new("T", None)
scene.collection.objects.link(tgt)
tgt.location = (0, 0, 0.90)
con = cam.constraints.new("TRACK_TO")
con.target = tgt
con.track_axis = "TRACK_NEGATIVE_Z"
con.up_axis = "UP_Y"
cam.location = (0.0, -1.2, 0.90)

STATES = {
    "face_neutral": {},
    "face_half": {"blink_half": 1.0},
    "face_blink": {"blink": 1.0},
    "face_open": {"open": 1.0},
    "face_smile": {"smile": 1.0},
    "face_o": {"o": 1.0},
}


def setkeys(**kw):
    for o in parts:
        sk = o.data.shape_keys
        if not sk:
            continue
        for kb in sk.key_blocks:
            kb.value = kw.get(kb.name, 0.0)


bpy.context.view_layer.update()
for name, kw in STATES.items():
    setkeys(**kw)
    bpy.context.view_layer.update()
    scene.render.filepath = os.path.join(outdir, name + ".png")
    bpy.ops.render.render(write_still=True)
print("FACEDEMO_OK")
