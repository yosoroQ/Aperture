"""发布 GitHub Release 的辅助脚本（UTF-8 安全）。

功能:
    1. 修正已有 Release 的乱码说明（Windows PowerShell 的 Invoke-RestMethod
       默认用 ASCII 编码请求体，中文会变成 "?"）；
    2. 创建新版本 Release；
    3. 上传 exe 附件。

用法:
    python tools/publish_release.py --tag v1.0.1 --title "Aperture v1.0.1" \
        --exe ..\\exe\\Aperture.exe --notes notes.md
    python tools/publish_release.py --fix-tag v1.0.0 --notes notes.md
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
    with opener.open(req, timeout=120) as resp:
        payload = resp.read()
    return json.loads(payload.decode("utf-8")) if payload else {}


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
    notes = ""
    if args.notes:
        notes = Path(args.notes).read_text(encoding="utf-8")
    fix_notes = notes
    if args.fix_notes:
        fix_notes = Path(args.fix_notes).read_text(encoding="utf-8")

    # 1) 修正旧版本说明
    if args.fix_tag:
        rel = request("GET", f"{API}/repos/yosoroQ/Aperture/releases/tags/{args.fix_tag}",
                      token)
        updated = request("PATCH", f"{API}/repos/yosoroQ/Aperture/releases/{rel['id']}",
                          token, body={"body": fix_notes})
        print(f"fixed release {updated['tag_name']} (id={updated['id']})")

    # 2) 新建 Release
    if args.tag:
        payload = {
            "tag_name": args.tag,
            "name": args.title or args.tag,
            "body": notes,
            "draft": args.draft,
            "prerelease": False,
        }
        rel = request("POST", f"{API}/repos/yosoroQ/Aperture/releases", token, body=payload)
        print(f"created release {rel['tag_name']} (id={rel['id']}) -> {rel['html_url']}")

        # 3) 上传附件
        if args.exe:
            exe = Path(args.exe)
            data = exe.read_bytes()
            url = (f"{UPLOAD}/repos/yosoroQ/Aperture/releases/{rel['id']}"
                   f"/assets?name={exe.name}")
            asset = request("POST", url, token, raw=data,
                            content_type="application/octet-stream")
            print(f"uploaded {asset['name']} {asset['size']} bytes "
                  f"-> {asset['browser_download_url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
