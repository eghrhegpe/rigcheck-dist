# -*- coding: utf-8 -*-
"""bind_obj8k.py — 用 tripo 转换件（obj + 8K atlas）从零绑骨，产出可渲的绑定工程。

为什么要有这条：dist 里的 refit 网格是另一次生成的拓扑，UV 与这份 obj 不通用；
把 8K 图迁过去只能投影，岛缝/眼睛必糊（实测）。要原生贴图，就得让**这个 obj 自己**带骨架。

与 `绑定过程石山/rig_koharu_v2.py` 的区别：
  那版把小春 v2 的 landmark 写死（身高 1.1703 的模型）；本脚本改成**全部按实测比例推导**，
  换一个生成件（如身高 1.0 的 obj-8K）也能跑。

用法（blender 无头）：
  blender -b --factory-startup --python bind_obj8k.py -- \
      --obj <obj> --out-dir <工作目录> --tag koharu_obj8k [--tex <basecolor.jpg>] [--no-glb]

产出：
  <out-dir>/bind_<tag>.blend   焊好+绑好的工程（贴图已接线并 pack）
  <out-dir>/bind_<tag>.glb     DEF 骨、4 影响
  <out-dir>/bind_<tag>.json    全部 landmark 与体检读数

已知口径：
  - 姿态假设：导入后按「身高轴 = Y」检测，自动转到 Z 上、面朝 -Y、手臂沿 ±X；
  - face 表情子树一律删（单图生成件无五官几何，见 docs/500 第四节）；
  - 关节用「手臂 y 厚度剖面」定 x（袖筒鼓→前臂细→手），比按身高硬套准（docs/500 第三节）。
"""
import bpy
import bmesh
import math
import json
import os
import sys

import numpy as np
from mathutils import Matrix, Vector

RATIO = {  # 以身高为 1 的躯干/腿比例（源自 docs/500 小春 v2 实测，1.1703m 身高折算）
    "hip": 0.4016, "waist": 0.4785, "chest": 0.5640, "chest_hi": 0.6494,
    "neck_base": 0.7348, "neck_top": 0.7605,
    "knee": 0.2307, "ankle": 0.0513,
    "hip_x": 0.0427, "knee_x": 0.0444, "ankle_x": 0.0444,
}


OUT_PNG_DIR = {"p": "."}


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    a = {"glb": True, "tex": None, "split": False}
    i = 0
    while i < len(argv):
        k = argv[i]
        if k == "--obj":
            a["obj"] = argv[i + 1]; i += 2
        elif k == "--out-dir":
            a["out_dir"] = argv[i + 1]; i += 2
        elif k == "--tag":
            a["tag"] = argv[i + 1]; i += 2
        elif k == "--tex":
            a["tex"] = argv[i + 1]; i += 2
        elif k == "--weights-from":
            a["weights_from"] = argv[i + 1]; i += 2
        elif k == "--split":
            a["split"] = True; i += 1
        elif k == "--no-glb":
            a["glb"] = False; i += 1
        else:
            i += 1
    for r in ("obj", "out_dir", "tag"):
        if r not in a:
            raise SystemExit(f"缺参数 --{r.replace('_', '-')}")
    os.makedirs(a["out_dir"], exist_ok=True)
    return a


def log(msg):
    print(f"[B8K] {msg}", flush=True)


def import_and_canonicalize(path):
    """导入 → 合并 → 转到工程标准：Z 上、面朝 -Y、手臂沿 ±X，脚踩 z=0。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.obj_import(filepath=path)
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    m = bpy.context.object
    m.name = "body"
    # obj 导入器会按自己的轴约定给对象加旋转（导出是 Z-up、导入按 Y-up），先烘进数据再说
    print(f"[B8K] 导入后 body.rot={[round(x,3) for x in m.rotation_euler]}", flush=True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    def data_co():
        arr = np.empty(len(m.data.vertices) * 3)
        m.data.vertices.foreach_get("co", arr)
        return arr.reshape(-1, 3)

    co = data_co()
    dims = co.max(axis=0) - co.min(axis=0)
    up = int(np.argmax(dims))
    log(f"导入 dims={np.round(dims, 4).tolist()} 身高轴={'XYZ'[up]}")
    # ① 身高轴 -> Z
    if up == 1:
        m.data.transform(Matrix(((0, 0, 1), (1, 0, 0), (0, 1, 0))).to_4x4())
    elif up == 0:
        m.data.transform(Matrix(((0, 1, 0), (0, 0, 1), (1, 0, 0))).to_4x4())
    m.data.update()
    # ② 水平面里把「臂展轴」摆到 X（剩下的深度轴自然落在 Y）
    co = data_co()
    dx = co[:, 0].max() - co[:, 0].min()
    dy = co[:, 1].max() - co[:, 1].min()
    if dy > dx:
        m.data.transform(Matrix.Rotation(np.pi / 2, 4, "Z"))
        m.data.update()
        log("绕 Z 转 90°：臂展轴摆到 X")
    # ③ 朝向：脚（z 最低 6% 身高）在前后方向的伸出量 = 脚尖方向
    co = data_co()
    H0 = co[:, 2].max() - co[:, 2].min()
    feet = co[co[:, 2] < co[:, 2].min() + 0.06 * H0]
    y_lo, y_hi = float(feet[:, 1].min()), float(feet[:, 1].max())
    log(f"脚部 y 范围 [{y_lo:.3f}, {y_hi:.3f}]（伸出更大的一侧=脚尖）")
    if abs(y_hi) > abs(y_lo):
        m.data.transform(Matrix.Rotation(np.pi, 4, "Z"))
        m.data.update()
        log("脚尖在 +Y → 绕 Z 翻 180°（脸朝 -Y）")
    # ④ 落地 + 水平居中
    co = data_co()
    dxc = (co[:, 0].min() + co[:, 0].max()) / 2
    dyc = (co[:, 1].min() + co[:, 1].max()) / 2
    m.data.transform(Matrix.Translation((-dxc, -dyc, -co[:, 2].min())))
    m.data.update()
    co = data_co()
    log(f"规范化后 dims={np.round(co.max(axis=0) - co.min(axis=0), 4).tolist()} 脚底 z={co[:, 2].min():.4f}")

    # 焊 0.1mm（生成件常有重合顶点/碎块）+ 法线一致
    bpy.context.view_layer.objects.active = m
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    nv0 = len(m.data.vertices)
    bpy.ops.mesh.remove_doubles(threshold=0.0001)
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    log(f"焊 0.1mm：顶点 {nv0} → {len(m.data.vertices)}")
    return m


def measure(m):
    co = np.empty(len(m.data.vertices) * 3)
    m.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    H = float(co[:, 2].max() - co[:, 2].min())
    info = {"height": round(H, 4),
            "arm_span": round(float(co[:, 0].max() - co[:, 0].min()), 4),
            "depth": round(float(co[:, 1].max() - co[:, 1].min()), 4),
            "verts": len(co)}

    # 手臂中轴高度 = 远端顶点（|x| > 0.8*半臂展）的 z 均值
    half = float(np.abs(co[:, 0]).max())
    far = co[np.abs(co[:, 0]) > 0.8 * half]
    arm_z = float(far[:, 2].mean())
    info["arm_axis_z"] = round(arm_z, 4)

    # 手臂 y 厚度沿 +X 的剖面：袖筒鼓 → 前臂细 → 手
    band = co[(np.abs(co[:, 2] - arm_z) < 0.03 * H / 1.17) & (co[:, 0] > 0)]
    prof = []
    for x0 in np.arange(0.0, half, 0.01 * H / 1.17):
        sel = band[np.abs(band[:, 0] - x0) < 0.006 * H / 1.17]
        if len(sel) >= 4:
            prof.append([round(float(x0), 4), round(float(np.ptp(sel[:, 1])), 4)])
    info["arm_profile"] = prof
    thick = [p[1] for p in prof]
    xs = [p[0] for p in prof]
    shoulder_x = elbow_x = wrist_x = None
    if thick:
        tmax = max(thick)
        # 腋点：厚度从躯干宽平台首次掉到 0.55*tmax 以下（袖筒与躯干之间的窄缝）
        armpit = None
        for i in range(1, len(thick)):
            if thick[i] < 0.55 * tmax:
                armpit = xs[i]
                break
        if armpit is not None:
            shoulder_x = round(armpit + 0.02 * H, 4)      # 肩关节落在袖筒鼓包内
            # 肘：袖筒钟形之后厚度首次掉到 0.45*tmax 以下（前臂细段起点）
            for i, x in enumerate(xs):
                if x > shoulder_x + 0.08 * H and thick[i] < 0.45 * tmax:
                    elbow_x = x
                    break
            if elbow_x:
                fmin = min(t for x, t in zip(xs, thick) if elbow_x <= x <= elbow_x + 0.12 * H)
                # 腕：手部（手套/手）厚度回升到前臂最细的 1.5 倍
                for i, x in enumerate(xs):
                    if x > elbow_x + 0.04 * H and thick[i] > 1.5 * fmin:
                        wrist_x = x
                        break
            if not elbow_x:
                elbow_x = round(0.45 * half, 4)
            if not wrist_x:
                wrist_x = round(0.75 * half, 4)
    info["shoulder_x"] = shoulder_x
    info["elbow_x"] = elbow_x
    info["wrist_x"] = wrist_x
    info["hand_tip_x"] = round(half, 4)

    # 颈：0.70H~0.82H 里 x 宽度最窄处
    zs = np.arange(0.70 * H, 0.82 * H, 0.01 * H)
    widths = []
    for z0 in zs:
        sel = co[np.abs(co[:, 2] - z0) < 0.005 * H]
        widths.append(float(np.ptp(sel[:, 0])) if len(sel) > 10 else 1.0)
    info["neck_z"] = round(float(zs[int(np.argmin(widths))]), 4) if widths else round(0.735 * H, 4)

    # 腿：0.28H~0.40H 内两腿内缘 → 膝内侧 x；踝 = 0.08H 处腿中心
    for tag, zc in (("knee", 0.25), ("ankle", 0.08)):
        sel = co[np.abs(co[:, 2] - zc * H) < 0.01 * H]
        if len(sel):
            left = sel[sel[:, 0] > 0]
            if len(left):
                info[f"{tag}_x"] = round(float(np.abs(left[:, 0]).mean()), 4)
    info["legs_ok"] = "knee_x" in info
    info["knee_z"] = round(0.2307 * H / 0.9995, 4)   # 与 RATIO["knee"] 同口径，按身高折算
    log(f"测量 H={info['height']} 肩x={shoulder_x} 肘x={elbow_x} 腕x={wrist_x} 颈z={info['neck_z']}")
    return co, info


def build_metarig(m, H, info):
    bpy.ops.preferences.addon_enable(module="rigify")
    bpy.ops.object.armature_human_metarig_add()
    arm = bpy.context.object
    arm.name = "Metarig"
    scale = H / max(b.tail_local.z for b in arm.data.bones)
    arm.scale = (scale,) * 3
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    arm.location = (0, 0, 0)
    bpy.context.view_layer.update()

    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones

    def subtree(root_name):
        out, stack = [], [eb[root_name]]
        while stack:
            b = stack.pop()
            for c in b.children:
                if c not in out:
                    out.append(c)
                    stack.append(c)
        return out

    face_tree = subtree("spine.006")     # 单图卡通头无五官几何 → 删表情骨

    def z(name):
        return RATIO[name] * H

    spine_chain = [("spine", z("hip"), z("waist")),
                   ("spine.001", z("waist"), z("chest")),
                   ("spine.002", z("chest"), z("chest_hi")),
                   ("spine.003", z("chest_hi"), z("neck_base"))]
    for n, z0, z1 in spine_chain:
        b = eb[n]
        b.head.z, b.tail.z = z0, z1
    eb["spine.004"].head = eb["spine.003"].tail.copy()
    eb["spine.004"].tail.z = z("neck_top") + 0.02 * H
    eb["spine.005"].head = eb["spine.004"].tail.copy()
    eb["spine.005"].tail.z = z("neck_top") + 0.045 * H
    eb["spine.006"].head = eb["spine.005"].tail.copy()
    eb["spine.006"].tail.z = H
    for b in face_tree:
        eb.remove(b)

    # 腿链（x 用实测，y 走中点）
    for side, s in (("L", 1), ("R", -1)):
        hipx = info.get("knee_x", RATIO["hip_x"] * H) * 0.96
        kneex = info.get("knee_x", RATIO["knee_x"] * H)
        ankx = info.get("ankle_x", RATIO["ankle_x"] * H)
        p = eb[f"pelvis.{side}"]
        p.head = eb["spine"].head.copy()
        p.tail = p.head + Vector((s * 0.056 * H, -0.05 * H, 0.072 * H))
        t = eb[f"thigh.{side}"]
        t.head = Vector((s * hipx, 0.010 * H, z("hip")))
        t.tail = Vector((s * kneex, -0.004 * H, z("knee")))
        sh = eb[f"shin.{side}"]
        sh.head = t.tail
        sh.tail = Vector((s * ankx, 0.010 * H, z("ankle")))
        f = eb[f"foot.{side}"]
        f.head = sh.tail
        f.tail = Vector((s * ankx, -0.043 * H, 0.017 * H))
        toe = eb[f"toe.{side}"]
        toe.head = f.tail
        toe.tail = Vector((s * ankx, -0.081 * H, 0.015 * H))
        hl = eb[f"heel.02.{side}"]
        hl.head = Vector((s * 0.027 * H, 0.036 * H, 0.0))
        hl.tail = Vector((s * 0.062 * H, 0.036 * H, 0.0))

    # 臂链（x 全用剖面实测）
    sx = info.get("shoulder_x") or 0.30 * H
    ex = info.get("elbow_x") or 0.55 * sx
    wx = info.get("wrist_x") or 0.85 * sx
    tip = info.get("hand_tip_x") or sx
    az = info["arm_axis_z"]
    for side, s in (("L", 1), ("R", -1)):
        sho = eb[f"shoulder.{side}"]
        sho.head = eb["spine.003"].tail.copy()
        sho.tail = Vector((s * sx * 0.8, -0.008 * H, az + 0.01 * H))
        ua = eb[f"upper_arm.{side}"]
        ua.head = sho.tail
        ua.tail = Vector((s * ex, -0.005 * H, az))
        fa = eb[f"forearm.{side}"]
        fa.head = ua.tail
        fa.tail = Vector((s * wx, -0.005 * H, az))
        hd = eb[f"hand.{side}"]
        hd.head = fa.tail
        hd.tail = Vector((s * tip * 0.98, -0.005 * H, az))
        # 手指链摆进手部（多为装饰，无指几何时不驱动顶点）
        fy = {"f_index": -0.010, "f_middle": -0.001, "f_ring": 0.008, "f_pinky": 0.017}
        for i, (fin, y) in enumerate(fy.items(), start=1):
            yy = y * H / 1.17
            pm = eb.get(f"palm.0{i}.{side}")
            if pm:
                pm.head = Vector((s * wx * 1.02, yy, az))
                pm.tail = Vector((s * wx * 1.05, yy, az))
            prev = pm.tail if pm else Vector((s * wx * 1.05, yy, az))
            for seg in (1, 2, 3):
                b = eb.get(f"{fin}.0{seg}.{side}")
                if b:
                    b.head = prev
                    b.tail = prev + Vector((s * 0.013 * H, 0, 0))
                    prev = b.tail
        th = eb.get(f"thumb.01.{side}")
        if th:
            th.head = Vector((s * wx * 1.01, -0.019 * H / 1.17, az - 0.008 * H))
            th.tail = Vector((s * wx * 1.08, -0.026 * H / 1.17, az - 0.012 * H))
            for seg in (2, 3):
                b = eb.get(f"thumb.0{seg}.{side}")
                if b:
                    b.head = prev_b if seg > 2 else eb[f"thumb.01.{side}"].tail
                    b.tail = b.head + Vector((s * 0.009 * H, -0.002 * H, -0.003 * H))
                    prev_b = b.tail
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    log(f"metarig 摆位完成 scale={scale:.4f}")
    return arm


def generate_and_skin(m, arm, info):
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")
    bpy.ops.pose.rigify_generate()
    rig = bpy.context.object
    rig.name = "Rig"
    bpy.ops.object.mode_set(mode="OBJECT")
    deform = sum(1 for b in rig.data.bones if b.use_deform)
    log(f"rigify 生成：骨 {len(rig.data.bones)}，deform {deform}")

    bpy.ops.object.select_all(action="DESELECT")
    m.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    print(f"[B8K] 父化前 body.rot={[round(x,3) for x in m.rotation_euler]} rigid.rot={[round(x,3) for x in rig.rotation_euler]}", flush=True)
    bpy.ops.object.parent_set(type="ARMATURE_AUTO", keep_transform=True)
    print(f"[B8K] 父化后 body.rot={[round(x,3) for x in m.rotation_euler]}", flush=True)
    bpy.context.view_layer.update()
    # 手指/palm 骨在这个「连指手套」拓扑上没有对应几何 → 关掉形变，免得把手指拉成丝
    kill_prefix = ("DEF-f_", "DEF-thumb", "DEF-palm")
    for b in rig.data.bones:
        if b.name.startswith(kill_prefix):
            b.use_deform = False
    removed = 0
    for vg in list(m.vertex_groups):
        if vg.name.startswith(kill_prefix):
            m.vertex_groups.remove(vg)
            removed += 1
    # 兜底：ARMATURE_AUTO 对孤立小件常常一个权重都不给 → 就近挂到最近 DEF 骨段
    def deform_segments():
        segs = []
        for b in rig.data.bones:
            if not b.use_deform:
                continue
            segs.append((b.name, b.head_local.copy(), b.tail_local.copy()))
        return segs
    segs = deform_segments()
    unweighted_idx = [v.index for v in m.data.vertices
                      if sum(1 for g in v.groups if g.weight > 0.001) == 0]
    if unweighted_idx and segs:
        groups = {g.index: g.name for g in m.vertex_groups}
        name2idx = {g.name: g.index for g in m.vertex_groups}
        for idx in unweighted_idx:
            p = m.data.vertices[idx].co
            best, bd = None, 1e9
            for name, h, t in segs:
                ab = t - h
                L2 = ab.length_squared or 1e-9
                u = max(0.0, min(1.0, (p - h).dot(ab) / L2))
                d = (p - (h + ab * u)).length
                if d < bd:
                    bd, best = d, name
            if best:
                g = m.vertex_groups.get(best) or m.vertex_groups.new(name=best)
                g.add([idx], 1.0, "REPLACE")
        print(f"[B8K] 兜底补权重：{len(unweighted_idx)} 个孤立顶点挂到最近骨", flush=True)

    # 头部区独立件（双马尾/发饰/耳）全部刚性挂到 head 骨，避免被手臂骨拉走
    H_ = max(v.co.z for v in m.data.vertices)
    head_bone = next((b.name for b in rig.data.bones if b.name == "DEF-spine.006"), None)
    if head_bone:
        hg = m.vertex_groups.get(head_bone) or m.vertex_groups.new(name=head_bone)
        # 连通块划分（只按顶点邻接，比 bmesh 快且够用）
        adj = {i: set() for i in range(len(m.data.vertices))}
        for e in m.data.edges:
            a, b = e.vertices
            adj[a].add(b); adj[b].add(a)
        seen = set(); islands = []
        for v0 in range(len(m.data.vertices)):
            if v0 in seen:
                continue
            stack = [v0]; comp = []
            seen.add(v0)
            while stack:
                x = stack.pop(); comp.append(x)
                for y in adj[x]:
                    if y not in seen:
                        seen.add(y); stack.append(y)
            islands.append(comp)
        # 分区刚性规则：这些件本身是硬壳（发束/手/鞋），热权重会把它们拉成丝
        wrist = info.get("wrist_x") or 0.8 * max(abs(v.co.x) for v in m.data.vertices)
        def vg_get(name):
            return m.vertex_groups.get(name) or m.vertex_groups.new(name=name)
        def rigid_to(comp, bone):
            for vg in m.vertex_groups:
                if vg.name != bone:
                    vg.remove(comp)
            vg_get(bone).add(comp, 1.0, "REPLACE")

        rigid = 0
        n_hair = n_hand = n_foot = 0
        for comp in islands:
            zs = [m.data.vertices[i].co.z for i in comp]
            xs = [m.data.vertices[i].co.x for i in comp]
            if min(zs) > 0.78 * H_ or (max(zs) > 0.85 * H_ and (sum(zs) / len(zs)) > 0.5 * H_):
                rigid_to(comp, head_bone); rigid += len(comp); n_hair += 1
            elif min(abs(x) for x in xs) > wrist * 0.95:
                side = "L" if sum(xs) > 0 else "R"
                rigid_to(comp, f"DEF-hand.{side}"); rigid += len(comp); n_hand += 1
            elif max(zs) < 0.12 * H_:
                side = "L" if sum(xs) > 0 else "R"
                rigid_to(comp, f"DEF-foot.{side}"); rigid += len(comp); n_foot += 1
        log(f"分区刚性：头 {n_hair} 件 / 手 {n_hand} 件 / 脚 {n_foot} 件，共 {rigid} 顶点")
        log(f"头部刚性挂载：{rigid} 顶点（{sum(1 for c in islands if min(m.data.vertices[i].co.z for i in c) > 0.78*H_)} 个独立件）")

    # 限 4 影响 + 归一化
    bpy.context.view_layer.objects.active = m
    bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
    bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
    bpy.ops.object.mode_set(mode="OBJECT")

    counts = [sum(1 for g in v.groups if g.weight > 0.001) for v in m.data.vertices]
    stats = {"unweighted": counts.count(0), "max_influences": max(counts),
             "over4": sum(1 for c in counts if c > 4),
             "finger_groups_removed": removed}
    log(f"权重：{stats}")
    return rig, deform, stats


def transfer_weights(m, src_blend):
    """从已调好的旧网格按同名 DEF 组迁移权重（两网格同角色，形状差 ~11mm）。"""
    import numpy as _np
    before = set(bpy.data.objects)
    with bpy.data.libraries.load(src_blend, link=False) as (data_from, data_to):
        cand = [n for n in data_from.objects if n.startswith("Koharu_")]
        if not cand:
            raise SystemExit(f"{src_blend} 里没有 Koharu_* 对象")
        data_to.objects = cand          # 全拿，再挑网格
    donor = next((o for o in data_to.objects if o and o.type == "MESH"), None)
    if donor is None:
        raise SystemExit("没挑到网格供体")
    bpy.context.scene.collection.objects.link(donor)

    def bounds(ob):
        cs = [_np.array([(ob.matrix_world @ v.co)[i] for v in ob.data.vertices]) for i in range(3)]
        return [(float(c.min()), float(c.max())) for c in cs]

    db, mb = bounds(donor), bounds(m)
    dH = db[2][1] - db[2][0]
    mH = mb[2][1] - mb[2][0]
    sc = mH / dH
    donor.scale = (sc,) * 3
    bpy.context.view_layer.update()
    db = bounds(donor)
    dx = (mb[0][0] + mb[0][1]) / 2 - (db[0][0] + db[0][1]) / 2
    dy = (mb[1][0] + mb[1][1]) / 2 - (db[1][0] + db[1][1]) / 2
    dz = mb[2][0] - db[2][0]
    donor.location = (donor.location.x + dx, donor.location.y + dy, donor.location.z + dz)
    bpy.context.view_layer.update()
    log(f"donor {donor.name} 对齐：scale={sc:.4f} dx={dx:.4f} dy={dy:.4f} dz={dz:.4f}")

    # 手写最近表面插值（DataTransfer 修饰器按层序匹配组，这里必须按组名）
    from mathutils.bvhtree import BVHTree
    from mathutils.geometry import barycentric_transform
    dm = donor.matrix_world
    dv = [dm @ v.co for v in donor.data.vertices]
    dp = [tuple(p.vertices) for p in donor.data.polygons]
    bvh = BVHTree.FromPolygons(dv, dp)
    gname = {g.index: g.name for g in donor.vertex_groups}
    dw = [{gname[g.group]: g.weight for g in v.groups if g.weight > 1e-4}
          for v in donor.data.vertices]

    for g in donor.vertex_groups:
        if m.vertex_groups.get(g.name) is None:
            m.vertex_groups.new(name=g.name)
    tgt = {g.name: g for g in m.vertex_groups}

    acc = {n: [] for n in tgt}
    hit = 0
    for vi, v in enumerate(m.data.vertices):
        p = v.co
        loc, nor, fidx, dist = bvh.find_nearest(p)
        if loc is None:
            continue
        hit += 1
        poly = dp[fidx]
        if len(poly) == 3:
            A, B, C = dv[poly[0]], dv[poly[1]], dv[poly[2]]
            bary = barycentric_transform(loc, A, B, C, Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)))
            idxs = poly
            ws = (bary.x, bary.y, bary.z)
        else:  # 四边形：按最近顶点距离加权，够用
            ds = [(loc - dv[i]).length for i in poly]
            inv = [1.0 / (d + 1e-6) for d in ds]
            tot = sum(inv)
            idxs = poly
            ws = tuple(x / tot for x in inv)
        for i, w in zip(idxs, ws):
            if w <= 1e-4:
                continue
            for name, wt in dw[i].items():
                val = wt * w
                if val > 1e-4:
                    acc[name].append((vi, val))
    for name, pairs in acc.items():
        g = tgt[name]
        # 同一顶点多次投到同一组要累加
        per = {}
        for vi, w in pairs:
            per[vi] = per.get(vi, 0.0) + w
        for vi, w in per.items():
            g.add([vi], min(w, 1.0), "REPLACE")
    log(f"权重迁移完成：{hit}/{len(m.data.vertices)} 顶点命中，组 {len(m.vertex_groups)}")

    # 供体必须彻底清掉：留着会和本体 z-fighting，渲出一身「花斑」（踩过）
    gone = 0
    for o in list(bpy.data.objects):
        if o.name.startswith("Koharu_"):
            bpy.data.objects.remove(o, do_unlink=True); gone += 1
    for me in list(bpy.data.meshes):
        if me.users == 0:
            bpy.data.meshes.remove(me)
    log(f"清理供体对象：{gone} 个")

    # 手指/palm 组并回 hand（骨架里这些骨不参与形变）
    hand_idx = {}
    for side in ("L", "R"):
        g = m.vertex_groups.get(f"DEF-hand.{side}")
        if g:
            hand_idx[side] = g.index
    moved = 0
    for vg in list(m.vertex_groups):
        nm = vg.name
        if nm.startswith(("DEF-f_", "DEF-thumb", "DEF-palm")):
            side = nm[-1]
            hi = hand_idx.get(side)
            if hi is not None:
                for v in m.data.vertices:
                    for g in v.groups:
                        if g.group == vg.index and g.weight > 0:
                            m.vertex_groups[hi].add([v.index], g.weight, "ADD")
                            moved += 1
            m.vertex_groups.remove(vg)
    log(f"手指组并回 hand：{moved} 条权重记录")


def islands_of(m):
    """连通块划分（按边）。返回 [[顶点下标...], ...]。"""
    n = len(m.data.vertices)
    adj = {i: set() for i in range(n)}
    for e in m.data.edges:
        a, b = e.vertices
        adj[a].add(b); adj[b].add(a)
    seen, out = set(), []
    for v0 in range(n):
        if v0 in seen:
            continue
        st, comp = [v0], []
        seen.add(v0)
        while st:
            x = st.pop(); comp.append(x)
            for y in adj[x]:
                if y not in seen:
                    seen.add(y); st.append(y)
        out.append(comp)
    return out


def strip_side_bleed(m, info, margin=0.02):
    """清掉左右串权重：|x| > margin·H 的顶点不许带对侧 .L/.R 组。

    跨对称供体做最近表面迁移时，靠近中线的脚/腿会把左右两只骨一起拉上，
    抬一只脚就被撕成两半。这里按顶点 x 符号硬切，再归一化。
    """
    import re
    side_re = {"R": re.compile(r"\.R(\.\d+)?$"), "L": re.compile(r"\.L(\.\d+)?$")}
    H = info["height"]
    thr = margin * H
    stripped = 0
    for v in m.data.vertices:
        if abs(v.co.x) <= thr:
            continue
        bad = "R" if v.co.x > 0 else "L"
        kill = [g.group for g in v.groups if side_re[bad].search(m.vertex_groups[g.group].name)]
        if not kill:
            continue
        witness = max(kill, key=lambda gi: next(g.weight for g in v.groups if g.group == gi))
        wmax = next(g.weight for g in v.groups if g.group == witness)
        for gi in kill:
            m.vertex_groups[gi].remove([v.index])
        tot = sum(g.weight for g in v.groups)
        if tot > 1e-6:
            for g in v.groups:
                m.vertex_groups[g.group].add([v.index], g.weight / tot, "REPLACE")
        else:
            # 整点都挂在错侧：换成同名对侧骨，别留无权重顶点
            name = m.vertex_groups[witness].name
            if side_re["R"].search(name):
                swap = side_re["R"].sub(".L" + (name[name.index(".R") + 2:]), name)
            elif side_re["L"].search(name):
                swap = side_re["L"].sub(".R" + (name[name.index(".L") + 2:]), name)
            else:
                swap = name
            vg = m.vertex_groups.get(swap) or m.vertex_groups.new(name=swap)
            vg.add([v.index], wmax, "REPLACE")
        stripped += 1
    log(f"左右串权重清理：{stripped} 顶点")


def leg_chain_weights(m, info, rig):
    """腿按骨链 z 分段重算（thigh → thigh.001 → shin → shin.001 → foot → toe）。

    供体网格的大腿被上衣盖住，那一段皮肤拿到的多是躯干骨权重（实测 z=0.44 处
    spine 占 38%），抬腿时上半段拖在后面，膝上折出一道硬台阶。
    这里按本骨架实际骨段中心做线性过渡，并把作用域限制在「腿圆柱」内，
    避免把裙摆（同一连通块）也拉进腿链。
    """
    H = info["height"]
    leg_x = info.get("knee_x") or 0.073 * H
    radius = 0.055 * H

    def chain(side):
        names = [f"DEF-thigh.{side}", f"DEF-thigh.{side}.001", f"DEF-shin.{side}",
                 f"DEF-shin.{side}.001", f"DEF-foot.{side}", f"DEF-toe.{side}"]
        out = []
        for nm in names:
            b = rig.data.bones.get(nm)
            if b:
                out.append((nm, 0.5 * (b.head_local.z + b.tail_local.z)))
        return out

    chains = {s: chain(s) for s in ("L", "R")}
    pelvis = [("DEF-pelvis.L", 0.437), ("DEF-pelvis.R", 0.437)]
    touched = {}
    for v in m.data.vertices:
        x, y, z = v.co
        if z > 0.50 * H or abs(x) < 0.012 * H:
            continue
        side = "L" if x > 0 else "R"
        if abs(abs(x) - leg_x) > radius:
            continue
        pts = chains[side]
        if not pts or z > pts[0][1] + 0.06 * H:
            continue
        # 找相邻两段中心
        if z >= pts[0][1]:
            # 髋部：thigh 与 pelvis 过渡
            t = min(1.0, (z - pts[0][1]) / (0.05 * H))
            pairs = [(pts[0][0], 1 - t), ("DEF-pelvis.%s" % side, t * 0.8), ("DEF-spine", t * 0.2)]
        elif z <= pts[-1][1]:
            pairs = [(pts[-1][0], 1.0)]
        else:
            pairs = None
            for i in range(len(pts) - 1):
                z0, z1 = pts[i][1], pts[i + 1][1]
                if z1 <= z <= z0:
                    t = (z0 - z) / max(z0 - z1, 1e-6)
                    pairs = [(pts[i][0], 1 - t), (pts[i + 1][0], t)]
                    break
            if pairs is None:
                pairs = [(pts[-1][0], 1.0)]
        for g in list(m.vertex_groups):
            g.remove([v.index])
        for name, w in pairs:
            if w > 1e-4:
                vg = m.vertex_groups.get(name) or m.vertex_groups.new(name=name)
                vg.add([v.index], w, "REPLACE")
        touched[side] = touched.get(side, 0) + 1
    log(f"腿链重算：L {touched.get('L', 0)} / R {touched.get('R', 0)} 顶点")


def glue_accessories_to_body(m, info, small_max=700):
    """小配件（凉鞋、蝴蝶结、袖口花边）就近抄本体皮肤权重，而不是整件刚挂。

    整件刚挂会让鞋带跟着脚掌转、与跟小腿转的脚踝皮肤脱开；
    改成「每个顶点就近取本体最近顶点的权重」，鞋带自然跟着脚踝、鞋底跟着脚掌。
    """
    from mathutils.kdtree import KDTree
    isl = islands_of(m)
    big = [c for c in isl if len(c) >= small_max]
    if not big:
        log("就近抄权重：没找到本体岛，跳过")
        return
    donor_idx = [i for c in big for i in c]
    kd = KDTree(len(donor_idx))
    for k, vi in enumerate(donor_idx):
        kd.insert(m.data.vertices[vi].co, k)
    kd.balance()

    donor_w = {}
    for vi in donor_idx:
        donor_w[vi] = [(m.vertex_groups[g.group].name, g.weight)
                       for g in m.data.vertices[vi].groups if g.weight > 1e-4]

    glued = 0
    nverts = 0
    for comp in isl:
        if len(comp) >= small_max:
            continue
        # 构 KD 时排除自身岛：本体岛都更大，直接取最近本体顶点即可
        for vi in comp:
            co = m.data.vertices[vi].co
            _, k, _ = kd.find(co)
            src = donor_idx[k]
            for g in list(m.vertex_groups):
                g.remove([vi])
            for name, w in donor_w[src]:
                vg = m.vertex_groups.get(name) or m.vertex_groups.new(name=name)
                vg.add([vi], w, "REPLACE")
            nverts += 1
        glued += 1
    log(f"配件就近抄权重：{glued} 个岛 / {nverts} 顶点")


def arm_chain_weights(m, info, rig):
    """臂链按 x 分段重算权重（供体的臂几乎没权重：forearm 族 0，迁过来等于没绑）。

    分段：肩(shoulder_x) → 肘(elbow_x) → 腕(wrist_x) → 指尖；关节处 ±2cm 线性过渡。
    头部/头发件（岛内最高点 > 0.85H）不参与，避免把发束挂到手臂上。
    """
    H = info["height"]
    sx = info.get("shoulder_x") or 0.30 * H
    ex = info.get("elbow_x") or 0.55 * sx
    wx = info.get("wrist_x") or 0.85 * sx
    az = info["arm_axis_z"]

    # 岛划分，找出「头部件」
    n = len(m.data.vertices)
    adj = {i: set() for i in range(n)}
    for e in m.data.edges:
        a, b = e.vertices
        adj[a].add(b); adj[b].add(a)
    seen, islands = set(), []
    for v0 in range(n):
        if v0 in seen:
            continue
        stack, comp = [v0], []
        seen.add(v0)
        while stack:
            x = stack.pop(); comp.append(x)
            for y in adj[x]:
                if y not in seen:
                    seen.add(y); stack.append(y)
        islands.append(comp)
    head_verts = set()
    for comp in islands:
        if max(m.data.vertices[i].co.z for i in comp) > 0.85 * H:
            head_verts.update(comp)

    def vg(nm):
        return m.vertex_groups.get(nm) or m.vertex_groups.new(name=nm)

    fuse = 0.02 * H
    touched = 0
    for v in m.data.vertices:
        p = v.co
        if v.index in head_verts:
            continue
        if abs(p.z - az) > 0.09 * H:
            continue
        x = abs(p.x)
        if x < sx * 0.92:
            continue
        side = "L" if p.x > 0 else "R"
        # 分段：returns [(bone, weight)]
        if x < sx + fuse:
            t = (x - (sx - fuse)) / (2 * fuse)
            t = min(max(t, 0.0), 1.0)
            pairs = [(f"DEF-shoulder.{side}", 1 - t), (f"DEF-upper_arm.{side}", t)]
        elif x < ex - fuse:
            pairs = [(f"DEF-upper_arm.{side}", 1.0)]
        elif x < ex + fuse:
            t = (x - (ex - fuse)) / (2 * fuse)
            pairs = [(f"DEF-upper_arm.{side}", 1 - t), (f"DEF-forearm.{side}", t)]
        elif x < wx - fuse:
            pairs = [(f"DEF-forearm.{side}", 1.0)]
        elif x < wx + fuse:
            t = (x - (wx - fuse)) / (2 * fuse)
            pairs = [(f"DEF-forearm.{side}", 1 - t), (f"DEF-hand.{side}", t)]
        else:
            pairs = [(f"DEF-hand.{side}", 1.0)]
        for g in m.vertex_groups:
            g.remove([v.index])
        for name, w in pairs:
            if w > 1e-4:
                vg(name).add([v.index], w, "REPLACE")
        touched += 1
    log(f"臂链重算：{touched} 顶点（肩 {sx:.3f} 肘 {ex:.3f} 腕 {wx:.3f}）")


def attach_texture(m, tex):
    if not tex or not os.path.exists(tex):
        return None
    img = bpy.data.images.load(tex, check_existing=False)
    mat = m.data.materials[0] if m.data.materials else bpy.data.materials.new("body_mat")
    if not m.data.materials:
        m.data.materials.append(mat)
    if not mat.use_nodes:
        mat.use_nodes = True
    nt = mat.node_tree
    node = next((n for n in nt.nodes if n.type == "TEX_IMAGE"), None)
    if node is None:
        node = nt.nodes.new("ShaderNodeTexImage")
        node.location = (-420, 260)
    node.image = img
    for n in nt.nodes:
        if n.type == "BSDF_PRINCIPLED":
            for l in list(n.inputs["Base Color"].links):
                nt.links.remove(l)
            nt.links.new(node.outputs["Color"], n.inputs["Base Color"])
            n.inputs["Metallic"].default_value = 0.0
            n.inputs["Roughness"].default_value = 0.62
            for l in list(n.inputs["Normal"].links):
                nt.links.remove(l)
    img.pack()
    log(f"贴图接入并 pack：{os.path.basename(tex)} {tuple(img.size)}")
    return img


PART_LABEL = {
    "body": "躯干与腿", "skirt": "裙摆外层", "kimono": "上衣", "kimono_top": "上衣领口与胸襟",
    "obi_bow": "腰带蝴蝶结", "obi_band": "腰带", "arm": "手臂与袖（含手）",
    "hair_tail": "马尾", "hair_bun": "丸子发髻", "hair_cap": "头顶与后发", "neck_head": "颈与头",
    "face": "面部", "face_line": "五官细件", "face_detail": "五官小件",
    "brow": "眉毛", "brow_tail": "眉毛尾段", "iris": "眼珠", "lash": "睫毛线", "glint": "眼中高光",
    "eye": "眼片", "mouth": "嘴",
    "sleeve_trim": "袖口花边", "shoe": "凉鞋", "detail": "细节件", "panel": "衣片",
}


def _part_slug(d):
    """按几何 + 主导骨给连通块起语义名。d 为 bbox/质心/主导骨统计。"""
    v, z0, z1, zh = d["v"], d["z0"], d["z1"], d["z1"] - d["z0"]
    cx, cy = d["cx"], d["cy"]
    side = "L" if cx > 0 else "R"
    both = d["x0"] < -0.03 and d["x1"] > 0.03
    span = max(abs(d["x0"] - cx), abs(d["x1"] - cx))

    if z1 < 0.09:
        return "shoe", f"shoe_{side}"
    if z1 > 0.93 and abs(cx) > 0.04 and v > 400:
        return "hair_bun", f"hair_bun_{side}"
    if z0 > 0.80 or (z0 > 0.75 and z1 > 0.97):
        if v >= 1000 and d["y1"] < -0.005:
            return "face", "face"
        if v >= 1000:
            return "neck_head", "neck_head"
        if v >= 400:
            return "hair_cap", "hair_cap"
        # 眼片：横长条（宽>20mm、高<15mm）、位于眼高、偏离中线
        if 0.898 < d["cz"] < 0.920 and d["x1"] - d["x0"] > 0.020 and zh < 0.016 and 0.012 < abs(cx) < 0.055:
            return "eye", f"eye_{side}"
        # 嘴：中线、下巴上方、有明显高度
        if abs(cx) < 0.012 and 0.820 < d["cz"] < 0.858 and zh > 0.008:
            return "mouth", ("mouth_upper" if d["cz"] > 0.845 else "mouth_lower")
        if zh < 0.03 and d["y1"] < -0.03:
            return "face_line", "face_line"
        if cy < -0.02 and v >= 90:
            return "face_detail", "face_detail"
        return "detail", ("detail" if abs(cx) < 0.01 else f"detail_{side}")
    if zh < 0.05 and 0.74 < d["cz"] < 0.80 and abs(cx) > 0.05:
        return "sleeve_trim", f"sleeve_trim_{side}"
    if not both and span > 0.15:
        return "arm", f"arm_{side}"
    if not both and zh > 0.25 and z0 > 0.55:
        return "hair_tail", f"hair_tail_{side}"
    if both:
        if z0 < 0.10:
            return "body", "body"
        if zh < 0.03 and 0.64 < d["cz"] < 0.70:
            return "obi_band", "obi_band"        # 腰带本体（细薄环带）
        if z1 > 0.62 and z0 > 0.40:
            return "kimono", "kimono"          # 上衣（含前襟、腰带区）
        if z0 > 0.60:
            return "kimono_top", "kimono_top"
        if 0.38 < z0 <= 0.55:
            return "skirt", "skirt"
        return "panel", "panel"
    # 腰带结：中线附近、腰高、前后凸出（前结/后结）
    if abs(cx) < 0.06 and 0.60 < d["cz"] < 0.72 and (d["y1"] < -0.02 or d["y0"] > 0.015):
        return "obi_bow", "obi_bow"
    return "detail", f"detail_{side}"


def _refine_face_name(grp, slug, d):
    """五官小件精分类。

    这批件都在脸壳内侧（渲染时被脸片挡住，隐藏它们画面无变化），靠「只渲这 15 件 +
    按件上色」的隔离渲染逐件核对得到几何签名：
      眉毛      w≈33mm / h≈11mm，位于 z 0.901–0.913（eye_* 实为眉毛，不是眼片）
      眼珠      w≈19mm / h≈29mm（竖椭圆）
      上/下睫毛  w≈12mm / h≈2–3mm，贴在眼珠上缘 / 下缘
      眼中高光  w≈3–4mm 的小点
      眉尾      w≈11mm，在眼角外侧 x≈-0.05
    """
    x0, x1, cx = d["x0"], d["x1"], d["cx"]
    zh = d["z1"] - d["z0"]
    w = x1 - x0
    side = "L" if cx > 0 else "R"
    if grp == "eye":
        return "brow", f"brow_{side}"
    if grp != "face_line":
        return grp, slug
    if w >= 0.015 and zh >= 0.015:
        return "iris", f"iris_{side}"
    if zh <= 0.006 and w >= 0.010:
        if d["cz"] > 0.895 and cx < -0.045:
            return "brow_tail", "brow_tail_R"
        return "lash", (f"lash_upper_{side}" if d["cz"] > 0.875 else f"lash_lower_{side}")
    if w <= 0.006:
        return "glint", f"glint_{side}"
    if d["cz"] > 0.895:
        return "brow_tail", f"brow_tail_{side}"
    return grp, slug


def _part_stats(m, comp):
    co = [m.data.vertices[i].co for i in comp]
    xs = [c.x for c in co]; ys = [c.y for c in co]; zs = [c.z for c in co]
    agg = {}
    for i in comp:
        for g in m.data.vertices[i].groups:
            nm = m.vertex_groups[g.group].name
            agg[nm] = agg.get(nm, 0) + g.weight
    dom = max(agg, key=agg.get) if agg else "unweighted"
    return dict(v=len(comp), x0=min(xs), x1=max(xs), y0=min(ys), y1=max(ys),
                z0=min(zs), z1=max(zs), cx=sum(xs) / len(xs), cy=sum(ys) / len(ys),
                cz=sum(zs) / len(zs), dom=dom)


def _sample_uv(obj, target_co):
    """取 obj 上离 target_co 最近 loop 的 UV，用作卡片的纯色取样点。"""
    best, uv_best = 1e9, (0.5, 0.5)
    uv = obj.data.uv_layers.active
    for poly in obj.data.polygons:
        for li in poly.loop_indices:
            co = obj.data.vertices[obj.data.loops[li].vertex_index].co
            d = (co - target_co).length
            if d < best:
                best, uv_best = d, tuple(uv.data[li].uv)
    return uv_best


def _face_y_at(face, cx, cz, radius=0.03):
    """脸面在 (x,z) 处的前表面 y（取半径内最靠前的顶点，再往前 3mm）。"""
    ys = [v.co.y for v in face.data.vertices
          if (v.co.x - cx) ** 2 + (v.co.z - cz) ** 2 < radius ** 2]
    if not ys:
        ys = [min((v.co.y for v in face.data.vertices), default=0.0)]
    return min(ys) - 0.003


def _uv_bbox(objs):
    """一组件在 atlas 上的 UV 包围盒。"""
    u0 = v0 = 9.0
    u1 = v1 = -9.0
    for o in objs:
        if o is None or not o.data.uv_layers:
            continue
        me = o.data
        flat = [0.0] * (len(me.loops) * 2)
        me.uv_layers.active.data.foreach_get("uv", flat)
        for i in range(0, len(flat), 2):
            u, v = flat[i], flat[i + 1]
            u0, u1 = min(u0, u), max(u1, u)
            v0, v1 = min(v0, v), max(v1, v)
    if u0 > u1:
        return None
    return (u0, v0, u1, v1)


def _make_closed_patch(img, uvb, out_png, size=512, pad=0.10):
    """把眼部 UV 区块重做成「闭合眼睑」贴图（纯 numpy，Blender 自带环境没有 PIL）。

    取眼部 UV 区块（含 pad 边）→ 内矩形换成上下边缘色之间的纵向渐变（平整眼皮），
    pad 边保留原图像素。卡片贴回同一 UV 区块时外圈就是原皮肤，接缝不可见。
    """
    import numpy as np
    src = img.copy()
    src.scale(2048, 2048)
    W, H = src.size
    buf = np.empty(W * H * 4, dtype=np.float32)
    src.pixels.foreach_get(buf)
    arr = buf.reshape(H, W, 4)[::-1]     # 翻成「第 0 行 = 图像顶部」
    u0, v0, u1, v1 = uvb
    du, dv = (u1 - u0) * pad, (v1 - v0) * pad
    U0, U1 = max(0.0, u0 - du), min(1.0, u1 + du)
    V0, V1 = max(0.0, v0 - dv), min(1.0, v1 + dv)
    bx0, bx1 = int(U0 * W), max(int(U1 * W), int(U0 * W) + 2)
    by0, by1 = int((1 - V1) * H), max(int((1 - V0) * H), int((1 - V1) * H) + 2)
    patch = arr[by0:by1, bx0:bx1, :3]
    ch, cw = patch.shape[:2]
    p0 = int(ch * pad)
    band = max(1, ch // 40)
    top = patch[p0:p0 + band].reshape(-1, 3).mean(axis=0)
    bot = patch[ch - p0 - band:ch - p0].reshape(-1, 3).mean(axis=0)
    log(f"闭眼区块 {u0:.3f},{v0:.3f}->{u1:.3f},{v1:.3f} top={top[0]:.2f},{top[1]:.2f},{top[2]:.2f}")

    out = np.zeros((size, size, 3), dtype=np.float32)
    ys = np.linspace(0, 1, size, dtype=np.float32)
    k = (ys * ys * (3 - 2 * ys))[:, None, None]
    grad = top[None, None, :] * (1 - k) + bot[None, None, :] * k
    out[:] = np.repeat(grad, size, axis=1)
    # pad 边用原图（最近邻采样回填）
    yy = np.clip((np.arange(size) / (size - 1) * (ch - 1)).astype(int), 0, ch - 1)
    xx = np.clip((np.arange(size) / (size - 1) * (cw - 1)).astype(int), 0, cw - 1)
    ring = patch[yy][:, xx]
    q0 = int(size * pad)
    mask = np.ones((size, size), dtype=bool)
    mask[q0:size - q0, q0:size - q0] = False
    out[mask] = ring[mask]
    # 交接处轻微模糊，抹平硬边
    sm = out.copy()
    for _ in range(2):
        sm[1:-1, 1:-1] = (sm[1:-1, 1:-1] * 4 + sm[:-2, 1:-1] + sm[2:, 1:-1]
                          + sm[1:-1, :-2] + sm[1:-1, 2:]) / 8.0
    edge = np.zeros((size, size), dtype=bool)
    edge[q0 - 3:q0 + 3, :] = True
    edge[size - q0 - 3:size - q0 + 3, :] = True
    out[edge] = sm[edge]

    im = bpy.data.images.new(f"closed_{os.path.basename(out_png)}", size, size, alpha=False)
    rgba = np.ones((size, size, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(out, 0, 1)
    im.pixels.foreach_set(rgba[::-1].ravel())
    im.filepath_raw = out_png
    im.file_format = "PNG"
    im.save()
    im.colorspace_settings.name = "sRGB"
    bpy.data.images.remove(src)
    return im, (U0, V0, U1, V1)


def _make_patch_grid(name, x0, x1, z0, z1, face, rig, mat, uv_rect, rows=8, cols=8, off=0.0009):
    """覆盖 (x0..x1, z0..z1) 的贴脸网格，UV 铺满给的那块矩形。"""
    verts, faces, uvs = [], [], []
    for r in range(rows + 1):
        z = z0 + (z1 - z0) * r / rows
        for c in range(cols + 1):
            x = x0 + (x1 - x0) * c / cols
            verts.append((x, _face_y_near(face, x, z, off), z))
            uvs.append((uv_rect[0] + (uv_rect[2] - uv_rect[0]) * c / cols,
                        uv_rect[1] + (uv_rect[3] - uv_rect[1]) * r / rows))
    for r in range(rows):
        for c in range(cols):
            i = r * (cols + 1) + c
            faces.append((i, i + 1, i + cols + 2, i + cols + 1))
    faces = [tuple(reversed(f)) for f in faces]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    uvl = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            uvl.data[li].uv = uvs[me.loops[li].vertex_index]
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    me.materials.append(mat)
    vg = ob.vertex_groups.new(name="DEF-spine.006")
    vg.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    md = ob.modifiers.new("Armature", "ARMATURE")
    md.object = rig
    ob.parent = rig
    ob.matrix_parent_inverse = rig.matrix_world.inverted()
    return ob


def _grad_mat(name, rgb, rough=0.95, emit=0.26, top=0.80, bot=1.04):
    """带纵向明暗的肤色材质：上沿压暗（眉骨投影）、下沿略提亮，卡片的平面感就没了。"""
    mat = _flat_mat(name, rgb, rough, emit)
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (top, top, top, 1)
    ramp.color_ramp.elements[1].position = 1.0
    ramp.color_ramp.elements[1].color = (bot, bot, bot, 1)
    mix = nt.nodes.new("ShaderNodeMixRGB")
    mix.blend_type = "MULTIPLY"
    mix.inputs["Fac"].default_value = 1.0
    mix.inputs["Color1"].default_value = (*rgb, 1)
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], mix.inputs["Color2"])
    nt.links.new(mix.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def _atlas_image(part):
    """从件的材质里取那张 atlas 图（脸材质只有 Image Texture → Principled 一条链）。"""
    for m in part.data.materials:
        if m and m.use_nodes:
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image:
                    return n.image
    return None


def _skin_block_uv(img, size=1024, blk=88):
    """在 atlas 上找一块「低方差 + 够亮」的皮肤矩形，返回 UV 矩形。

    卡片直接用单色永远贴在皮肤上会有可见边；映射到一块真皮肤上，颜色/纹理就接得上。
    """
    small = img.copy()
    small.scale(size, size)
    px = list(small.pixels)
    best = None
    for gy in range(0, size - blk, blk // 2):
        for gx in range(0, size - blk, blk // 2):
            rs = gs = bs = 0.0
            mn, mx = 9.0, -9.0
            step = 8
            for yy in range(gy, gy + blk, step):
                for xx in range(gx, gx + blk, step):
                    o = (yy * size + xx) * 4
                    r, g, b = px[o], px[o + 1], px[o + 2]
                    lum = 0.299 * r + 0.587 * g + 0.114 * b
                    mn = min(mn, lum); mx = max(mx, lum)
                    rs += r; gs += g; bs += b
            n = len(range(gy, gy + blk, step)) * len(range(gx, gx + blk, step))
            lum = (0.299 * rs + 0.587 * gs + 0.114 * bs) / n
            if lum < 0.62 or (mx - mn) > 0.06:
                continue
            score = (mx - mn) + abs(lum - 0.80) * 0.5
            if best is None or score < best[0]:
                best = (score, gx / size, gy / size, (gx + blk) / size, (gy + blk) / size, lum)
    bpy.data.images.remove(small)
    if best is None:
        return None
    log(f"皮肤块 uv=({best[1]:.3f},{best[2]:.3f})-({best[3]:.3f},{best[4]:.3f}) 亮度 {best[5]:.2f}")
    return best[1:5]


def _tex_mat(name, src_mat, emit=0.30):
    """复制脸材质并加自发光（同一张图既做 Base Color 又做 Emission）——卡片贴图版。"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = None
    for n in src_mat.node_tree.nodes:
        if n.type == "TEX_IMAGE":
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = n.image
            break
    if tex is not None:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Roughness"].default_value = 0.95
    for k in ("Specular IOR Level", "Specular"):
        if k in bsdf.inputs:
            bsdf.inputs[k].default_value = 0.15
            break
    bsdf.inputs["Emission Strength"].default_value = emit
    return m


def _face_y_near(face, x, z, off=0.0010):
    """脸面在 (x,z) 处最近顶点的 y，再往镜头方向让 off。卡片逐顶点贴到脸上用。

    `_face_y_at()` 取的是半径内最靠前的顶点，逐顶点用会出阶梯；这里取最近顶点，
    配合更多环的椭圆盘就能贴合脸面的弧度，卡片自身的明暗梯度也跟着对上，边界才不显。
    """
    best_d, best_y = 1e9, 0.0
    for v in face.data.vertices:
        d = (v.co.x - x) ** 2 + (v.co.z - z) ** 2
        if d < best_d:
            best_d, best_y = d, v.co.y
    return best_y - off


def _make_card(name, cx, cz, w, h, y, uv, rig, bone="DEF-spine.006", rows=4, cols=5, curve=0.0):
    """造一张贴着脸的薄卡片（网格），UV 全取同一点 → 纯色，跟随头部骨。"""
    verts, faces = [], []
    for r in range(rows):
        for c in range(cols):
            fx = c / (cols - 1) - 0.5
            fz = r / (rows - 1) - 0.5
            x = cx + fx * w
            z = cz + fz * h
            yy = y - curve * (fx * fx)      # 中间略微前凸，避免穿模
            verts.append((x, yy, z))
    for r in range(rows - 1):
        for c in range(cols - 1):
            a = r * cols + c
            faces.append((a, a + 1, a + cols + 1, a + cols))
    faces = [tuple(reversed(f)) for f in faces]     # 法线朝 -Y（朝镜头），否则背面受光发灰
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    uvl = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            if uv_rect is None:
                uvl.data[li].uv = uv
            else:                       # 盘面 (x,z) 归一化后铺到 atlas 的矩形块上 → 带皮肤纹理而非纯色
                u0, v0, u1, v1 = uv_rect
                sx = (verts[vi][0] - (cx - w * 0.5)) / max(w, 1e-9)
                sz = (verts[vi][2] - (cz - h * 0.5)) / max(h, 1e-9)
                uvl.data[li].uv = (u0 + min(max(sx, 0.0), 1.0) * (u1 - u0),
                                   v0 + min(max(sz, 0.0), 1.0) * (v1 - v0))
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    vg = ob.vertex_groups.new(name=bone)
    vg.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    md = ob.modifiers.new("Armature", "ARMATURE")
    md.object = rig
    ob.parent = rig
    ob.matrix_parent_inverse = rig.matrix_world.inverted()
    # 材质沿用面部材质（同一张 atlas）
    face_mat = None
    for o in bpy.context.scene.objects:
        if o.name == "face" and o.data.materials:
            face_mat = o.data.materials[0]
            break
    if face_mat:
        me.materials.append(face_mat)
    return ob


def _flat_mat(name, rgb, rough=0.92, emit=0.0):
    """卡片的纯色材质：不走贴图，避免 UV 采样落到 atlas 杂色区。"""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    if emit > 0:
        bsdf.inputs["Emission Color"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
        bsdf.inputs["Emission Strength"].default_value = emit
    for k in ("Specular IOR Level", "Specular"):
        if k in bsdf.inputs:
            bsdf.inputs[k].default_value = 0.15
            break
    return m


def _make_disc(name, cx, cz, w, h, y, uv, rig, bone="DEF-spine.006", rings=3, segs=24, curve=0.0025, mat=None,
               uv_rect=None):
    """椭圆盘（眼睑/口腔卡片）：同心环 + 扇形，边缘圆润，UV 全取同一点 → 纯色。"""
    verts = [(cx, y, cz)]
    for r in range(1, rings + 1):
        rr = r / rings
        for s_i in range(segs):
            a = 2 * math.pi * s_i / segs
            x = cx + math.cos(a) * rr * w * 0.5
            z = cz + math.sin(a) * rr * h * 0.5
            yy = y - curve * (1 - rr * rr)
            verts.append((x, yy, z))
    faces = []
    for s_i in range(segs):
        faces.append((0, 1 + s_i, 1 + (s_i + 1) % segs))
    for r in range(rings - 1):
        base0 = 1 + r * segs
        base1 = 1 + (r + 1) * segs
        for s_i in range(segs):
            a = base0 + s_i
            b = base0 + (s_i + 1) % segs
            c = base1 + (s_i + 1) % segs
            d = base1 + s_i
            faces.append((a, b, c, d))
    faces = [tuple(reversed(f)) for f in faces]     # 法线朝 -Y（朝镜头），否则背面受光发灰
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    uvl = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            if uv_rect is None:
                uvl.data[li].uv = uv
            else:                       # 盘面 (x,z) 归一化后铺到 atlas 的矩形块上 → 带皮肤纹理而非纯色
                u0, v0, u1, v1 = uv_rect
                sx = (verts[vi][0] - (cx - w * 0.5)) / max(w, 1e-9)
                sz = (verts[vi][2] - (cz - h * 0.5)) / max(h, 1e-9)
                uvl.data[li].uv = (u0 + min(max(sx, 0.0), 1.0) * (u1 - u0),
                                   v0 + min(max(sz, 0.0), 1.0) * (v1 - v0))
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    vg = ob.vertex_groups.new(name=bone)
    vg.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    md = ob.modifiers.new("Armature", "ARMATURE")
    md.object = rig
    ob.parent = rig
    ob.matrix_parent_inverse = rig.matrix_world.inverted()
    if mat is not None:
        me.materials.append(mat)
    else:
        for o in bpy.context.scene.objects:
            if o.name == "face" and o.data.materials:
                me.materials.append(o.data.materials[0])
                break
    return ob


def _color_at_point(part, xyz, rad=0.02, size=1024):
    """取 part 上「几何点附近」loop 的 atlas 平均色——按位置取才对应真实皮肤色。"""
    img = None
    for m in part.data.materials:
        if m and m.use_nodes:
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image:
                    img = n.image
                    break
        if img:
            break
    if img is None:
        return (0.85, 0.75, 0.72)
    small = img.copy()
    small.scale(size, size)
    px = list(small.pixels)
    me = part.data
    flat = [0.0] * (len(me.loops) * 2)
    me.uv_layers.active.data.foreach_get("uv", flat)
    cx, cy_, cz = xyz
    acc = [0.0, 0.0, 0.0]
    n = 0
    for poly in me.polygons:
        for li in poly.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co
            if abs(v.x - cx) > rad or abs(v.z - cz) > rad:
                continue
            u, vv = flat[2 * li], flat[2 * li + 1]
            xi = int(min(max(u, 0), 0.999) * (size - 1))
            yi = int(min(max(vv, 0), 0.999) * (size - 1))
            o = (yi * size + xi) * 4
            acc[0] += px[o]; acc[1] += px[o + 1]; acc[2] += px[o + 2]
            n += 1
    bpy.data.images.remove(small)
    return tuple(c / n for c in acc) if n else (0.85, 0.75, 0.72)


def _local_color(part, uv, rad=0.02, size=1024):
    """取 part 上 UV 邻域的平均 atlas 颜色（避开单点采样被缩略混色骗）。"""
    img = None
    for m in part.data.materials:
        if m and m.use_nodes:
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image:
                    img = n.image
                    break
        if img:
            break
    if img is None:
        return (0.80, 0.62, 0.60)
    small = img.copy()
    small.scale(size, size)
    px = list(small.pixels)
    me = part.data
    flat = [0.0] * (len(me.loops) * 2)
    me.uv_layers.active.data.foreach_get("uv", flat)
    acc = [0.0, 0.0, 0.0]
    n = 0
    for li in range(len(me.loops)):
        u, v = flat[2 * li], flat[2 * li + 1]
        if abs(u - uv[0]) > rad or abs(v - uv[1]) > rad:
            continue
        xi = int(min(max(u, 0), 0.999) * (size - 1))
        yi = int(min(max(v, 0), 0.999) * (size - 1))
        o = (yi * size + xi) * 4
        acc[0] += px[o]; acc[1] += px[o + 1]; acc[2] += px[o + 2]
        n += 1
    bpy.data.images.remove(small)
    return tuple(c / n for c in acc) if n else (0.80, 0.62, 0.60)


def _darkest_uv(parts, max_verts=500):
    """挑「平均色最暗的小件」的 UV 均值作文档口内色。

    单点采样会被缩略混色骗（实测在 256 图上取到"全黑"的点，原图那里其实是白色），
    改用整件平均：睫毛/唇缝这类小件的平均色才稳定偏暗。
    """
    img = None
    for o in parts:
        for m in o.data.materials:
            if m and m.use_nodes:
                for n in m.node_tree.nodes:
                    if n.type == "TEX_IMAGE" and n.image:
                        img = n.image
                        break
            if img:
                break
        if img:
            break
    if img is None:
        return (0.5, 0.5)
    small = img.copy()
    small.scale(1024, 1024)
    px = list(small.pixels)

    def col_at(u, v):
        xi = int(min(max(u, 0), 0.999) * 1023)
        yi = int(min(max(v, 0), 0.999) * 1023)
        o = (yi * 1024 + xi) * 4
        return px[o], px[o + 1], px[o + 2]

    best, best_uv = 9e9, (0.5, 0.5)
    for o in parts:
        me = o.data
        if not me.uv_layers or len(me.loops) == 0 or len(me.vertices) > max_verts:
            continue
        flat = [0.0] * (len(me.loops) * 2)
        me.uv_layers.active.data.foreach_get("uv", flat)
        acc = [0.0, 0.0, 0.0]
        n = len(me.loops)
        for li in range(n):
            r, g, b = col_at(flat[2 * li], flat[2 * li + 1])
            acc[0] += r; acc[1] += g; acc[2] += b
        acc = [c / n for c in acc]
        lum = 0.299 * acc[0] + 0.587 * acc[1] + 0.114 * acc[2]
        if lum < best:
            best = lum
            best_uv = (sum(flat[0::2]) / n, sum(flat[1::2]) / n)
            best_name = o.name
    bpy.data.images.remove(small)
    log(f"口腔取色：{best_name} 平均亮度 {best:.2f}, uv={best_uv[0]:.3f},{best_uv[1]:.3f}")
    return best_uv


def add_face_morphs(parts, rig, out_dir=None):
    """贴图脸做眨眼/口型的正解：补「眼睑卡片」「口腔卡片」，靠形态键伸缩。

    本件五官全画在 8K atlas 上（隐藏 eye_*/mouth_* 几何后画面无变化，实测），
    所以压眼片/嘴片不会有任何效果。改为在眼前贴一张肤色卡片：
    Basis 时缩成一条细边藏在睫毛线下，blink=1 时铺满眼睛 → 读作闭眼；
    嘴同理，口腔卡片铺开露出偏暗色，读作张嘴。
    """
    face = next((o for o in parts if o.name == "face"), None)
    eyes = [o for o in parts if o.name.startswith("eye_")]
    mouths = [o for o in parts if o.name.startswith("mouth")]
    made = []
    if face is not None:
        fxs0 = [v.co.x for v in face.data.vertices]; fzs0 = [v.co.z for v in face.data.vertices]
        fw0 = max(fxs0) - min(fxs0); fz00 = min(fzs0); fh0 = max(fzs0) - fz00
        fxs = [v.co.x for v in face.data.vertices]
        fzs = [v.co.z for v in face.data.vertices]
        fw = max(fxs) - min(fxs)
        fz0 = min(fzs)
        fh = max(fzs) - fz0
        # 肤色：取额头 UV 邻域的平均 atlas 颜色，再走纯色材质（贴图单点会有杂色/混色）
        skin_uv = _sample_uv(face, Vector((0.0, -0.075, fz0 + 0.72 * fh)))
        eyel_z = fz0 + 0.235 * fh
        skin_rgb = _color_at_point(face, (0.0, 0.0, eyel_z + 0.10 * fh), rad=0.045)
        # 提亮降饱和：打光会把脸洗白，卡片直接用 atlas 原色会偏艳；系数与自发光按渲染实测配平
        skin_rgb = tuple(0.60 * c + 0.40 * w for c, w in zip(skin_rgb, (0.92, 0.89, 0.85)))
        # 下面这组系数是按「Standard 视图变换 + 本场景三点光」实测配平的：卡片中心与眼下皮肤
        # 的渲染值差 <0.01，边缘才不会显出一道浅色描边。
        skin_rgb = (skin_rgb[0] * 0.908, skin_rgb[1] * 0.941, skin_rgb[2] * 0.776)
        log(f"眼睑肤色 {skin_rgb[0]:.2f},{skin_rgb[1]:.2f},{skin_rgb[2]:.2f}")
        mat_skin = _grad_mat("card_skin", skin_rgb, 0.95, emit=0.26)   # 眼窝被刘海压暗，补自发光才和脸颊同调
        mat_lash = _flat_mat("card_lash", (0.15, 0.085, 0.10), 0.85, emit=0.03)
        skin_rect = None
        mat_crease = _flat_mat("card_crease", tuple(c * 0.92 for c in skin_rgb), 0.90, emit=0.28)
        inner_uv = _darkest_uv([o for o in parts if not o.name.startswith(("eyelid_", "lash_", "mouth_inner"))])
        mat_mouth = _flat_mat("card_mouth", (0.13, 0.075, 0.085), 0.9, emit=0.05)
        for side, sgn in (("R", -1), ("L", 1)):
            # 眼睑做成「上边齐、下边弯」的胶囊，而不是整颗椭圆：
            # 椭圆的四条边都会压在皮肤上，怎么看都是贴了个蛋；胶囊的上边界对齐画出来的上睫毛，
            # 下边界就是闭眼的那条弧线，左右边界落在眼角睫毛汇聚处。
            iris = bpy.data.objects.get(f"iris_{side}")
            up = bpy.data.objects.get(f"lash_upper_{side}")
            lo = bpy.data.objects.get(f"lash_lower_{side}")
            if iris is not None:
                ixs = [v.co.x for v in iris.data.vertices]
                izs = [v.co.z for v in iris.data.vertices]
                cx = (max(ixs) + min(ixs)) / 2
                ew, eh = max(ixs) - min(ixs), max(izs) - min(izs)
            else:
                cx, ew, eh = sgn * 0.21 * fw, 0.115 * fw, 0.175 * fh
            ztop = (max(v.co.z for v in up.data.vertices) + 0.0012) if up else (0.8795 + eh * 0.55)
            zbot = (min(v.co.z for v in lo.data.vertices) - 0.0080) if lo else (0.8795 - eh * 0.55)
            w = ew + 0.010
            h = ztop - zbot
            cz = (ztop + zbot) / 2
            cy = _face_y_at(face, cx, cz)
            card = _make_disc(f"eyelid_{side}", cx, cz, w, h, cy, skin_uv, rig,
                              curve=0.0, rings=4, segs=28, mat=mat_skin)
            for v in card.data.vertices:            # 上边界压平，藏进画好的上睫毛里
                if v.co.z > ztop:
                    v.co.z = ztop
                # 逐顶点贴脸：用半径内最靠前的皮肤顶点再往前让 3mm。
                # 只取「最近顶点」在下眼睑这种大曲率处会算到脸颊凸起后面，卡片下半截被脸吃掉，
                # 画好的虹膜就从下沿漏出来。
                v.co.y = _face_y_at(face, v.co.x, v.co.z, radius=0.012)
            lash = _make_disc(f"lash_{side}", cx, zbot + 0.0122, w * 0.94, 0.0036,
                              cy - 0.0026, skin_uv, rig, curve=0.0, rings=2, segs=24, mat=mat_lash)
            crease = None
            lz = zbot + 0.0122
            for c_, ang, taper in ((lash, 0.0018, 0.62),):
                for v in c_.data.vertices:          # 中间下垂成弧、两端收尖 → 读作闭眼的弯线
                    t = min(abs(v.co.x - cx) / (w * 0.47), 1.0)
                    v.co.z -= ang * (1.0 - t * t)
                    if c_ is lash:
                        v.co.z = lz + (v.co.z - lz) * (1.0 - taper * t * t)
                    v.co.y = _face_y_at(face, v.co.x, v.co.z, radius=0.012) - 0.0012
            top = ztop - 0.0002
            for c in (card, lash):
                c.shape_key_add(name="Basis", from_mix=False)
                k = c.shape_key_add(name="blink", from_mix=False)
                kh = c.shape_key_add(name="blink_half", from_mix=False)
                for i, v in enumerate(c.data.vertices):
                    full = v.co.copy()
                    shut = full.copy(); shut.z = top
                    c.data.shape_keys.key_blocks["Basis"].data[i].co = shut
                    k.data[i].co = full
                    half = shut + (full - shut) * 0.68
                    t = min(abs(v.co.x - cx) / max(w * 0.5, 1e-6), 1.0)
                    half.z -= 0.0004 + 0.0018 * (1.0 - t * t)
                    kh.data[i].co = half
                for kb in c.data.shape_keys.key_blocks:
                    kb.value = 0.0
                parts.append(c)
                made.append(f"{c.name}:blink_half,blink")
        for mth in mouths[:1]:
            cx = 0.0
            w = 0.078 * fw
            h = 0.042 * fw
            cz = fz0 + 0.052 * fh - 0.007      # 实测卡片浮在唇线上方约 15px，下移对齐
            cy = min(v.co.y for v in face.data.vertices) - 0.003   # 嘴区顶点稀疏，直接取整脸最前
            card = _make_disc("mouth_inner", cx, cz, w, h, cy, inner_uv,
                              rig, curve=0.0010, rings=2, segs=18, mat=mat_mouth)
            card.shape_key_add(name="Basis", from_mix=False)
            k = card.shape_key_add(name="open", from_mix=False)
            for i, v in enumerate(card.data.vertices):
                v0 = card.data.shape_keys.key_blocks["Basis"].data[i].co.copy()
                v0.z = cz - h * 0.44
                card.data.shape_keys.key_blocks["Basis"].data[i].co = v0
                k.data[i].co = v.co
            k2 = card.shape_key_add(name="smile", from_mix=False)
            for i, v in enumerate(card.data.vertices):
                b = card.data.shape_keys.key_blocks["Basis"].data[i].co.copy()
                t = (v.co.x - cx) / max(w * 0.5, 1e-6)          # -1..1
                b.x = cx + (v.co.x - cx) * 1.30                  # 横向拉宽
                b.z = cz + (v.co.z - cz) * 0.75 + 0.0018 * t * t  # 压扁 + 两端上翘
                k2.data[i].co = b
            k3 = card.shape_key_add(name="o", from_mix=False)
            for i, v in enumerate(card.data.vertices):
                b = card.data.shape_keys.key_blocks["Basis"].data[i].co.copy()
                b.x = cx + (v.co.x - cx) * 0.55                  # 收成小圆口
                b.z = cz + (v.co.z - cz) * 1.15
                k3.data[i].co = b
            # Blender 5.x 新建键的默认 value 是 1.0，导出会变成 mesh.weights=[1,…]：
            # 引擎里一打开就是闭眼张嘴。必须显式归零（glb_morph_peek 的 MORPH_WEIGHT_NONZERO 会抓）。
            for kb in card.data.shape_keys.key_blocks:
                kb.value = 0.0
            made.append("mouth_inner:open,smile,o")
            parts.append(card)
    # 卡片是 _make_disc() 里直接 link 进场景的，忘了 append 到 parts 就只会留在场景里、
    # 不进导出选择集 —— glb 里少一件，形态键看着"导出成功"其实没有。这里硬拦。
    allm = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.data.shape_keys]
    missing = [o.name for o in allm if o not in parts]
    if missing:
        raise RuntimeError(f"带形态键的件没进 parts（不会导出）：{missing}")
    log("形态键/卡片：" + (", ".join(made) if made else "无"))
    return made


def split_into_parts(m, rig, tag, out_dir):
    """按连通块拆成独立对象（保留拆件形态），并按语义命名。

    每件保留同名顶点组 + 骨架修改器；名字形如 `hair_tail_L`、`shoe_R_02`，
    重名自动加两位序号，语义分组与中文标签写进 json。
    """
    scene = bpy.context.scene
    # 先按几何算好每件的语义名（顶点数从大到小，决定序号顺序）
    stats = []
    for comp in islands_of(m):
        d = _part_stats(m, comp)
        grp, slug = _part_slug(d)
        grp, slug = _refine_face_name(grp, slug, d)
        stats.append((comp, d, grp, slug))
    stats.sort(key=lambda t: -t[1]["v"])
    seen = {}
    names = {}
    for comp, d, grp, slug in stats:
        seen[slug] = seen.get(slug, 0) + 1
        idx = seen[slug]
        total = sum(1 for t in stats if t[3] == slug)
        names[tuple(sorted(comp))] = (slug if total == 1 else f"{slug}_{idx:02d}")

    src_name = m.name
    m.name = f"{tag}_src"          # 让拆出来的件能拿到干净名字，不会变成 body.001
    bpy.ops.object.select_all(action="DESELECT")
    m.select_set(True)
    bpy.context.view_layer.objects.active = m
    bpy.ops.object.duplicate()
    split = bpy.context.object
    split.name = f"{tag}_split"
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.separate(type="LOOSE")
    bpy.ops.object.mode_set(mode="OBJECT")

    parts = [o for o in scene.objects if o.type == "MESH" and o.name.startswith(f"{tag}_split")]
    used = set()
    records = []
    for o in parts:
        key = None
        for comp, d, grp, slug in stats:
            sig = tuple(sorted(comp))
            if sig in used:
                continue
            # 用顶点数与包围盒质心匹配（拆件后索引重排，按几何就近匹配）
            oco = [v.co for v in o.data.vertices]
            if len(oco) != d["v"]:
                continue
            ocx = sum(c.x for c in oco) / len(oco)
            ocz = sum(c.z for c in oco) / len(oco)
            if abs(ocx - d["cx"]) < 1e-3 and abs(ocz - d["cz"]) < 1e-3:
                key = sig
                break
        if key:
            used.add(key)
            nm = names[key]
            grp = next(t[2] for t in stats if tuple(sorted(t[0])) == key)
        else:
            nm, grp = f"part_{len(records):02d}", "detail"
        o.name = nm
        o.data.name = nm
        records.append({"name": nm, "group": grp, "label": PART_LABEL.get(grp, grp),
                        "verts": len(o.data.vertices)})

    for o in parts:
        if not any(md.type == "ARMATURE" for md in o.modifiers):
            md = o.modifiers.new("Armature", "ARMATURE")
            md.object = rig
        o.parent = rig
        o.matrix_parent_inverse = rig.matrix_world.inverted()

    morph_keys = add_face_morphs(parts, rig, OUT_PNG_DIR["p"])

    # 拆件工程里不留原始整网格（否则与 53 件完全重叠，渲染会花斑）
    bpy.data.objects.remove(m, do_unlink=True)

    groups = {}
    for r in records:
        groups.setdefault(r["group"], 0)
        groups[r["group"]] += 1
    log(f"拆件：{len(parts)} 个对象，语义分组 " +
        ", ".join(f"{PART_LABEL.get(g, g)}×{n}" for g, n in
                  sorted(groups.items(), key=lambda kv: -kv[1])))
    return parts, records, morph_keys


def main():
    a = parse_args()
    OUT_PNG_DIR["p"] = a.get("out_dir") or "."
    m = import_and_canonicalize(a["obj"])
    co, info = measure(m)
    arm = build_metarig(m, info["height"], info)
    if a.get("weights_from"):
        # 只生成骨架，不自动权重；权重从旧网格迁
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode="POSE")
        bpy.ops.pose.rigify_generate()
        rig = bpy.context.object
        rig.name = "Rig"
        bpy.ops.object.mode_set(mode="OBJECT")
        deform = sum(1 for b in rig.data.bones if b.use_deform)
        bpy.ops.object.select_all(action="DESELECT")
        m.select_set(True); rig.select_set(True)
        bpy.context.view_layer.objects.active = rig
        bpy.ops.object.parent_set(type="ARMATURE_NAME")   # 仅加骨架修改器，不自动权重
        transfer_weights(m, a["weights_from"])
        arm_chain_weights(m, info, rig)
        leg_chain_weights(m, info, rig)
        glue_accessories_to_body(m, info)
        strip_side_bleed(m, info)
        bpy.context.view_layer.objects.active = m
        bpy.ops.object.mode_set(mode="WEIGHT_PAINT")
        bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
        bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
        bpy.ops.object.mode_set(mode="OBJECT")
        counts = [sum(1 for g in v.groups if g.weight > 0.001) for v in m.data.vertices]
        wstats = {"unweighted": counts.count(0), "max_influences": max(counts),
                  "over4": sum(1 for c in counts if c > 4), "source": "transfer"}
        log(f"权重：{wstats}")
    else:
        rig, deform, wstats = generate_and_skin(m, arm, info)
    attach_texture(m, a.get("tex"))

    tag = a["tag"]
    out_blend = os.path.join(a["out_dir"], f"bind_{tag}.blend")
    out_glb = os.path.join(a["out_dir"], f"bind_{tag}.glb")
    out_json = os.path.join(a["out_dir"], f"bind_{tag}.json")

    bpy.ops.wm.save_as_mainfile(filepath=out_blend, compress=True)
    log(f"保存 {out_blend}")

    if a["glb"]:
        bpy.ops.object.select_all(action="DESELECT")
        m.select_set(True)
        rig.select_set(True)
        bpy.context.view_layer.objects.active = rig
        bpy.ops.export_scene.gltf(filepath=out_glb, export_format="GLB", use_selection=True,
                                  export_skins=True, export_animations=False,
                                  export_def_bones=True, export_influence_nb=4,
                                  export_yup=True, export_apply=False)
        log(f"导出 {out_glb} ({os.path.getsize(out_glb)/1e6:.1f} MB)")

    if a.get("split"):
        parts, records, morph_keys = split_into_parts(m, rig, tag, a["out_dir"])
        split_blend = os.path.join(a["out_dir"], f"bind_{tag}_split.blend")
        bpy.ops.wm.save_as_mainfile(filepath=split_blend, compress=True)
        split_glb = os.path.join(a["out_dir"], f"bind_{tag}_split.glb")
        bpy.ops.object.select_all(action="DESELECT")
        for o in parts:
            o.select_set(True)
        rig.select_set(True)
        bpy.context.view_layer.objects.active = rig
        bpy.ops.export_scene.gltf(filepath=split_glb, export_format="GLB", use_selection=True,
                                  export_skins=True, export_animations=False,
                                  export_def_bones=True, export_influence_nb=4,
                                  export_yup=True, export_apply=False)
        log(f"导出拆件版 {split_glb} ({os.path.getsize(split_glb)/1e6:.1f} MB, {len(parts)} 件)")
        info["split"] = {"parts": len(parts),
                         "glb_bytes": os.path.getsize(split_glb),
                         "names": [o.name for o in parts],
                         "manifest": records,
                         "morphs": morph_keys}

    info.update({"deform_bones": deform, "weights": wstats,
                 "glb_bytes": os.path.getsize(out_glb) if a["glb"] else None})
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=1)
    log(f"BIND_DONE {out_blend}")


main()
