# 鞍马小春 · obj-8K 重绑（2026-12-05）

从用户第 3 次上传的 tripo 转换件（obj + 8192² basecolor）**从零绑骨**，取代此前「8K 贴图投射到 refit 网格」的方案——
迁移图必然带 UV 岛缝与软眼，观感不可接受；本方案让 obj 保留原生 UV/atlas，只补骨架，**并保留原始 53 个拆件**。

## 文件

| 文件 | 说明 |
| --- | --- |
| `bind_koharu_obj8k.blend` | 单网格版工程（Rigify 73 joints，8K 贴图已 pack） |
| `bind_koharu_obj8k.glb` | 17.8 MB，mesh 1 / skin 1 / joints 73 / 4 影响 / 无动画 |
| `bind_koharu_obj8k_split.blend` | **拆件版**工程：53 个独立对象，共用一套骨架与权重 |
| `bind_koharu_obj8k_split.glb` | 17.9 MB，meshes 53 / primitives 53 / **skin 1（73 joints 共享）** / 无动画 |
| `bind_koharu_obj8k.json` | landmark、体检读数、拆件名表 |
| `三视图.png` / `姿势测试.png` / `拆件着色.png` | 静置三视图、抬腿+脚部+大腿特写、按岛着色（拆件形态） |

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

`--split` 时把整网格按连通块 `separate(type='LOOSE')` 拆成 53 个对象，每件保留同名顶点组与骨架修改器，按主导骨命名（`part_00_DEF-spine_006` 这类）。
导出后 glTF 合并为 **1 个 skin + 53 个 primitive**：引擎里仍然是一件一件的网格块，但共享同一套 73 joints，不需要 53 套骨骼。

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
