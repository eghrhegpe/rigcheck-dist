# rigcheck-dist

3D 角色资产**全阶段件**的分发仓。给远程开发、外部协作者和其它 AI 取用。

本仓只放**清单**（KB 级），字节挂在 Release 附件里。原因见下。

## 为什么字节不进 git

- 单套服装全阶段件约 81 MB，21 套约 1.3–1.7 GB；
- GitHub 单文件硬限 100 MB，81 MB 已经贴着上限；
- git 历史里的二进制删不干净——删文件只删索引，blob 永久留在历史里，仓只会变大；
- 本仓 clone 应该是秒级，任何人拿到清单就能按需取某一阶段。

所以要分发的是「某套服装在某天冻结的一份可复验样本」：清单进仓（有 sha256），字节进 Release（可整条删除、不占仓体、匿名直链）。

## 结构

```
assets/<资产>/<服装>/asset.json   阶段清单 + 每件 sha256 + release 指向
fetch.py                          取回 + 校验（只依赖标准库）
```

## 用法

```bash
git clone https://github.com/eghrhegpe/rigcheck-dist
cd rigcheck-dist

python fetch.py --list                          # 看有哪些资产
python fetch.py "千恋万花-丛雨/校服" --dest ./in   # 下载 + 解压 + 逐件校验
python fetch.py "千恋万花-丛雨/校服" --dest ./in --stage L2-raw-mesh
python fetch.py "千恋万花-丛雨/校服" --dest ./in --verify-only
```

退出码：`0` 全通过 / `1` 有缺失或哈希不符 / `2` 参数错误。

> 中文文件名解压注意：Linux 上 `unzip` 裸跑会把 UTF-8 名字按 cp437 解成乱码。用 `unzip -O UTF-8 x.zip`，或直接用 `fetch.py`（走 Python zipfile，不依赖系统 unzip）。

## 阶段口径

| 阶段 | 内容 | 为什么要有 |
|---|---|---|
| L0-reference-art | 原始立绘 | 上游输入，判定「像不像」 |
| L1-reference-views | front/back/left、三视图 | 目视对比的机位 |
| L2-raw-mesh | 智能网格 v1–v4 obj + basecolor/metallic/normal/roughness + mtl | **白模判据长在 obj 上**：连通块/边界边/重合顶点、逐件 V/E/F、非流形 |
| L3-uv | 智能UV v4 obj + uv-layout | UV 岛、重叠、拉伸 |
| L4-rig-glb | 绑定成品 glb（多版本） | 对外交付格式 |
| L5-rig-blend | 绑定成品 blend | 可回溯的动作/骨骼源 |

只存 glb 不够：`run.py s3gate` 虽然吃 `obj|glb`，但焊接三数（`obj_peek x.obj`）、逐件体检（`part_peek x.obj`）、两版逐件 Δ 都在 obj 上量。glb 坏了要能退回白模/UV 那一层归因，否则只剩「成品坏了」。

## 新增一套

1. 主机侧（有 Blender + 资产）打包：
   `python pack_stage.py <资产根目录> <服装> <输出zip>`
2. 建 release，tag 用 ASCII：`<资产拼音>-<服装拼音>-YYYY-MM-DD`
3. 生成 `assets/<资产>/<服装>/asset.json`（含 release.tag / file / bytes / sha256 + 逐件 sha256）
4. 提交清单，不提交 zip

## 现状

- `千恋万花-丛雨/校服`：39 文件 / 81.1 MB，六阶段齐全，2026-12-03 冻结
