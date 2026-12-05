# 贴图迁移（obj-8K → refit）

> 服役：**已退役（2026-12-05 当日）** —— 观感否决（UV 岛缝 6,432 / 软眼），改用 `../绑定工作区（obj-8K 重绑）/`（obj 原生 atlas 从零绑骨）。
> 保留原因：`texture_transfer.py` 的跨拓扑投射链仍是通用工具，本目录作为该链的一次实跑记录与对照证据。
> 入口工具：`_rigcheck/texture_transfer.py`（R46）
> 源件：`rigcheck-assets/千恋万花-鞍马小春/私服/生成源（tripo3d-p2）/转换（obj-8K）/`（用户第 3 次上传的 tripo 转换包，已入库）

## 为什么需要这一层

上传的 obj 是 tripo 原网格：**50,801 面 / 27,093 点 / 单材质 8K atlas**；
本目录的绑定工程是 refit 网格：**59,968 面 / 29,912 点 / 1 UV 层 `UVMap`**。

两者 UV 不通用，试过且都不行：

| 做法 | 结果 |
|---|---|
| 8K 图直接套 refit 材质 | 灰白 + 错位彩条 |
| Data Transfer 迁 UV（bbox 对齐） | 灰身叠一个 1/4 大彩色小人 |
| 1K 投影烘焙（错对齐 + 3cm 射程） | 只有零星斑点 |
| relink 按共享路径段跨资产匹配 | 张冠李戴（接成丛雨同名图，花屏） |

根因是**两网格不同源同形**：对齐后点距 mean 11.3~12.7 mm，深度方向差 6%（refit 被重生成过），
所以只能「投影」不能「换 UV」。

## 做法（四步，两路互备）

1. 对齐：24 个立方体群旋转 × 镜像里搜最优，缩放按身高定，目标空间点距择优；
2. 射线烘焙：Cycles selected-to-active / DIFFUSE-COLOR，cage 2cm、max_ray 6cm；
3. 最近表面投影：逐 refit 顶点求 obj 表面最近点 → 源 UV → 8K 双线性采样 → 按 refit UV 栅格化；
4. 合成：两路差 <0.14 采信射线（锐），其余用投影（不漏），最后 32 轮膨胀补洞。

复现：

```
export PATH=/home/user/opt/blender-5.2.5-linux-x64:$PATH
blender -b --factory-startup --python _rigcheck/texture_transfer.py -- \
  --blend "<koharu_tripo_refit_final.blend>" \
  --obj   "../../../../rigcheck-assets/千恋万花-鞍马小春/私服/生成源（tripo3d-p2）/转换（obj-8K）/鞍马小春-和服-obj8K.obj" \
  --basecolor "...同目录/鞍马小春-和服-obj8K_basecolor.jpg" \
  --out-tex koharu_refit_texture_2k.png --res 2048 \
  --save-blend koharu_tripo_refit_final_8ktex.blend
```

## 产出

| 文件 | 说明 |
|---|---|
| `koharu_refit_texture_2k.png` | refit 网格专用烘焙图（2048²，射线 88.6% 有效 / 与投影一致 38.4%） |
| `koharu_sym_texture_2k.png` | sym 网格专用（对称化后 UV 有微差，故单独烘） |
| `koharu_tripo_refit_final_8ktex.blend` | refit 主工程 + 图已接线 + pack，自包含 |
| `koharu_tripo_refit_final_anim_8ktex.blend` | 同上（带动作版），与其同 UV 复用同一张图 |
| `koharu_sym_animated_8ktex.blend` | 倒挂链/对称骨架版 + 自己的图 |

原三个工程未改动。未触碰 tripo 的动画（用户口径：用不到 tripo 的 anim）。

## 已知限制

- 分辨率：本机 4GB 内存，4096 烘焙实测被 OOM 杀（3.7GB RSS），故定 2048；眼睛细节偏软。
- 岛缝：源 atlas 有 6,432 个 UV 岛，岛边在皮肤/腿部留细暗线；衣服主体不受影响。
- 脸部：眼白/瞳孔边缘有轻微糊，若要 1:1 还原石山那张 refit atlas，仍需取回
  `绑定过程石山/tripo_redo/refit/texture_pbr_20250901*.png`（本机无此文件）。
- 这是**迁移图**，不是重绘：颜色/纹样忠于生成件，但不等同于人工修过的原 refit 贴图。
