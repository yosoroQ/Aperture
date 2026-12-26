"""发布 GitHub Release 的辅助脚本（UTF-8 安全）。

功能:
    1. 创建 / 更新指定 tag 的 Release（已存在则更新，不会重复创建）；
    2. 上传 exe 附件；同名附件会先删除旧版再上传（用于替换新构建）；
    3. 修正已有 Release 的乱码说明（Windows PowerShell 的 Invoke-RestMethod
       默认用 ASCII 编码请求体，中文会变成 "?"）。

用法:
    # 发布/更新 v1.0.1 并替换 exe 附件
    python tools/publish_release.py --tag v1.0.1 --title "Aperture v1.0.1" \
        --notes tools/release_notes_v1.0.1.md --exe ..\\exe\\Aperture.exe

    # 只修正某个版本说明的乱码
    python tools/publish_release.py --fix-tag v1.0.0 --fix-notes tools/release_notes_v1.0.0.md
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.github.com"
UPLOAD = "https://uploads.github.com"
PROXY = os.environ.get("APERTURE_PROXY", "http://127.0.0.1:7897")
REPO = "yosoroQ/Aperture"


def get_token() -> str:
    """从 git credential helper 里取 GitHub 凭据（不落盘、不打印）。"""
    proc = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        capture_output=True, text=True, encoding="utf-8",
    )
    for line in proc.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("拿不到 GitHub 凭据，请先在 git 里配置好账号")


def request(method: str, url: str, token: str, body=None, raw: bytes = None,
            content_type: str = "application/json"):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "Aperture-publish",
    }
    data = raw
    if data is None and body is not None:
        # 关键：显式用 UTF-8 编码，否则中文会变成 "?"
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = content_type + "; charset=utf-8"
    elif raw is not None:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"https": PROXY, "http": PROXY}))
    try:
        with opener.open(req, timeout=180) as resp:
            payload = resp.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "ignore")
        raise SystemExit(f"{method} {url} -> HTTP {exc.code}\n{detail}") from exc
    return json.loads(payload.decode("utf-8")) if payload else {}


def read_notes(path: str | None) -> str:
    return Path(path).read_text(encoding="utf-8") if path else ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag")
    ap.add_argument("--title")
    ap.add_argument("--notes")
    ap.add_argument("--fix-notes", help="修正旧版本说明时使用的文案（默认与 --notes 相同）")
    ap.add_argument("--exe")
    ap.add_argument("--fix-tag", help="只修正该 tag 的 Release 说明")
    ap.add_argument("--draft", action="store_true")
    args = ap.parse_args()

    token = get_token()
    notes = read_notes(args.notes)
    fix_notes = read_notes(args.fix_notes) if args.fix_notes else notes

    # 1) 修正旧版本说明
    if args.fix_tag:
        rel = request("GET", f"{API}/repos/{REPO}/releases/tags/{args.fix_tag}", token)
        updated = request("PATCH", f"{API}/repos/{REPO}/releases/{rel['id']}",
                          token, body={"body": fix_notes})
        print(f"fixed release {updated['tag_name']} (id={updated['id']})")

    # 2) 创建或更新 Release
    if args.tag:
        rel = None
        try:
            rel = request("GET", f"{API}/repos/{REPO}/releases/tags/{args.tag}", token)
            print(f"release {args.tag} exists (id={rel['id']}), updating...")
            rel = request("PATCH", f"{API}/repos/{REPO}/releases/{rel['id']}", token,
                          body={"name": args.title or args.tag, "body": notes,
                                "draft": args.draft, "prerelease": False})
        except SystemExit as exc:
            if "HTTP 404" not in str(exc):
                raise
            print(f"release {args.tag} not found, creating...")
            rel = request("POST", f"{API}/repos/{REPO}/releases", token, body={
                "tag_name": args.tag, "name": args.title or args.tag, "body": notes,
                "draft": args.draft, "prerelease": False})
        print(f"release {rel['tag_name']} (id={rel['id']}) -> {rel['html_url']}")

        # 3) 上传附件（同名先删旧版）
        if args.exe:
            exe = Path(args.exe)
            for old in list(rel.get("assets", [])):
                if old["name"] == exe.name:
                    request("DELETE", f"{API}/repos/{REPO}/releases/assets/{old['id']}",
                            token)
                    print(f"deleted old asset {old['name']} (id={old['id']})")
            data = exe.read_bytes()
            url = f"{UPLOAD}/repos/{REPO}/releases/{rel['id']}/assets?name={exe.name}"
            asset = request("POST", url, token, raw=data,
                            content_type="application/octet-stream")
            print(f"uploaded {asset['name']} {asset['size']} bytes "
                  f"digest={asset.get('digest')} -> {asset['browser_download_url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
