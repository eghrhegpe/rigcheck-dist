#!/usr/bin/env python3
"""按 asset.json 取回并校验某套服装的全阶段件。

用法：
  python fetch.py --list
  python fetch.py "千恋万花-丛雨/校服" --dest ./in
  python fetch.py "千恋万花-丛雨/校服" --dest ./in --stage L2-raw-mesh
  python fetch.py "千恋万花-丛雨/校服" --dest ./in --verify-only

退出码：0 全部校验通过 / 1 有缺失或哈希不符 / 2 参数错误

只依赖标准库。字节在 Release 附件里，本仓只放清单——所以 clone 只有几 KB。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
BASE = "https://github.com/eghrhegpe/rigcheck-dist/releases/download"
UA = {"User-Agent": "rigcheck-dist-fetch/1"}


def load_all() -> dict[str, dict]:
    out = {}
    for p in sorted(ASSETS.glob("**/asset.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        out[data["id"]] = data
    return out


def cmd_list(catalog: dict[str, dict]) -> int:
    if not catalog:
        print("目录里还没有 asset.json")
        return 0
    for aid, a in catalog.items():
        stages = a.get("stages", {})
        total = sum(s["bytes"] for s in stages.values())
        print(f"{aid}")
        print(f"  冻结 {a['frozen_at']}  tag {a['release']['tag']}  "
              f"{len(a['files'])} 文件 / {total / 1048576:.1f} MB")
        for k in sorted(stages):
            s = stages[k]
            print(f"    {k:20} {s['count']:3} 个 {s['bytes'] / 1048576:7.1f} MB")
    return 0


def download(url: str, target: Path) -> str:
    target.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers=UA)
    h = hashlib.sha256()
    done = 0
    with urllib.request.urlopen(req, timeout=120) as r, open(target, "wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            h.update(chunk)
            done += len(chunk)
            if done % (16 << 20) < (1 << 20):
                print(f"   {done / 1048576:.0f} MB", flush=True)
    return h.hexdigest()


def verify(a: dict, dest: Path, stage: str | None) -> int:
    bad, miss, ok = [], [], 0
    for f in a["files"]:
        if stage and f["stage"] != stage:
            continue
        p = dest / f["path"]
        if not p.exists():
            miss.append(f["path"])
            continue
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        if digest != f["sha256"]:
            bad.append(f["path"])
        else:
            ok += 1
    scope = stage or "全部阶段"
    print(f"校验 {scope}：通过 {ok} / 缺失 {len(miss)} / 哈希不符 {len(bad)}")
    for x in miss[:10]:
        print("  缺失", x)
    for x in bad[:10]:
        print("  不符", x)
    return 0 if not miss and not bad else 1


def cmd_fetch(catalog: dict[str, dict], aid: str, dest: Path, stage: str | None,
              verify_only: bool) -> int:
    a = catalog.get(aid)
    if a is None:
        print(f"没有这个资产：{aid}", file=sys.stderr)
        print("可选：" + "、".join(catalog), file=sys.stderr)
        return 2
    if verify_only:
        return verify(a, dest, stage)

    rel = a["release"]
    zip_path = dest / rel["file"]
    if zip_path.exists() and hashlib.sha256(zip_path.read_bytes()).hexdigest() == rel["sha256"]:
        print(f"本地已有完整包 {zip_path.name}，跳过下载")
    else:
        url = f"{BASE}/{urllib.parse.quote(rel['tag'])}/{urllib.parse.quote(rel['file'])}"
        print(f"下载 {url}")
        got = download(url, zip_path)
        if got != rel["sha256"]:
            print(f"包哈希不符\n  期望 {rel['sha256']}\n  实际 {got}", file=sys.stderr)
            return 1
        print(f"包校验通过 {rel['sha256']}")

    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(dest)
    print(f"已解压到 {dest}")
    return verify(a, dest, stage)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=True, description="取回并校验全阶段件")
    ap.add_argument("asset", nargs="?", help="资产 id，例如 千恋万花-丛雨/校服")
    ap.add_argument("--dest", default="./in", help="解压目录，默认 ./in")
    ap.add_argument("--stage", default=None, help="只校验某个阶段，例如 L2-raw-mesh")
    ap.add_argument("--verify-only", action="store_true", help="只校验本地已有文件，不下载")
    ap.add_argument("--list", action="store_true", help="列出目录里所有资产")
    args = ap.parse_args(argv)

    catalog = load_all()
    if args.list or not args.asset:
        return cmd_list(catalog)
    return cmd_fetch(catalog, args.asset, Path(args.dest), args.stage, args.verify_only)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
