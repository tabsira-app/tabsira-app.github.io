#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""يخلّي كل نسخة APK في الموقع ليها إصدار (Release) على GitHub، ويحوّل
روابط التحميل في الصفحات على ملف الإصدار، عشان عدد التحميلات يتحسب في
GitHub من غير أي خدمة تانية.

نفس الطريقة لكل تطبيقات الموقع:
  • تبصرة      — tabsira-X.Y.Z.apk في الجذر، الإصدار vX.Y.Z
  • تبصرة تيوب — tabsiratube/download/tabsiratube-X.Y.Z.apk، الإصدار tube-vX.Y.Z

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

# كل تطبيق: مكان الملفات، شكل الوسم، والملفات اللي رابط التحميل بيتحوّل فيها
APPS = [
    {
        "key": "tabsira",
        "title": "تبصرة",
        "dir": ".",
        "apk_re": r"^tabsira-[\d.]+\.apk$",
        "prefix": "tabsira-",
        "tag_prefix": "v",
        "newest_only": True,
        "version_json": "version.json",
        "stats_url": SITE + "stats/",
        "links": [{"file": "index.html", "href": "{apk}"}],
    },
    {
        "key": "tabsiratube",
        "title": "تبصرة تيوب",
        "dir": "tabsiratube/download",
        "apk_re": r"^tabsiratube-[\d.]+\.apk$",
        "prefix": "tabsiratube-",
        "tag_prefix": "tube-v",
        "newest_only": False,
        "version_json": None,
        "stats_url": SITE + "tabsiratube/stats/",
        "links": [
            {"file": "tabsiratube/index.html", "href": "download/{apk}"},
            {"file": "tabsiratube/releases.html", "href": "download/{apk}"},
        ],
    },
]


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


def read_json(path):
    try:
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def apk_list(app):
    d = os.path.join(ROOT, app["dir"])
    if not os.path.isdir(d):
        return []
    names = [f for f in os.listdir(d) if re.match(app["apk_re"], f, re.I)]
    names.sort(key=version_key, reverse=True)
    return names[:1] if app["newest_only"] else names


def release_body(app, version, apk):
    notes = ""
    if app.get("version_json"):
        meta = read_json(app["version_json"]) or {}
        notes = (meta.get("notes") or "").strip()
    body = notes + ("\n\n" if notes else "")
    body += (
        "ملف تثبيت تطبيق %s — الإصدار %s (أندرويد 5 فأحدث).\n"
        "نزّل الملف %s، افتحه، واسمح بالتثبيت من هذا المصدر.\n\n"
        "عدد التحميلات بيظهر جنب اسم الملف هنا، وفي صفحة الإحصاءات: %s"
        % (app["title"], version, apk, app["stats_url"])
    )
    return body


def ensure_release(app, apk):
    version = apk[len(app["prefix"]):-len(".apk")]
    tag = app["tag_prefix"] + version
    path = os.path.join(ROOT, app["dir"], apk)
    size = os.path.getsize(path)

    release = api("GET", "/repos/%s/releases/tags/%s" % (REPO, tag))
    if release is None:
        release = api("POST", "/repos/%s/releases" % REPO, {
            "tag_name": tag,
            "target_commitish": "main",
            "name": "%s %s" % (app["title"], version),
            "body": release_body(app, version, apk),
            "draft": False,
            "prerelease": False,
        })
        print("created release", tag)
    else:
        print("release exists", tag)

    assets = release.get("assets") or []
    asset = next((a for a in assets if a.get("name") == apk), None)
    if asset is not None and asset.get("size") != size:
        print("asset differs in size (%s vs %s) — replacing it" % (asset.get("size"), size))
        api("DELETE", "/repos/%s/releases/assets/%s" % (REPO, asset["id"]))
        asset = None
    if asset is None:
        with open(path, "rb") as f:
            payload = f.read()
        upload = release["upload_url"].split("{")[0] + "?name=" + apk
        asset = api("POST", "", raw=payload, base=upload,
                    content_type="application/vnd.android.package-archive")
        print("uploaded asset", apk, asset.get("size"), "bytes")
    else:
        print("asset already on release", apk, asset.get("download_count"), "downloads")

    return tag, asset["browser_download_url"]


def rewrite(app, apk, url):
    changed = []
    for spec in app["links"]:
        path = os.path.join(ROOT, spec["file"])
        if not os.path.exists(path):
            continue
        href = spec["href"].format(apk=apk)
        with open(path, encoding="utf-8") as f:
            html = f.read()
        new = html.replace('href="%s"' % href, 'href="%s"' % url)
        if new != html:
            with open(path, "w", encoding="utf-8") as f:
                f.write(new)
            changed.append(spec["file"])

    if app.get("version_json"):
        ver_path = os.path.join(ROOT, app["version_json"])
        if os.path.exists(ver_path):
            with open(ver_path, encoding="utf-8") as f:
                text = f.read()
            new = re.sub(r'"url"\s*:\s*"[^"]*%s"' % re.escape(apk),
                         '"url": "%s"' % url, text)
            if new != text:
                with open(ver_path, "w", encoding="utf-8") as f:
                    f.write(new)
                changed.append(app["version_json"])

    return changed


def main():
    for app in APPS:
        apks = apk_list(app)
        if not apks:
            print("%s: مفيش ملف APK — مش محتاج حاجة" % app["key"])
            continue
        for apk in apks:
            tag, url = ensure_release(app, apk)
            changed = rewrite(app, apk, url)
            print("%s: apk=%s tag=%s url=%s changed=%s"
                  % (app["key"], apk, tag, url, ",".join(changed) or "-"))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print("failed: %s" % exc, file=sys.stderr)
        raise
