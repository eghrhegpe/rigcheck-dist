# rigcheck-dist

3D 角色资产**冻结层**的分发仓。给远程开发、外部协作者和其它 AI 取用。

本仓只放清单（KB 级），字节挂在 Release 附件里。

## 冻结什么、不冻结什么

**冻结层＝一套服装的不变量**，只有两块：

| 阶段 | 内容 | 体积（丛雨/校服） |
|---|---|---|
| L0-reference-art | 参考图/原始立绘 | 1 文件 0.7 MB |
| L1-reference-views | views（front/back/left）、三视图、姿势标准版 | 5 文件 5.3 MB |
| L2-raw-mesh | 智能网格 v1–v4 obj + basecolor/metallic/normal/roughness + mtl | 9 文件 17.0 MB |
| L3-uv | 智能UV v4 obj + uv-layout ×4 | 6 文件 9.2 MB |
| 合计 | | **21 文件，解压 32.1 MB（包 21.2 MB）** |

**绑定成品（glb/blend）不进冻结层**，理由是三条实测：

1. 它是派生件——绑定方案一变就重出，体积只会涨（丛雨 18 个成品已 66.9 MB，两个 v4 glb 占 26 MB）；
2. 它放在**资产级**目录（与各服装平级），多套服装的 glb/blend 混在一起；
3. 文件名前缀不足以区分归属——绑定成品里有 `congyu_school_v4.*`，也有 `congyu_jindoufu_v4.*`（金豆腐是另一套服装），还有 `congyu_rigged_v2` 这种看不出属于哪套的。

> 上一版包（2026-12-03 早）就是因为整目录纳入，把金豆腐的 glb/blend 算进了「校服」，39 文件 99.1 MB。已废弃并以冻结层口径重出。

## 为什么字节不进 git

- 冻结层单套 21 MB，21 套约 450 MB；如果连派生件一起存，单套就 100 MB 级；
- GitHub 单文件硬限 100 MB；
- git 历史里的二进制删不干净——删文件只删索引，blob 永久留在历史里；
- 本仓 clone 应该是秒级，任何人拿到清单就能按需取。

## 结构

```
assets/<资产>/<服装>/asset.json   阶段清单 + 每件 sha256 + release 指向
fetch.py                          取回 + 校验（只依赖标准库）
```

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
python3 run.py s3gate   "in/.../智能网格/丛雨-校服-v4.obj"
```

v4 白模输出：`v=40569 f=28433 quad%=76.8 comp=1947 bnd=28547 nm=0`；s3gate 判定
`PASS_WITH_LIMITS`，5 项提醒（NEEDS_WELD / PART_WARN 12-47 / UV_GATE 1947 岛 /
FLIP_SHEET 72 绕向冲突 / FACING -X），4.7s。glb 坏了要能退回白模/UV 这一层归因，
这就是冻结层到 L3 为止的边界。

## 新增一套

1. 主机侧打包（默认只打冻结层，不含绑定件）：
   `python pack_stage.py <资产根目录> <服装> <输出zip>`
2. 建 release，tag 用 ASCII：`<资产拼音>-<服装拼音>-YYYY-MM-DD`
3. 生成 `assets/<资产>/<服装>/asset.json`（含 release.tag / file / bytes / sha256 + 逐件 sha256）
4. 提交清单，不提交 zip

## 命名约定（踩过）

- **release 资产名必须 ASCII**。GitHub 会把中文名重写成 `-.-.-2026-12-03.zip`，所以包名用 `<资产拼音>-<服装拼音>-freeze-YYYY-MM-DD.zip`，中文只留在 `asset.json` 的 `id` 与 release 标题。
- 仓内路径可以中文（`assets/千恋万花-丛雨/校服/asset.json`），git 用 UTF-8 存路径没问题。

## 现状（2026-12-03）

| 资产/服装 | 文件 | 解压 | 包 | 生成源 |
|---|---|---|---|---|
| 千恋万花-丛雨/校服 | 21 | 32.1 MB | 21.2 MB | tripo3d-p2（智能网格 + 智能UV） |
| 千恋万花-丛雨/和服 | 29 | 92.3 MB | 68.5 MB | tripo3d-p2 + 混元3d-3.1 两家并存 |
| 千恋万花-丛雨/居家服 | 18 | 22.5 MB | 15.6 MB | tripo3d-p2 |
| 千恋万花-丛雨/神刀服 | 19 | 24.1 MB | 17.0 MB | tripo3d-p2 |

四套合计 87 文件 / 解压 171.0 MB / 包 122.3 MB。

和服偏大的原因：两家生成源同时保留（tripo 智能网格 16.4 MB + 混元 `原始/` 72.3 MB，其中混元原始导出 glb 单文件 30.1 MB，与同目录 obj 内容重叠）。这是生成端的原始导出，属不变量，默认保留；若要瘦身需先确认混元 glb 是否可弃。

## 阶段判定按结构，不看扩展名

混元的 `生成源` 是扁平的 `原始/`，里面也有 `.glb`（原始导出）。若按扩展名判阶段，会把它误算成"绑定成品"。正确口径是先看路径是否在 `生成源*/` 下，再看子目录是否 `智能UV/`。

