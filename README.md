# rigcheck-dist

3D 角色资产的**成品区**（2026-12-04 定稿，`AI-3d-model-library/docs/740`）：入库绑定成品的最终blender，字节、权威 `asset.json` 台账、S4–S6 绑定验证件日记**三者同址**。
绑定工程 `.blend` 直接入本仓 git（clone 即得，2026-12-04 改道，`AI-3d-model-library/docs/740` §一.5）；glb/obj 等派生产物不入库，可从 blend 重建或打包发布到 Release。
给远程开发、外部协作者和其它 AI 取用。目录形状与资源区（`rigcheck-assets`）同层级，接手时一跳互达。

## 本仓装什么

```
<资产>/asset.json                          ← 权威台账（阶段指针、known_limits、验收读数）
<资产>/说明.md                             ← S4–S6 绑定验证件日记（绑骨/形变/交付历史）
<资产>/<服装>/绑定工作区（<生成线>）/       ← 最终工程源 .blend（入库）；glb 从它重建或走 Release
<资产>/<服装>/asset.json                   ← 冻结层清单（sha256 + Release 指向），分发用
_seed/congyu_tpose_p2_bind.blend          ← 唯一 T-pose 参考构造件（1.3MB，来源不可复现，随仓 git 跟踪）
fetch.py                                   ← 清单取回 + 校验（只依赖标准库）
```

## 与资源区的分工（按阶段拆书）

| 仓 | 阶段 | 装什么 |
|---|---|---|
| `rigcheck-assets` | G0–G4（旧记 S0–S3.5） | 生成侧：参考图、生成源、G1 出口体检、选版入库日记 |
| **本仓** | **绑定侧 U1–U5 + S6 交付验收**（旧件 S4–S6） | **绑定侧：绑骨、形变验收、交付成品、权威台账** |

两本日记互设一行指针，任何一侧接手都一跳到达另一侧。**权威 `asset.json` 只在本仓**——资源区不留第二份状态台账，`status`/`brief`/`table` 都从台账找日记。

## 工程源在哪：blend 入 git，glb 走 Release（12-04 改道）

**绑定工程 `.blend` 是本仓的工程源，直接入库、clone 即得**——云端 AI / 远程协作者 / 接手的人拿到仓就拿到骨架、权重、修改器栈，不需要先跑任何取回脚本。实测 17 件 62.2 MB，单件 2–12 MB，远低于 GitHub 100 MB 硬限（2026-12-04 `6df1f43`）。

**glb / obj / fbx 等派生产物不入库**，因为它们是 blend 的导出件：绑定方案一变就重出，两份并存就是双源分歧（改了 glb，下次从 blend 重建会全部抹掉）。需要时从 blend 重建（`deliver` 链），或按需挂 Release（`pack_stage.py` / `fetch.py` 保留为发布通道）。

> 旧口径「blend 也走 Release 附件、清单进 git 字节挂 Release」已于 12-04 推翻——那是清单-only 时代的说法，见 `AI-3d-model-library/docs/740` §一.5。任何据此认为「本仓 clone 不到工程文件」的表述都是过时的。
>
> 两个独角兽的交付 `.blend` 字节确实丢失（不是取回问题，是真丢），`status` 报 `DELIVERABLE_MISSING` 红为既定事实，需补字节或改指针，不能靠 Release 挂回自动解决。

## 冻结层（分发包）口径

成品之外，本仓还为每套服装维护**冻结层包**（一套服装的不变量，字节挂 Release）：

| 阶段 | 内容 | 体积（丛雨/校服） |
|---|---|---|
| L0-reference-art | 参考图/原始立绘 | 1 文件 0.7 MB |
| L1-reference-views | views（front/back/left）、三视图、姿势标准版 | 5 文件 5.3 MB |
| L2-raw-mesh | 智能网格 v1–v4 obj + basecolor/metallic/normal/roughness + mtl | 9 文件 17.0 MB |
| L3-uv | 智能UV v4 obj + uv-layout ×4 | 6 文件 9.2 MB |
| 合计 | | **21 文件，解压 32.1 MB（包 21.2 MB）** |

> 2026-12-03 早的上一版包因整目录纳入，把金豆腐的 glb/blend 算进了「校服」（39 文件 99.1 MB），已废弃并以冻结层口径重出。绑定成品**不进冻结层包**——它是资产级派生件，文件名前缀不足以区分服装归属（`congyu_jindoufu_v4` 是另一套服装），归属靠目录层级，不靠命名。

## 用法

```bash
git clone https://github.com/eghrhegpe/rigcheck-dist
cd rigcheck-dist

python3 fetch.py --list
python3 fetch.py "千恋万花-丛雨/校服" --dest ./in
python3 fetch.py "千恋万花-丛雨/校服" --dest ./in --stage L2-raw-mesh
python3 fetch.py "千恋万花-丛雨/校服" --dest ./in --verify-only
```

退出码：`0` 全通过 / `1` 有缺失或哈希不符 / `2` 参数错误。

> 中文文件名：Linux 上 unzip 裸跑会按 cp437 解成乱码。用 `unzip -O UTF-8`，或者直接用 `fetch.py`（走 Python zipfile，不依赖系统 unzip）。

## 冻结层够不够用

够——白模判据全部长在 obj 上，实测在无 Blender 的机器上可直接跑：

```
python3 obj_peek.py "in/.../智能网格/丛雨-校服-v4.obj"
python3 run.py g1gate   "in/.../智能网格/丛雨-校服-v4.obj"
```

v4 白模输出：`v=40569 f=28433 quad%=76.8 comp=1947 bnd=28547 nm=0`；g1gate 判定
`PASS_WITH_LIMITS`，5 项提醒（NEEDS_WELD / PART_WARN 12-47 / UV_GATE 1947 岛 /
FLIP_SHEET 72 绕向冲突 / FACING -X），4.7s。glb 坏了要能退回白模/UV 这一层归因，
这就是冻结层到 L3 为止的边界。

## 新增一套

1. 主机侧打包（默认只打冻结层，不含绑定件）：
   `python pack_stage.py <资产根目录> <服装> <输出zip>`
2. 建 release，tag 用 ASCII：`<资产拼音>-<服装拼音>-YYYY-MM-DD`
3. 生成 `<资产>/<服装>/asset.json`（含 release.tag / file / bytes / sha256 + 逐件 sha256）
4. 提交清单，不提交 zip

## 命名约定（踩过）

- **release 资产名必须 ASCII**。GitHub 会把中文名重写成 `-.-.-2026-12-03.zip`，所以包名用 `<资产拼音>-<服装拼音>-freeze-YYYY-MM-DD.zip`，中文只留在 `asset.json` 的 `id` 与 release 标题。
- 仓内路径可以中文（`千恋万花-丛雨/校服/asset.json`），git 用 UTF-8 存路径没问题。

## 现状（2026-12-04）

| 资产 | 阶段 | 状态 | 服装层 |
|---|---|---|---|
| 千恋万花-丛雨 | S5 | PASS_WITH_LIMITS | 和服（主指针）/ 校服 / 神刀服 / 居家服 |
| 千恋万花-常陆茉子 | S5 | PASS_WITH_LIMITS | 校服（主指针）/ 忍者服 / 休闲服 |
| 千恋万花-朝武芳乃 | S4 | PASS_WITH_LIMITS | 私服 / 居家服 |
| 千恋万花-鞍马小春 | S4 | PASS_WITH_LIMITS | — |
| 千恋万花-马庭芦花 | S5 | PASS_WITH_LIMITS | — |
| 永不枯萎的世界与终焉之花-莲 | S4 | PASS_WITH_LIMITS | 常服（主指针，含 VRM 变体） |
| 战舰少女-独角兽 | S4 | PASS_WITH_LIMITS（字节丢失） | — |
| 碧蓝航线-独角兽 | S4 | PASS_WITH_LIMITS（字节丢失） | — |

分发包四套（丛雨各服装）合计 87 文件 / 解压 171.0 MB / 包 122.3 MB；和服偏大因 tripo+混元两家生成源并存（生成端原始导出属不变量，默认保留）。

## 阶段判定按结构，不看扩展名

混元的 `生成源` 是扁平的 `原始/`，里面也有 `.glb`（原始导出）。若按扩展名判阶段，会把它误算成"绑定成品"。正确口径是先看路径是否在 `生成源*/` 下，再看子目录是否 `智能UV/`。
