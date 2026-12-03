#!/usr/bin/env python3
"""主机侧打包：把一套资产打成 zip 并生成清单（freeze 冻结层 / deliver 交付层）。

清单进 git、字节挂 Release。本脚本只负责「算 sha + 打 zip + 写清单」，
上传 Release 用 `--upload`（走 gh CLI），或自己 `gh release create` 后回填 tag。

两种口径：

  freeze  —— 冻结层不变量（立绘/views/生成源/UV），源在 **rigcheck-assets**，
             按目录结构分阶段，不吃绑定成品。参数 `<资产>/<服装>`。
             清单落 `<资产>/<服装>/freeze.json`。
  deliver —— 交付层成品对（glb/blend/vrm），源在 **本仓（dist）**：
             从 `<资产>/asset.json` 账本指针取件（指针即 dist 相对路径），不扫目录——
             根治「文件名前缀不足以区分归属」。参数 `<资产>`。
             清单落 `<资产>/deliver.json`。

命名口径（与已发布的 4 条 freeze release 对齐）：
  freeze  tag  = <slug>-<服装slug>-<日期>          file = 同 tag + "-freeze-" 段
  deliver tag  = <slug>-deliver-<日期>             file = 同 tag + ".zip"
  （GitHub 会把中文名 Release 资产重写成乱码，所以一律 ASCII。）

用法：
  python pack_stage.py "千恋万花-丛雨/校服" --mode freeze  --dry
  python pack_stage.py "千恋万花-丛雨"      --mode deliver --upload

退出码：0 成功 / 1 有件缺失或哈希不符 / 2 参数错误
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
# 仓根运行时算，别写死字面量（AGENTS 硬规矩：闸门/工具判仓内路径一律从入参算）
ASSETS_DEFAULT = HERE.parent / "rigcheck-assets"

# 已知资产的 ASCII slug（Release 资产名必须 ASCII，中文会被 GitHub 重写成乱码）。
# 不在表里的资产必须 --slug 显式给，否则退出码 2——别猜拼音。
ASSET_SLUG = {
    "千恋万花-丛雨": "congyu",
    "千恋万花-常陆茉子": "matsuri",
    "千恋万花-朝武芳乃": "fangnai",
    "千恋万花-鞍马小春": "koharu",
    "千恋万花-马庭芦花": "luhua",
    "千恋万花-蕾娜": "rena",
    "战舰少女-独角兽": "unicorn-ijn",
    "碧蓝航线-独角兽": "unicorn-azur",
    "永不枯萎的世界与终焉之花-莲": "lian",
    "樱花云-所长": "suozhang",
}

# 服装 ASCII slug（仅 freeze 需要，用于 tag 区分同资产多套）。
# 先查 "资产/服装" 全键，再查服装名；都推不出则要求 --outfit-slug 显式给。
OUTFIT_SLUG = {
    "千恋万花-丛雨/校服": "school",
    "千恋万花-丛雨/和服": "wafuku",
    "千恋万花-丛雨/居家服": "jujiafu",
    "千恋万花-丛雨/神刀服": "shendaofu",
    "校服": "school", "和服": "wafuku", "居家服": "jujiafu",
    "神刀服": "shendaofu", "私服": "private", "忍者服": "ninja",
    "休闲服": "casual", "常服": "normal", "水手服": "sailor",
}


def resolve_asset_slug(asset: str, explicit: str | None) -> str | None:
    return explicit or ASSET_SLUG.get(asset)


def resolve_outfit_slug(asset: str, outfit: str, explicit: str | None) -> str | None:
    return explicit or OUTFIT_SLUG.get(f"{asset}/{outfit}") or OUTFIT_SLUG.get(outfit)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def classify_freeze(rel: Path) -> str | None:
    """按目录结构判阶段（不看扩展名——混元 原始/ 里的 .glb 曾被误判成绑定成品）。

    返回阶段名，或 None（不属于冻结层，跳过）。
    """
    parts = rel.parts  # 例：千恋万花-丛雨/校服/参考图/权威源立绘/xxx.png
    seg = set(parts)
    if "权威源立绘" in seg:
        return "L0-reference-art"
    if "三视图输入源" in seg or "整件三视图" in seg:
        return "L1-reference-views"
    # 生成源* 下：智能UV → L3；其余（智能网格/贴图生成/混元原始/高精度）→ L2
    gen = next((s for s in parts if s.startswith("生成源")), None)
    if gen:
        return "L3-uv" if "智能UV" in seg else "L2-raw-mesh"
    return None


def collect_freeze(assets_root: Path, asset: str, outfit: str) -> list[dict]:
    base = assets_root / asset / outfit
    if not base.exists():
        sys.exit(f"没有该服装目录：{base}")
    files = []
    for p in sorted(base.rglob("*")):
        if not p.is_file() or p.name.startswith("."):
            continue
        rel = p.relative_to(assets_root)
        stage = classify_freeze(rel)
        if stage is None:
            continue
        files.append({"stage": stage, "path": rel.as_posix(),
                      "bytes": p.stat().st_size, "sha256": sha256(p)})
    return files


def collect_deliver(asset: str) -> tuple[list[dict], list[str]]:
    """从本仓 dist 的 asset.json 账本指针取成品（主 + 各服装 + vrm）。

    指针是 dist 相对路径（如 千恋万花-丛雨/和服/绑定工作区（tripo-p2.0）/x.glb）。
    返回 (files, warnings)。
    """
    aj = HERE / asset / "asset.json"
    if not aj.exists():
        sys.exit(f"没有 dist 账本：{aj}")
    a = json.loads(aj.read_text(encoding="utf-8"))
    f = a.get("files", {})
    # (盘上相对路径, 期望sha) —— 主件 + outfits 各件 + vrm
    wanted: list[tuple[str, str | None]] = []
    for key in ("glb", "blend", "vrm"):
        if f.get(key):
            wanted.append((f[key], f.get(f"{key}_sha")))
    for outfit, of in (f.get("outfits") or {}).items():
        for key in ("glb", "blend", "vrm"):
            if of.get(key):
                wanted.append((of[key], of.get(f"{key}_sha")))
    files, warns = [], []
    seen = set()
    for rel, exp in wanted:
        if rel in seen:
            continue
        seen.add(rel)
        p = HERE / rel
        if not p.exists():
            warns.append(f"成品丢失（账本有指针、盘上无件）：{rel}")
            continue
        got = sha256(p)
        if exp and got != exp:
            warns.append(f"哈希与账本不符（重导没重固化？）：{rel}")
        files.append({"stage": "L4-deliverable", "path": rel,
                      "bytes": p.stat().st_size, "sha256": got})
    return files, warns


def build_manifest(asset: str, outfit: str | None, mode: str,
                   files: list[dict], slug: str, today: str,
                   outfit_slug: str | None = None) -> dict:
    stages: dict[str, dict] = {}
    for x in files:
        s = stages.setdefault(x["stage"], {"count": 0, "bytes": 0})
        s["count"] += 1
        s["bytes"] += x["bytes"]
    scope = "freeze" if mode == "freeze" else "deliver"
    id_ = f"{asset}/{outfit}" if outfit else asset
    # 已发布口径：freeze tag 不含 scope 段、file 含 -freeze-；deliver 两者同形
    if mode == "freeze":
        tag = f"{slug}-{outfit_slug}-{today}"
        fname = f"{slug}-{outfit_slug}-freeze-{today}.zip"
    else:
        tag = f"{slug}-deliver-{today}"
        fname = f"{tag}.zip"
    note = ("只冻结不变量（立绘/views/智能网格/智能UV），不含绑定成品。"
            if mode == "freeze" else
            "交付层成品对（glb/blend/vrm），从 dist 账本指针取件。"
            "云端开发/其它 AI 拿到本包即可复原交付件；过程石山不在内。")
    return {
        "id": id_, "asset": asset, "outfit": outfit, "scope": scope,
        "frozen_at": today, "note": note,
        "release": {"tag": tag, "file": fname, "bytes": 0, "sha256": ""},
        "stages": stages,
        "files": files,
    }


def write_zip(files: list[dict], root: Path, zip_path: Path) -> None:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for x in files:
            src = root / x["path"]
            z.write(src, x["path"])  # 用仓库相对路径入包，解压即落位


def upload_release(manifest: dict, zip_path: Path, title: str) -> None:
    tag = manifest["release"]["tag"]
    try:
        subprocess.run(["gh", "release", "create", tag, str(zip_path),
                        "--title", title], check=True, cwd=HERE)
    except FileNotFoundError:
        sys.exit("gh 不在 PATH，无法 --upload；去掉 --upload 手动建 release 后回填 tag")
    except subprocess.CalledProcessError as e:
        sys.exit(f"gh release create 失败（tag 可能已存在，先 gh release delete）：{e}")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="打包冻结层/交付层并生成清单")
    ap.add_argument("target", help="freeze: <资产>/<服装>；deliver: <资产>")
    ap.add_argument("--mode", choices=["freeze", "deliver"], default="freeze")
    ap.add_argument("--slug", default=None, help="ASCII slug（Release 资产名）；缺省查内置表")
    ap.add_argument("--outfit-slug", default=None,
                    help="服装 ASCII slug（freeze 必得，缺省查内置表）")
    ap.add_argument("--assets-root", default=str(ASSETS_DEFAULT),
                    help="freeze 源根（rigcheck-assets）；deliver 不吃此参数")
    ap.add_argument("--date", default=date.today().isoformat())
    ap.add_argument("--out", default=None, help="zip 输出目录，默认 <仓>/.pack/")
    ap.add_argument("--upload", action="store_true", help="gh release create 上传")
    ap.add_argument("--dry", action="store_true", help="只打印清单不写盘不打包")
    args = ap.parse_args(argv)

    seg = args.target.split("/")
    asset, outfit = seg[0], (seg[1] if len(seg) > 1 else None)

    if args.mode == "freeze":
        if not outfit:
            print("freeze 需要 <资产>/<服装>", file=sys.stderr)
            return 2
        assets_root = Path(args.assets_root).resolve()
        if not assets_root.exists():
            sys.exit(f"assets 根不存在：{assets_root}（--assets-root 指对）")
        files = collect_freeze(assets_root, asset, outfit)
        pack_root = assets_root
        manifest_path = HERE / asset / outfit / "freeze.json"
    else:
        files, warns = collect_deliver(asset)
        for w in warns:
            print("  !", w, file=sys.stderr)
        if warns:
            return 1
        pack_root = HERE
        manifest_path = HERE / asset / "deliver.json"

    if not files:
        print("没收到任何文件——检查路径与账本指针", file=sys.stderr)
        return 1

    # slug：显式 > 复用已有清单 tag 前缀 > 内置表
    slug = args.slug or _infer_slug(manifest_path, asset)
    if not slug:
        print(f"未知资产且无 --slug：{asset}（给个 ASCII slug）", file=sys.stderr)
        return 2
    outfit_slug = None
    if args.mode == "freeze":
        outfit_slug = resolve_outfit_slug(asset, outfit, args.outfit_slug)
        if not outfit_slug:
            print(f"未知服装且无 --outfit-slug：{asset}/{outfit}", file=sys.stderr)
            return 2

    manifest = build_manifest(asset, outfit, args.mode, files, slug, args.date,
                              outfit_slug)
    total = sum(x["bytes"] for x in files)
    print(f"[{args.mode}] {manifest['id']}  {len(files)} 件 / {total/1048576:.1f} MB")
    for k in sorted(manifest["stages"]):
        s = manifest["stages"][k]
        print(f"  {k:20} {s['count']:3} 个 {s['bytes']/1048576:7.1f} MB")

    if args.dry:
        print("--dry：未写盘未打包。清单预览：")
        print(json.dumps({k: manifest[k] for k in
                          ("id", "scope", "release", "stages")}, ensure_ascii=False, indent=1))
        return 0

    # 打包 → 回填包级 sha → 写清单
    out_dir = Path(args.out) if args.out else HERE / ".pack"
    zip_path = out_dir / manifest["release"]["file"]
    write_zip(files, pack_root, zip_path)
    manifest["release"]["bytes"] = zip_path.stat().st_size
    manifest["release"]["sha256"] = sha256(zip_path)
    print(f"包 {zip_path.name}  {manifest['release']['bytes']/1048576:.1f} MB  "
          f"sha256 {manifest['release']['sha256'][:16]}…")

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
    print(f"清单 → {manifest_path.relative_to(HERE)}")

    title = title_hint(manifest, asset, outfit, args.mode)
    if args.upload:
        upload_release(manifest, zip_path, title)
        print(f"已上传 release {manifest['release']['tag']}")
    else:
        print(f"（未上传）建 release：gh release create {manifest['release']['tag']} "
              f"{zip_path.name} --title '{title}'")
    return 0


def _infer_slug(manifest_path: Path, asset: str) -> str | None:
    """复用同资产已有清单 tag 的 slug 段（freeze/deliver 两种命名都剥掉尾部日期）。"""
    cands = [manifest_path, manifest_path.parent / "freeze.json",
             manifest_path.parent / "deliver.json",
             *manifest_path.parent.glob("*/freeze.json"),
             *manifest_path.parent.glob("*/deliver.json")]
    for cand in cands:
        if cand.exists():
            try:
                tag = json.loads(cand.read_text(encoding="utf-8"))["release"]["tag"]
            except Exception:
                continue
            # congyu-school-2026-12-03 / congyu-deliver-2026-12-03 → congyu
            head = re.sub(r"-(?:freeze|deliver)?-?\d{4}-\d{2}-\d{2}$", "", tag)
            for cut in ("-deliver", "-freeze", "-school", "-wafuku", "-jujiafu",
                        "-shendaofu", "-private", "-ninja", "-casual", "-normal",
                        "-sailor"):
                if head.endswith(cut):
                    head = head[: -len(cut)]
                    break
            if head in ASSET_SLUG.values():
                return head
    return ASSET_SLUG.get(asset)


def title_hint(m: dict, asset: str, outfit: str | None, mode: str) -> str:
    return f"{asset}" + (f" {outfit}" if outfit else "") + \
           (" 冻结层" if mode == "freeze" else " 交付层") + f" {m['frozen_at']}"


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
