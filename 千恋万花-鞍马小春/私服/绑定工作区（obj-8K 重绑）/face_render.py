"""face_render.py — 面部演示的渲染口径单源（2026-12-05）

为什么存在：`face_one.py` / `face_states.py` 各自抄了一份场景架设（引擎、分辨率、
世界色、正交相机、姿势清零）。分叉已经出过一次事——两边都漏了
`view_settings.view_transform = "Standard"`，于是渲染用 Filmic，实测配平的卡片颜色全部
偏色，卡片和皮肤差 0.04 以上，"边缘一圈浅描边"查了两轮才发现是渲染口径不是材质。

口径（改这里就全改，不要在调用脚本里再抄）：
- EEVEE、640²、Standard 视图变换（颜色配平都按这条标定，换它等于换尺子）
- 世界色 (0.66, 0.66, 0.68)、强度 1.3
- 正交相机 ortho_scale 0.30，目标 (0, 0, 0.90)，相机 (0, −1.2, 0.90) + TRACK_TO

用法：
    import face_render
    scene, parts = face_render.setup(blend)          # 开文件 + 架场景
    face_render.set_keys(parts, blink=1.0)           # 每态先把所有键清零再设值
    face_render.render(scene, "/path/out.png")
"""
import os
import sys

import bpy

RES = 640
ORTHO = 0.30
TARGET = (0.0, 0.0, 0.90)
CAM = (0.0, -1.2, 0.90)
WORLD = (0.66, 0.66, 0.68)
STRENGTH = 1.3


def setup(blend, res=RES):
    """开 .blend 并架好渲染场景；返回 (scene, 参与渲染的 mesh 列表)。"""
    bpy.ops.wm.open_mainfile(filepath=blend)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = res
    scene.render.resolution_y = res
    scene.view_settings.view_transform = "Standard"

    w = bpy.data.worlds[0] if bpy.data.worlds else bpy.data.worlds.new("W")
    scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (*WORLD, 1)
    bg.inputs[1].default_value = STRENGTH

    camd = bpy.data.cameras.new("C")
    cam = bpy.data.objects.new("C", camd)
    scene.collection.objects.link(cam)
    scene.camera = cam
    camd.type = "ORTHO"
    camd.ortho_scale = ORTHO
    tgt = bpy.data.objects.new("T", None)
    scene.collection.objects.link(tgt)
    tgt.location = TARGET
    con = cam.constraints.new("TRACK_TO")
    con.target = tgt
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"
    cam.location = CAM

    parts = [o for o in scene.objects
             if o.type == "MESH" and not o.name.startswith(("WGT-", "MCH-"))]
    bpy.context.view_layer.update()
    return scene, parts


def set_keys(parts, **kw):
    """先把所有形态键清零，再按 kw 设值。**每态都要调**——
    不先清零会把上一态的键值带过来（"圆口"里混着上一步的 blink_half，眼睛白一片）。"""
    for o in parts:
        sk = o.data.shape_keys
        if not sk:
            continue
        for kb in sk.key_blocks:
            kb.value = kw.get(kb.name, 0.0)
    bpy.context.view_layer.update()


def render(scene, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
