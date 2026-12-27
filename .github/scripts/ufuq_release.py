#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""أُفق: يربط ملف الـAPK اللي تحت ufuq/ بإصدار (Release) على GitHub
ويحوّل رابط التحميل في ufuq/version.json على ملف الإصدار، عشان عدد
التحميلات يتحسب على GitHub.

بيشتغل لوحده في GitHub Actions على كل دفعة بتغيّر ملف APK أو version.json.
لو كل حاجة متظبطة ما بيعملش أي تغيير.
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
APP_DIR = "ufuq"
API = "https://api.github.com"


def api(method, path, body=None, base=API, raw=None, content_type=None):
    data = None
    headers = {
        "Authorization": "Bearer " + TOKEN,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "ufuq-release-sync",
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
    d = os.path.join(ROOT, APP_DIR)
    if not os.path.isdir(d):
        return None
    apks = [f for f in os.listdir(d) if re.match(r"^ufuq-[\d.]+\.apk$", f, re.I)]
    if not apks:
        return None
    apks.sort(key=version_key, reverse=True)
    return apks[0]


def main():
    apk = find_apk()
    if not apk:
        print("مفيش ملف APK لسه في ufuq/")
        return
    version = apk[len("ufuq-"):-len(".apk")]
    tag = "ufuq-v" + version
    apk_path = os.path.join(ROOT, APP_DIR, apk)
    ver_path = os.path.join(ROOT, APP_DIR, "version.json")

    meta = {}
    if os.path.exists(ver_path):
        with open(ver_path, encoding="utf-8") as f:
            meta = json.load(f)
    notes = (meta.get("notes") or "").strip()
    body = notes + ("\n\n" if notes else "") + (
        "ملف تثبيت تطبيق أُفق — الإصدار %s (أندرويد 5 فأحدث).\n" % version
    )

    release = api("GET", "/repos/%s/releases/tags/%s" % (REPO, tag))
    if release is None:
        release = api("POST", "/repos/%s/releases" % REPO, {
            "tag_name": tag,
            "target_commitish": "main",
            "name": "أُفق %s" % version,
            "body": body,
            "draft": False,
            "prerelease": False,
        })
        print("created release", tag)
    else:
        print("release exists", tag)

    asset = next((a for a in (release.get("assets") or []) if a.get("name") == apk), None)
    if asset is not None and asset.get("size") != os.path.getsize(apk_path):
        print("asset differs in size (%s vs %s) — replacing it" % (asset.get("size"), os.path.getsize(apk_path)))
        api("DELETE", "/repos/%s/releases/assets/%s" % (REPO, asset["id"]))
        asset = None
    if asset is None:
        with open(apk_path, "rb") as f:
            payload = f.read()
        upload = release["upload_url"].split("{")[0] + "?name=" + apk
        asset = api("POST", "", raw=payload, base=upload,
                    content_type="application/vnd.android.package-archive")
        print("uploaded asset", apk, asset.get("size"), "bytes")
    else:
        print("asset already there:", apk, asset.get("download_count"), "downloads")

    # شيل الإصدارات القديمة اللي من غير أي تحميل، بس اسيب النسخة السابقة
    # اللي قبل الحالية كنسخة رجوع (rollback)
    try:
        cur = tuple(int(x) for x in version.split("."))
        older = []
        for rel in api("GET", "/repos/%s/releases?per_page=100" % REPO) or []:
            tag_old = rel.get("tag_name") or ""
            m = re.match(r"^ufuq-v(\d+(?:\.\d+)*)$", tag_old)
            if not m:
                continue
            key = tuple(int(x) for x in m.group(1).split("."))
            if key >= cur:
                continue
            older.append((key, rel))
        older.sort(key=lambda kv: kv[0], reverse=True)
        for i, (key, rel) in enumerate(older):
            if i == 0:
                print("keeping rollback release", rel.get("tag_name"))
                continue
            counts = [int(a.get("download_count") or 0) for a in (rel.get("assets") or [])]
            if (not counts) or sum(counts) == 0:
                api("DELETE", "/repos/%s/releases/%s" % (REPO, rel["id"]))
                print("removed stale release", rel.get("tag_name"))
    except Exception as exc:  # noqa: BLE001
        print("cleanup skipped:", exc)

    url = asset["browser_download_url"]
    if os.path.exists(ver_path):
        with open(ver_path, encoding="utf-8") as f:
            text = f.read()
        new = re.sub(r'"url"\s*:\s*"[^"]*"', '"url": %s' % json.dumps(url), text, count=1)
        if new != text:
            with open(ver_path, "w", encoding="utf-8") as f:
                f.write(new)
            print("version.json url ->", url)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print("failed: %s" % exc, file=sys.stderr)
        raise
