#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""يخلّي كل نسخة APK في الموقع ليها إصدار (Release) على GitHub، ويحوّل
روابط التحميل في index.html وversion.json على ملف الإصدار، عشان عدد
التحميلات يتحسب في GitHub من غير أي خدمة تانية.

بيشتغل لوحده في GitHub Actions على كل دفعة (push) — ولو كل حاجة متظبطة
ما بيعملش أي تغيير.
"""

import json
import os
import re
import sys
import urllib.error
import urllib.request

REPO = os.environ.get("GITHUB_REPOSITORY", "tabsira-app/tabsira-app.github.io")
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SITE = "https://tabsira-app.github.io/"
API = "https://api.github.com"


def api(method, path, body=None, base=API, raw=None, content_type=None):
    data = None
    headers = {
        "Authorization": "Bearer " + TOKEN,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "tabsira-release-sync",
    }
    if raw is not None:
        data = raw
        headers["Content-Type"] = content_type or "application/octet-stream"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(base + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            payload = r.read()
            return json.loads(payload) if payload else {}
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def version_key(name):
    m = re.search(r"(\d+(?:\.\d+)*)\.apk$", name, re.I)
    if not m:
        return ()
    return tuple(int(p) for p in m.group(1).split("."))


def find_apk():
    apks = [f for f in os.listdir(ROOT) if re.match(r"^tabsira-[\d.]+\.apk$", f, re.I)]
    if not apks:
        return None
    apks.sort(key=version_key, reverse=True)
    return apks[0]


def read_json(path):
    try:
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def ensure_release(apk):
    version = apk[len("tabsira-"):-len(".apk")]
    tag = "v" + version
    meta = read_json("version.json") or {}
    name = "تبصرة %s" % version
    notes = (meta.get("notes") or "").strip()
    body = notes + ("\n\n" if notes else "") + (
        "ملف تثبيت تطبيق تبصرة — الإصدار %s (أندرويد 5 فأحدث).\n"
        "نزّل الملف %s، افتحه، واسمح بالتثبيت من هذا المصدر.\n\n"
        "عدد التحميلات بيظهر تحت اسم الملف هنا، وفي صفحة الإحصاءات: %sstats/" % (version, apk, SITE)
    )

    release = api("GET", "/repos/%s/releases/tags/%s" % (REPO, tag))
    if release is None:
        release = api("POST", "/repos/%s/releases" % REPO, {
            "tag_name": tag,
            "target_commitish": "main",
            "name": name,
            "body": body,
            "draft": False,
            "prerelease": False,
        })
        print("created release", tag)
    else:
        print("release exists", tag)

    assets = release.get("assets") or []
    asset = next((a for a in assets if a.get("name") == apk), None)
    if asset is None:
        path = os.path.join(ROOT, apk)
        with open(path, "rb") as f:
            payload = f.read()
        upload = release["upload_url"].split("{")[0] + "?name=" + apk
        asset = api("POST", "", raw=payload, base=upload,
                    content_type="application/vnd.android.package-archive")
        print("uploaded asset", apk, asset.get("size"), "bytes")
    else:
        print("asset already on release", apk, asset.get("download_count"), "downloads")

    return tag, asset["browser_download_url"]


def rewrite(apk, url):
    changed = []

    idx_path = os.path.join(ROOT, "index.html")
    if os.path.exists(idx_path):
        with open(idx_path, encoding="utf-8") as f:
            html = f.read()
        new = re.sub(r'href="%s"' % re.escape(apk), 'href="%s"' % url, html)
        if new != html:
            with open(idx_path, "w", encoding="utf-8") as f:
                f.write(new)
            changed.append("index.html")

    ver_path = os.path.join(ROOT, "version.json")
    if os.path.exists(ver_path):
        with open(ver_path, encoding="utf-8") as f:
            text = f.read()
        new = re.sub(r'"url"\s*:\s*"[^"]*%s"' % re.escape(apk), '"url": "%s"' % url, text)
        if new != text:
            with open(ver_path, "w", encoding="utf-8") as f:
                f.write(new)
            changed.append("version.json")

    return changed


def main():
    apk = find_apk()
    if not apk:
        print("مفيش ملف APK في جذر المستودع — مش محتاج حاجة")
        return
    tag, url = ensure_release(apk)
    changed = rewrite(apk, url)
    print("apk=%s tag=%s url=%s changed=%s" % (apk, tag, url, ",".join(changed) or "-"))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print("failed: %s" % exc, file=sys.stderr)
        raise
