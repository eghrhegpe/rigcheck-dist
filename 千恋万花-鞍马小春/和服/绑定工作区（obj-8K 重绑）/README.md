# 鞍马小春 · obj-8K 重绑（2026-12-05）

从用户第 3 次上传的 tripo 转换件（obj + 8192² basecolor）**从零绑骨**，取代此前「8K 贴图投射到 refit 网格」的方案——
迁移图必然带 UV 岛缝与软眼，观感不可接受；本方案让 obj 保留原生 UV/atlas，只补骨架。

## 文件

| 文件 | 说明 |
| --- | --- |
| `bind_koharu_obj8k.blend` | 工程（Rigify 73 joints，8K 贴图已 pack） |
| `bind_koharu_obj8k.glb` | 17.8 MB，skin 1 / joints 73 / 4 影响每顶点 / 无动画 |
| `bind_koharu_obj8k.json` | landmark 与体检读数 |
| `三视图.png` / `姿势测试.png` | 正视/侧视/背视对照、抬臂+迈步+扭腰 |

## 做法

1. **归一化**：导入后 `transform_apply` 烘掉导入器的 90° 旋转 → 按包围盒最长轴判身高轴转 Z → 水平面按跨度判臂展轴 → 按脚部伸出量判朝向 → 落地 z=0、水平居中。输出 `dims=[0.7944, 0.2417, 0.9995]`。
2. **landmark 实测**（不写死）：手臂 y 厚度剖面 → 腋点=首破 0.55·tmax，肩=腋点+0.02H，肘=肩后首个 <0.45·tmax，腕=肘后回升到前臂最细 1.5 倍。本件：肩 x=0.0969、肘 x=0.1794、腕 x=0.3246、颈 z=0.7996、H=0.9995。
3. **骨架**：Rigify human metarig 逐骨摆位，删 face 子树（卡通头无五官几何），`rigify_generate`。
4. **权重**：从 `koharu_sym_animated.blend` 的 `Koharu_Sym_Body` 按同名 `DEF-*` 组迁移（BVH 最近表面 + 重心坐标插值，26,250/26,250 命中）。**但供体自身手臂近乎没绑**（`forearm` 整族 0 权重），所以臂部另按骨链分段重算：肩→肘→腕→指尖，关节处 ±2cm 线性过渡，5,814 顶点；头发件（岛内最高点 >0.85H）不参与。
5. 手指/palm 组并回 `DEF-hand.{L,R}`，`limit_total=4` + `normalize_all`。

## 闸门

- `gate`：**PASS**（`EMPTY_CHAIN` 已消）
- `s3gate`：PASS_WITH_LIMITS（73 joints、UV 岛 6,432 PASS）
- `texture`：PBR_INCOMPLETE — 只有 basecolor，无 normal/metalRough（tripo 单图事实，非缺陷）
- 50,801 tris / 57,834 corner 顶点 / height 0.9995 / 权重和恒 1.0 / 无无权重顶点

## 限制

- 单张 basecolor、8192²（显存≈256 MB），需要轻量档时另出 2K/4K。
- 表情/眼珠无独立骨（face 子树已删），眼动需另做形态键或材质。
- 无动画；tripo 自带动作未使用（用户明确不需要）。
