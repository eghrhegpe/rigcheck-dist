# 鞍马小春 · obj-8K 重绑（2026-12-05）

从用户第 3 次上传的 tripo 转换件（obj + 8192² basecolor）**从零绑骨**，取代此前「8K 贴图投射到 refit 网格」的方案——
迁移图必然带 UV 岛缝与软眼，观感不可接受；本方案让 obj 保留原生 UV/atlas，只补骨架，**并保留原始 53 个拆件（+5 张面部卡片 = 58 件）**。

## 文件

| 文件 | 说明 |
| --- | --- |
| `bind_koharu_obj8k.blend` | 单网格版工程（Rigify 73 joints，8K 贴图已 pack） |
| `bind_koharu_obj8k.glb` | 17.8 MB，mesh 1 / skin 1 / joints 73 / 4 影响 / 无动画 |
| `bind_koharu_obj8k_split.blend` | **拆件版**工程：58 个独立对象（53 部件 + 5 张面部卡片），共用一套骨架与权重 |
| `bind_koharu_obj8k_split.glb` | 18.0 MB，meshes 58 / primitives 58 / **skin 1（73 joints 共享）** / 无骨骼动画；4 个 primitive 带形态键 target |
| `bind_koharu_obj8k.json` | landmark、体检读数、拆件名册（`split.manifest`：名字/分组/中文标签/顶点数） |
| `三视图.png` / `姿势测试.png` / `拆件分组.png` / `拆件版三视角.png` | 静置三视图、抬腿/脚部/大腿特写、按语义分组着色、拆件版带贴图 3/4 视角 |

## 做法

1. **归一化**：导入后 `transform_apply` 烘掉导入器的 90° 旋转 → 按包围盒最长轴判身高轴转 Z → 水平面按跨度判臂展轴 → 按脚部伸出量判朝向 → 落地 z=0、水平居中。输出 `dims=[0.7944, 0.2417, 0.9995]`。
2. **landmark 实测**（不写死）：手臂 y 厚度剖面定肩/肘/腕；本件：肩 x=0.0969、肘 x=0.1794、腕 x=0.3246、颈 z=0.7996、H=0.9995。
3. **骨架**：Rigify human metarig 逐骨摆位，删 face 子树（卡通头无五官几何），`rigify_generate`。
4. **权重来源**：先从 `koharu_sym_animated.blend` 的 `Koharu_Sym_Body` 按同名 `DEF-*` 组迁移（BVH 最近表面 + 重心坐标插值，26,250/26,250 命中），再逐族修正——**供体本身有多处没绑干净**：

| 缺陷 | 表现 | 修法 |
| --- | --- | --- |
| 供体手臂几乎没权重（`forearm` 族 0） | 迁过来手臂橡皮不动，闸门报 `EMPTY_CHAIN` | 臂链按 x 分段重算：肩→肘→腕→指尖，关节 ±2cm 线性过渡（5,814 顶点） |
| 供体大腿被和服盖住，那圈皮肤带 38% `spine` | 抬腿时上半段拖在后面，膝上折出硬台阶 | 腿链按骨段中心 z 分段（thigh→thigh.001→shin→shin.001→foot→toe），作用域限「腿圆柱」半径 0.055H，裙摆不参与（L 2,451 / R 2,535 顶点） |
| 左右串权重（`DEF-thigh.R.001` 混进左腿 46%） | 抬一只脚，腿被两只骨撕开 | 按 `\.(L|R)(\.\d+)?$` 正则判侧硬切 + 归一化（4,664 顶点） |
| 凉鞋 12 个碎件各自混着左右脚骨 | 抬脚时鞋被拉长、鞋带脱离脚踝 | 小配件（<700 顶点岛）逐顶点就近抄本体皮肤权重，鞋带跟脚踝、鞋底跟脚掌（43 岛 / 8,024 顶点） |

5. 手指/palm 组并回 `DEF-hand.{L,R}`，`limit_total=4` + `normalize_all`。

## 拆件版怎么来的

`--split` 时把整网格按连通块 `separate(type='LOOSE')` 拆成 53 个对象，每件保留同名顶点组与骨架修改器，**按语义命名**（不是按骨名自动编号）：

| 分组 | 命名样例 | 件数 | 判据 |
| --- | --- | --- | --- |
| 躯干与腿 | `body` | 1 | 跨中线、最低点接近地面 |
| 和服上身 | `kimono_01..03` | 3 | 跨中线、上沿 >0.62H |
| 裙摆外层 | `skirt` | 1 | 跨中线、0.38–0.55H 起、上沿 <0.62H |
| 腰带 / 蝴蝶结 | `obi_band` / `obi_bow_01..02` | 1 / 2 | 腰高细环带 / 中线前后凸出 |
| 手臂与袖 | `arm_L` `arm_R` | 2 | 单侧、x 跨度 >0.15 |
| 颈与头 / 面部 | `neck_head` / `face` | 1 / 1 | z>0.80H，按顶点数与 y 深度区分 |
| 头发 | `hair_cap` `hair_bun_L/R` `hair_tail_L/R` | 1/2/2 | 高处大体块 / z>0.93H 侧向球 / 长条下垂 |
| 袖口花边 | `sleeve_trim_L_01..05` | 9 | 薄片（高度<0.05H）、肩高、单侧 |
| 凉鞋 | `shoe_L_01..06` `shoe_R_01..06` | 12 | 整件低于 0.09H |
| 五官细件 | `face_detail` `face_line_01..13` | 14 | 面部前方的小岛，按高度/厚度再分 |

判据写在 `bind_obj8k.py` 的 `_part_slug()`，中文标签在 `PART_LABEL`，整张名册落在 json 的 `split.manifest`。
导出后 glTF 合并为 **1 个 skin + 58 个 primitive**：引擎里仍是一件一件的网格块，但共享同一套 73 joints，不需要 53 套骨骼；节点名就是上面这些语义名（已核对 glb 内 53 个 mesh 节点）。

## 闸门

- `gate`（单网格 & 拆件版均跑）：**PASS**（`EMPTY_CHAIN` 已消）
- `s3gate`：PASS_WITH_LIMITS（73 joints、UV 岛 6,432 PASS）
- `texture`：PBR_INCOMPLETE — 只有 basecolor，无 normal/metalRough（tripo 单图事实，非缺陷）
- 50,801 tris / 26,250 顶点 / height 0.9995 / 权重和恒 1.0 / 无无权重顶点 / 每顶点 ≤4 影响

## 限制

- 单张 basecolor、8192²（显存≈256 MB），需要轻量档时另出 2K/4K。
- 表情/眼珠无独立骨（face 子树已删），眼动需另做形态键。
- 无动画；tripo 自带动作未使用（用户明确不需要）。
- 拆件边界处（膝、踝）在极限角度下仍可能有轻微错位——这是「保持拆件」的固有代价；要零缝就用单网格版。

## 面部形态键（眨眼 / 口型）

本件五官**全部画在 8K atlas 上**——把 `eye_*`、`mouth_*` 全隐藏后渲染画面无任何变化，说明没有眼睑/口腔几何，压那两块"眼片"做眨眼必然无效（实测两版无变化）。因此按贴图脸的标准做法补 5 张卡片：

| 件名 | 形态键 | Basis | 键值 |
| --- | --- | --- | --- |
| `eyelid_L` / `eyelid_R` | `blink_half` / `blink` | 收成上缘一条细边（藏在睫毛线下） | 铺满眼窝 → 读作闭眼 |
| `lash_L` / `lash_R` | `blink_half` / `blink` | 同上（细弧线） | 显出上下睫毛弧线，闭眼时给轮廓 |
| `mouth_inner` | `open` / `smile` / `o` | 收成唇线下缘一条细边 | `open`：铺成椭圆；`smile`：拉宽 1.3 倍、压扁、嘴角上翘；`o`：收成小圆口 |

实现要点（`bind_obj8k.py` 的 `_make_disc()` / `add_face_morphs()`）：

- **卡片是椭圆盘**（同心环 + 扇形，2–3 环），法线朝 −Y 并**反转面朝序**——否则背面受光，整片发灰白。
- **颜色走纯色材质**（`card_skin` / `card_lash` / `card_mouth`），不从 atlas 单点取色：单点采样在缩略图上会取到"全黑"位置，原图那里其实是白色。肤色按几何位置取脸框上额区 loop 的平均 atlas 色，再 `0.75*色 + 0.25*白` 提亮降饱和——打光会把脸洗白，直接用 atlas 原色会偏艳。
- **眼窝被刘海压暗**，纯漫反射卡片总比脸颊暗一档，所以 `card_skin` 给 0.28 自发光补回同调；睫毛线给 0.12。
- 卡片 100% 挂 `DEF-spine.006`（头部），不带权重过渡，避免表情时被脸颊拉扯。
- 导出后 glb 里 `eyelid_*`/`lash_*` 带 `targets: blink`、`mouth_inner` 带 `targets: open`，`extras.targetNames` 同名，引擎可直接驱动。

![](面部形态键.png)

上排：中性 / `blink_half=1`（半闭，盖 68% + 中段下压 2.4 mm 成弧）/ `blink=1`（闭眼）
下排：`open=1`（张嘴）/ `smile=1`（微笑）/ `o=1`（圆口）

## 五官 15 小件的语义名（已逐件核对）

这 15 件全在**脸壳内侧**——渲染时被脸片挡着，把它们全隐藏画面也没变化，所以靠「只渲这 15 件 + 按件上色」的隔离渲染逐件对色确认了身份：

| 件名 | 点数 | 几何签名 | 说明 |
| --- | --- | --- | --- |
| `brow_L` / `brow_R` | 94 / 97 | 33×11 mm，z 0.901–0.913 | **眉毛**（旧名 `eye_*`，一直误叫"眼片"） |
| `brow_tail_R` | 28 | 11 mm 细条，x≈−0.05 | 右眉尾段 |
| `iris_L` / `iris_R` | 22 / 25 | 19×29 mm 竖椭圆 | 眼珠 |
| `lash_upper_L/R` | 29 / 29 | 12×2 mm，贴眼珠上缘 | 上睫毛 |
| `lash_lower_L/R` | 24 / 25 | 12×2 mm，贴眼珠下缘 | 下睫毛 |
| `glint_L_01/02`、`glint_R_01/02` | 各 15 | 3–4 mm 小点 | 眼中高光 |
| `mouth_upper` / `mouth_lower` | 319 / 159 | 中线，z 0.845 以上 / 以下 | 上唇 / 下唇 |

命名规则写在 `_refine_face_name()`：眉毛按 33×11 横条、眼珠按竖椭圆、睫毛按贴上/下缘的细条、高光按 3–4 mm 小点判定，侧别按 `cx` 正负（+x 为 L）。

> 注意：`lash_L`/`lash_R`（形态键卡片）与 `lash_upper_L`/`lash_lower_L`（贴图几何）是两套件，前者是后加的闭眼卡片，名字不同不冲突。

### 形态键口径检查（`run.py morph`）

卡片件最容易出的退化不是"没导出"，而是**默认权重不是 0**——Blender 5.x 里 `shape_key_add()`
新建键的 `value` 默认是 1.0，导出成 `mesh.weights=[1]`，引擎一打开模型就是闭眼张嘴（本目录 v1
就是这样，被探针抓出来才发现）。现在 `add_face_morphs()` 末尾显式把每个键归零，并用探针把关：

```bash
# 单跑探针
python _rigcheck/run.py morph "<glb>" --expect "<同上>"

# 交付时并联：结构闸门 + 形态键探针同一次退出码（不传 --morph-expect 则行为不变）
python _rigcheck/run.py gate "<glb>" --morph-expect \
  "eyelid_L=blink,blink_half;eyelid_R=blink,blink_half;lash_L=blink,blink_half;lash_R=blink,blink_half;mouth_inner=open,smile,o"
```

判读码：`MORPH_MISSING`（件没有 target）、`MORPH_NAME_MISMATCH`（键名对不上）、
`MORPH_ACCESSOR_BAD`（target 顶点数与基础几何不一致，引擎会静默丢弃）、
`MORPH_WEIGHT_NONZERO`（出厂就摆表情）、`MORPH_EXTRA`（不在预期清单但带键，仅 WARN）。
回归测试：`python _rigcheck/test_glb_morph.py`（6 例合成 GLB，不依赖真树资产）。

### 本轮踩到的两个坑（探针抓的）

1. **默认权重 = 1**：Blender 5.x 里 `shape_key_add()` 新建键的 `value` 默认 1.0，导出成
   `mesh.weights=[1,…]`——引擎里一打开模型就是闭眼张嘴，而所有本地截图都要手动摆键值，
   所以肉眼完全看不出来。修法：`add_face_morphs()` 末尾把每个键显式归零。
2. **卡片漏进导出清单**：卡片在 `_make_disc()` 里直接 link 进场景，但导出用的是 `parts`
   选择集；漏了 `parts.append(card)` 时对象留在场景、glb 里少一件，`morph` 探针报
   `MORPH_MISSING`（拆件从 58 掉到 57 才发现）。修法：`add_face_morphs()` 末尾硬拦——
   场景里任何带形态键的 mesh 不在 `parts` 里就抛 `RuntimeError`。

### 试过并放弃的：挑眉卡片

思路是补一张肤色补丁盖住贴图画出的眉毛 + 一条眉形条上移。实测**上挑会被刘海完全挡住**，
补丁反而在额头压出一块"创可贴"，眉形条只在刘海缝隙露一条浅灰细线，既读不出情绪又多了
一层观感噪声。改做「压眉/皱眉」（内端下压 3.2mm）同样被刘海吃掉大半。结论：这个发型下
眉毛方向的形态键不值得做，贴图脸的表情预算应留给眼睑与口型。

半闭态的弧线口径：`blink_half` 的 `z -= 0.0004 + 0.0024*(1 - t²)`（t 为归一化横向位置），
即中段比两端低 2.4 mm、跨度 25.8 mm 的抛物线弧。关掉这一项就是一条直线横切眼角，
和眼珠下缘的弧度打架，看着像贴了张纸。放大对比见 `眼睑弧线对比.png`（中性 / 半闭 / 闭眼）。
