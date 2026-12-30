#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""يبني صفحات إحصاءات التحميل من بيانات GitHub نفسها (عدد تحميلات ملفات
الـAPK في صفحة الإصدارات)، ويحدّث رقم العدّاد في صفحات الموقع.

نفس الصفحة لكل تطبيقات الموقع:
  • تبصرة      — stats/index.html + stats/history.json
  • تبصرة تيوب — tabsiratube/stats/index.html + tabsiratube/stats/history.json
                 والرقم بيتحط كمان في tabsiratube/index.html وreleases.html

بيشتغل جوه GitHub Actions، ومحتاج توكن فيه صلاحية قراءة الإصدارات
(GITHUB_TOKEN المدمج كفاية).
"""

import datetime
import html
import json
import os
import re
import sys
import urllib.request
from zoneinfo import ZoneInfo

REPO = os.environ.get("GITHUB_REPOSITORY", "tabsira-app/tabsira-app.github.io")
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
TZ = ZoneInfo("Africa/Cairo")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

MONTHS = [
    "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
    "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
]

TUBE_ICON = (
    "<link rel=\"icon\" href=\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' "
    "viewBox='0 0 108 108'%3E%3Cpath fill='%23123247' d='M0,24A24,24 0 0 1 24,0H84A24,24 0 0 1 "
    "108,24V84A24,24 0 0 1 84,108H24A24,24 0 0 1 0,84Z'/%3E%3Cpath fill='%23D9B15C' "
    "d='M43,34 43,74 75,54Z'/%3E%3C/svg%3E\">"
)

APPS = [
    {
        "key": "tabsira",
        "asset_prefix": "tabsira-",
        "out_dir": "stats",
        "title": "تبصرة · إحصاءات التحميل",
        "heading": "إحصاءات التحميل",
        "sub": "تطبيق تبصرة · الأرقام من GitHub نفسه، من غير أي وسيط",
        "icon": '<link rel="icon" href="../assets/favicon.png" type="image/png">',
        "font_css": "",
        "body_font": '"Noto Naskh Arabic","Noto Sans Arabic","Droid Arabic Naskh","Segoe UI",Tahoma,Arial,sans-serif',
        "back_href": "../",
        "back_text": "صفحة التحميل",
        "footer_name": "تبصرة · إحصاءات التحميل",
        "footer_extra": '    <div>التطبيق مدرج على <a href="https://www.appgeolist.com">AppGeoList</a></div>\n',
        "meta_app": "تطبيق تبصرة",
        "counter_pages": [],
        "notes": [
            "كل مرة حد بينزّل ملف الـAPK من صفحة الإصدارات بتتحسب هنا، والرقم جاي من GitHub مباشرة.",
            "لو نفس الشخص نزّل أكتر من مرة، بتتحسب كل مرة. يعني الرقم ده عدد التحميلات، وممكن يكون أكتر من عدد الأشخاص.",
            "التحميلات اللي حصلت قبل ما ننقل الملف لصفحة الإصدارات (٢٦ ديسمبر ٢٠٢٦) مش محسوبة هنا، لأن الملف وقتها كان بيتحمّل من غير عدّاد.",
            "GitHub بيجمّع الأرقام ويحدّثها كل ١٠ دقايق تقريباً، فممكن الرقم يظهر متأخر شوية.",
            "العدّ بدأ ٢٦ ديسمبر ٢٠٢٦، فـ«النهارده» و«آخر ٧ أيام» بيساووا الإجمالي لحد ما تعدّي أول ٧ أيام.",
            "الصفحة بتتحدث تلقائياً كل ٣ ساعات، وأول ما تنشر نسخة جديدة بتتحدث على طول.",
        ],
    },
    {
        "key": "tabsiratube",
        "asset_prefix": "tabsiratube-",
        "out_dir": "tabsiratube/stats",
        "title": "تبصرة تيوب · إحصاءات التحميل",
        "heading": "إحصاءات التحميل",
        "sub": "تبصرة تيوب · الأرقام من GitHub نفسه، من غير أي وسيط",
        "icon": TUBE_ICON,
        "font_css": (
            '@font-face{font-family:"Almarai";src:url("../assets/fonts/Almarai-Regular.ttf") '
            'format("truetype");font-weight:400;font-display:swap}\n'
            '@font-face{font-family:"Almarai";src:url("../assets/fonts/Almarai-Bold.ttf") '
            'format("truetype");font-weight:700;font-display:swap}\n'
        ),
        "body_font": '"Almarai","Segoe UI",Tahoma,Arial,sans-serif',
        "back_href": "../",
        "back_text": "صفحة تحميل تبصرة تيوب",
        "footer_name": "تبصرة تيوب · إحصاءات التحميل",
        "footer_extra": "",
        "meta_app": "تبصرة تيوب",
        "sort": "version",
        "counter_pages": ["tabsiratube/index.html", "tabsiratube/releases.html"],
        "notes": [
            "كل مرة حد بينزّل ملف الـAPK من صفحة الإصدارات بتتحسب هنا، والرقم جاي من GitHub مباشرة.",
            "لو نفس الشخص نزّل أكتر من مرة، بتتحسب كل مرة. يعني الرقم ده عدد التحميلات، وممكن يكون أكتر من عدد الأشخاص.",
            "التحميلات اللي حصلت قبل ٣٠ ديسمبر ٢٠٢٦ (قبل ما ننقل الملفات لصفحة الإصدارات) مش محسوبة هنا، لأن الملف وقتها كان بيتحمّل من غير عدّاد.",
            "GitHub بيجمّع الأرقام ويحدّثها كل ١٠ دقايق تقريباً، فممكن الرقم يظهر متأخر شوية.",
            "العدّ بدأ ٣٠ ديسمبر ٢٠٢٦، فـ«النهارده» و«آخر ٧ أيام» بيساووا الإجمالي لحد ما تعدّي أول ٧ أيام.",
            "الصفحة بتتحدث تلقائياً كل ٣ ساعات، وأول ما تنشر نسخة جديدة بتتحدث على طول.",
        ],
    },
]

COUNTER_RE = re.compile(r'(<b class="n" data-dl-count>)([^<]*)(</b>)')


def api(path):
    req = urllib.request.Request(
        "https://api.github.com" + path,
        headers={
            "Authorization": "Bearer " + TOKEN,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "tabsira-stats",
        },
    )
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.load(r)


def version_key(name):
    m = re.search(r"(\d+(?:\.\d+)*)\.apk$", name or "", re.I)
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def fmt_int(n):
    return "{:,}".format(int(n))


def fmt_size(b):
    try:
        b = int(b)
    except (TypeError, ValueError):
        return "-"
    return "{:.1f} ميجا".format(b / 1000000.0)


def ar_date(d):
    return "{} {} {}".format(d.day, MONTHS[d.month - 1], d.year)


def ar_datetime(dt):
    hour = dt.hour % 12 or 12
    suffix = "ص" if dt.hour < 12 else "م"
    return "%s، %d:%02d %s" % (ar_date(dt), hour, dt.minute, suffix)


def collect(asset_prefix):
    releases = api("/repos/%s/releases?per_page=100" % REPO)
    rows = []
    total = 0
    by_asset = {}
    for rel in releases:
        if rel.get("draft"):
            continue
        tag = rel.get("tag_name") or ""
        published = rel.get("published_at") or rel.get("created_at") or ""
        for asset in rel.get("assets") or []:
            name = asset.get("name") or ""
            if not name.lower().endswith(".apk"):
                continue
            # كل تطبيق ليه إصداراته وصفحته — كل صفحة بتحسب ملفات تطبيقها بس
            if not name.lower().startswith(asset_prefix):
                continue
            count = int(asset.get("download_count") or 0)
            total += count
            by_asset[name] = by_asset.get(name, 0) + count
            rows.append(
                {
                    "tag": tag,
                    "name": name,
                    "size": asset.get("size") or 0,
                    "count": count,
                    "url": asset.get("browser_download_url") or "",
                    "published": published,
                }
            )
    rows.sort(key=lambda r: (r["published"], r["count"]), reverse=True)
    return total, rows, by_asset


def load_history(out_dir):
    path = os.path.join(ROOT, out_dir, "history.json")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        snaps = data.get("snapshots") or []
        return [s for s in snaps if isinstance(s, dict) and "d" in s and "total" in s]
    except (OSError, ValueError):
        return []


def update_counters(pages, total):
    changed = []
    for rel in pages:
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            text = f.read()
        new = COUNTER_RE.sub(lambda m: m.group(1) + fmt_int(total) + m.group(3), text)
        if new != text:
            with open(path, "w", encoding="utf-8") as f:
                f.write(new)
            changed.append(rel)
    return changed


def run_app(app, now):
    total, rows, by_asset = collect(app["asset_prefix"])
    if app.get("sort") == "version":
        rows.sort(key=lambda r: version_key(r["name"]), reverse=True)
    today = now.date()

    snaps = load_history(app["out_dir"])
    entry = {"d": today.isoformat(), "total": total, "by_asset": by_asset}
    snaps = [s for s in snaps if s.get("d") != entry["d"]]
    snaps.append(entry)
    snaps.sort(key=lambda s: s["d"])
    snaps = snaps[-400:]

    # العدّ بدأ النهارده: مفيش قياس قبل كده، فكل التحميلات محسوبة على النهارده.
    prev = [s for s in snaps if s["d"] < entry["d"]]
    today_delta = (total - int(prev[-1]["total"])) if prev else total

    week_ago = (today - datetime.timedelta(days=7)).isoformat()
    older = [s for s in snaps if s["d"] <= week_ago]
    week_delta = (total - int(older[-1]["total"])) if older else total

    out_dir = os.path.join(ROOT, app["out_dir"])
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "history.json"), "w", encoding="utf-8") as f:
        json.dump({"snapshots": snaps}, f, ensure_ascii=False, indent=1)
        f.write("\n")

    page = render(app, total, rows, today_delta, week_delta, now)
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)

    changed = update_counters(app["counter_pages"], total)
    print("%s: total=%d assets=%d today=%s week=%s counters=%s"
          % (app["key"], total, len(rows), today_delta, week_delta,
             ",".join(changed) or "-"))


def render(app, total, rows, today_delta, week_delta, now):
    e = html.escape

    def delta(v):
        if v is None:
            return "—"
        return fmt_int(v)

    if rows:
        table_rows = "\n".join(
            '      <tr><td class="v">{ver}</td><td class="f">{name}</td>'
            '<td class="s">{size}</td><td class="n">{count}</td></tr>'.format(
                ver=e(r["tag"] or "-"),
                name=e(r["name"]),
                size=e(fmt_size(r["size"])),
                count=e(fmt_int(r["count"])),
            )
            for r in rows
        )
    else:
        table_rows = '      <tr><td colspan="4" class="empty">لسه مفيش ملفات مرفوعة في صفحة الإصدارات.</td></tr>'

    notes = "\n".join("      <li>%s</li>" % e(n) for n in app["notes"])

    return """<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="عدد مرات تحميل {meta_app}، محدَّث تلقائياً من أرقام GitHub.">
<meta name="theme-color" content="#0d1512">
{icon}
<style>
  {font_css}html,body{{margin:0;padding:0}}
  html{{-webkit-text-size-adjust:100%}}
  body{{
    background:#0d1512;
    background-image:linear-gradient(180deg,#0b1a16 0%,#0d1512 40%,#0a120f 100%);
    color:#f5f8f6;
    font-family:{body_font};
    font-size:16px;
    line-height:1.8;
  }}
  .wrap{{max-width:760px;margin:0 auto;padding:18px 12px 40px}}
  .card{{
    background-color:rgba(11,24,21,0.85);
    border:1px solid rgba(255,255,255,0.16);
    border-radius:22px;
    box-shadow:0 12px 34px rgba(0,0,0,0.42);
    padding:20px 16px;
    margin:0 0 14px;
  }}
  h1{{font-size:26px;margin:0 0 4px;color:#fff;font-weight:700}}
  h2{{font-size:18px;margin:0 0 12px;color:#f8d999;font-weight:700}}
  .sub{{margin:0;color:#a9bdb6;font-size:14px}}
  .total{{text-align:center;padding:26px 16px}}
  .label{{color:#9fe3cf;font-size:14px;letter-spacing:0}}
  .num{{
    font-size:64px;line-height:1.1;font-weight:700;color:#f8d999;
    margin:6px 0 8px;direction:ltr;unicode-bidi:embed;
  }}
  .meta{{color:#a9bdb6;font-size:13px}}
  .two{{display:flex;gap:12px;text-align:center}}
  .two>div{{flex:1 1 0;background:rgba(255,255,255,0.04);border-radius:16px;padding:12px 8px}}
  .small{{font-size:24px;font-weight:700;color:#f3cd7d;direction:ltr;unicode-bidi:embed}}
  table{{width:100%;border-collapse:collapse;font-size:14px}}
  th,td{{padding:9px 6px;border-bottom:1px solid rgba(255,255,255,0.10);text-align:right}}
  th{{color:#9fe3cf;font-weight:400;font-size:13px}}
  td.v{{white-space:nowrap;color:#f8d999}}
  td.f{{direction:ltr;unicode-bidi:embed;text-align:left;color:#dbe5e0;font-size:13px;word-break:break-all}}
  td.s{{white-space:nowrap;color:#a9bdb6}}
  td.n{{white-space:nowrap;font-weight:700;color:#fff;direction:ltr;unicode-bidi:embed}}
  td.empty{{color:#a9bdb6;text-align:center}}
  ul.notes{{margin:0;padding:0 18px 0 0;color:#cfdcd6;font-size:14.5px}}
  ul.notes li{{margin:0 0 8px}}
  a{{color:#9fe3cf}}
  footer{{color:#a9bdb6;font-size:13px;text-align:center;padding:6px 4px 0}}
  footer div{{margin:0 0 4px}}
  @media (max-width:420px){{
    .num{{font-size:52px}}
    th,td{{padding:8px 4px}}
  }}
</style>
</head>
<body>
<div class="wrap">

  <section class="card">
    <h1>{heading}</h1>
    <p class="sub">{sub}</p>
  </section>

  <section class="card total">
    <div class="label">إجمالي مرات التحميل</div>
    <div class="num">{total}</div>
    <div class="meta">آخر تحديث: {updated} (توقيت القاهرة)</div>
  </section>

  <section class="card two">
    <div>
      <div class="label">النهارده</div>
      <div class="small">{today}</div>
    </div>
    <div>
      <div class="label">آخر ٧ أيام</div>
      <div class="small">{week}</div>
    </div>
  </section>

  <section class="card">
    <h2>حسب النسخة</h2>
    <table>
      <thead>
        <tr><th>النسخة</th><th>الملف</th><th>الحجم</th><th>التحميلات</th></tr>
      </thead>
      <tbody>
{table_rows}
      </tbody>
    </table>
  </section>

  <section class="card">
    <h2>الرقم ده معناه إيه</h2>
    <ul class="notes">
{notes}
    </ul>
  </section>

  <footer>
    <div><a href="{back_href}">{back_text}</a> · <a href="https://github.com/{repo}/releases">صفحة الإصدارات على GitHub</a></div>
    <div>{footer_name}</div>
{footer_extra}  </footer>

</div>
</body>
</html>
""".format(
        title=e(app["title"]),
        meta_app=e(app["meta_app"]),
        icon=app["icon"],
        font_css=app["font_css"],
        body_font=app["body_font"],
        heading=e(app["heading"]),
        sub=e(app["sub"]),
        total=fmt_int(total),
        updated=e(ar_datetime(now)),
        today=e(delta(today_delta)),
        week=e(delta(week_delta)),
        table_rows=table_rows,
        notes=notes,
        back_href=app["back_href"],
        back_text=e(app["back_text"]),
        repo=e(REPO),
        footer_name=e(app["footer_name"]),
        footer_extra=app["footer_extra"],
    )


def main():
    now = datetime.datetime.now(TZ)
    for app in APPS:
        run_app(app, now)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print("failed: %s" % exc, file=sys.stderr)
        raise
