#!/usr/bin/env python3
"""提交 Skill 作品到 Playground（product-arena 类挑战）。

用法:
    export PLAYGROUND_API=https://play.bohrium.com/api
    export PLAYGROUND_TOKEN=asp_...
    python3 submit.py --challenge-id product-arena-06-6d8cf72b --dir submission --dry-run
    python3 submit.py --challenge-id product-arena-06-6d8cf72b --dir submission

流程（按 /api/protocol 与 /api/docs/arm-bundles）:
    1) 打包 dir -> <name>.zip
    2) POST /api/challenges/{id}/attempts        创建 draft attempt
    3) POST /api/attempts/{attempt}/bundle       上传 zip（multipart，字段名必须为 bundle）
    4) POST /api/attempts/{attempt}/submit       提交（注意是 /submit，不是 /score）

重要警告（本题实测）:
    - bundle 上传的多部分字段名是 "bundle"（用 "file" 会报 "No bundle file provided"）。
    - 终结点是 /submit（用 /score 只触发平台通用评分，对 human_review_only 挑战返回 0）。
    - 本题 scoring.strategy = human_review_only，平台无自动评分；历史 84.33 分是走
      @paper2arm/playground-cli（playground submit）直接上传到 Harbor worker 产生的
      （该 CLI 不在公共 npm，来源 git.dp.tech，需在装有该 CLI 的环境执行）。
    - 因此：若目标是把 Skill 交给 Harbor 跑 3 个案例，应使用 playground-cli，而非本脚本。
      本脚本仅适用于平台 API 直传（draft -> bundle -> submit）的场景。

说明:
    - --dry-run 只打印将要执行的动作与打包清单，不触网写操作。
    - --skip-score 跳过第 4 步（提交），只创建 draft 并上传 bundle。
"""
import argparse
import json
import os
import sys
import time
import urllib.request
import urllib.error
import zipfile
from pathlib import Path


def api_base():
    return os.environ.get("PLAYGROUND_API", "https://play.bohrium.com/api").rstrip("/")


def token():
    t = os.environ.get("PLAYGROUND_TOKEN")
    if t:
        return t.strip()
    p = Path.home() / ".playground" / "token"
    if p.exists():
        return p.read_text().strip()
    sys.exit("缺少 PLAYGROUND_TOKEN（环境变量或 ~/.playground/token）")


def req(method, url, data=None, headers=None, timeout=60):
    h = {"Authorization": "Bearer " + token()}
    if headers:
        h.update(headers)
    r = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            return resp.status, body
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return 0, str(e)


def build_zip(src: Path, out: Path):
    files = []
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(src.rglob("*")):
            if p.is_dir() or "__pycache__" in p.parts:
                continue
            arc = p.relative_to(src.parent)
            z.write(p, arc)
            files.append(str(arc))
    return files


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--challenge-id", required=True)
    ap.add_argument("--dir", default="submission")
    ap.add_argument("--name", default="submission")
    ap.add_argument("--type", default="agent")
    ap.add_argument("--method", default="paper-structured-notes Skill")
    ap.add_argument("--outcome", default="partial")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--skip-score", action="store_true")
    a = ap.parse_args()

    src = Path(a.dir).resolve()
    if not (src / "SKILL.md").exists():
        sys.exit(f"{src} 下没有 SKILL.md，检查 --dir")

    print(f"[1/4] 打包 {src}")
    zpath = src.parent / f"{a.name}.zip"
    files = build_zip(src, zpath)
    print(f"      -> {zpath}  ({len(files)} 个文件, {zpath.stat().st_size} 字节)")

    if a.dry_run:
        print("\n[DRY-RUN] 将执行：")
        print(f"  POST {api_base()}/challenges/{a.challenge_id}/attempts  {{type:{a.type}, method:{a.method}, outcome:{a.outcome}}}")
        print(f"  POST {api_base()}/attempts/{{attempt_id}}/bundle  (multipart, file={zpath.name})")
        print(f"  POST {api_base()}/attempts/{{attempt_id}}/score")
        print("\n打包清单：")
        for f in files:
            print("   ", f)
        return

    # 2) 创建 attempt
    print("[2/4] 创建 attempt")
    payload = json.dumps({"type": a.type, "method": a.method, "outcome": a.outcome}).encode()
    st, body = req("POST", f"{api_base()}/challenges/{a.challenge_id}/attempts",
                   data=payload, headers={"Content-Type": "application/json"})
    print(f"      HTTP {st}: {body[:400]}")
    if st not in (200, 201):
        sys.exit("创建 attempt 失败（若提示需其它入口，请改用官方 playground-cli）")
    attempt_id = json.loads(body).get("id") or json.loads(body).get("attemptId")
    print(f"      attempt_id = {attempt_id}")

    # 3) 上传 bundle（multipart/form-data，字段名必须为 "bundle"）
    print("[3/4] 上传 bundle")
    boundary = "----skillboundary" + str(int(time.time()))
    zb = zpath.read_bytes()
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"bundle\"; filename=\"{zpath.name}\"\r\n"
        f"Content-Type: application/zip\r\n\r\n"
    ).encode() + zb + f"\r\n--{boundary}--\r\n".encode()
    st, resp = req("POST", f"{api_base()}/attempts/{attempt_id}/bundle", data=body,
                   headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}, timeout=300)
    print(f"      HTTP {st}: {resp[:400]}")
    if st not in (200, 201):
        print("      bundle 上传未成功；尝试仍已创建，可在网页端补传或改用官方 CLI。")

    # 4) 提交（终结点是 /submit，不是 /score）
    if not a.skip_score:
        print("[4/4] 提交评分")
        st, resp = req("POST", f"{api_base()}/attempts/{attempt_id}/submit", data=b"{}",
                       headers={"Content-Type": "application/json"}, timeout=300)
        print(f"      HTTP {st}: {resp[:400]}")

    print(json.dumps({"challenge_id": a.challenge_id, "attempt_id": attempt_id,
                      "zip": str(zpath), "files": len(files)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
