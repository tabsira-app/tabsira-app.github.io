#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""يبني صفحة إحصاءات التحميل (stats/index.html) وملف التاريخ (stats/history.json)
من بيانات GitHub نفسها (عدد تحميلات ملفات الـAPK في صفحة الإصدارات).

بيشتغل جوه GitHub Actions، ومحتاج توكن فيه صلاحية قراءة الإصدارات
(GITHUB_TOKEN المدمج كفاية).
"""

import datetime
import html
import json
import os
import sys
import urllib.request
from zoneinfo import ZoneInfo

REPO = os.environ.get("GITHUB_REPOSITORY", "tabsira-app/tabsira-app.github.io")
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
TZ = ZoneInfo("Africa/Cairo")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STATS_DIR = os.path.join(ROOT, "stats")

MONTHS = [
    "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
    "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
]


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


def collect():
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
            # إحصاءات تبصرة بتحسب ملفات تبصرة بس — أُفق ليه إصداراته وصفحته لوحده
            if not name.lower().startswith("tabsira-"):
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


def load_history():
    path = os.path.join(STATS_DIR, "history.json")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        snaps = data.get("snapshots") or []
        return [s for s in snaps if isinstance(s, dict) and "d" in s and "total" in s]
    except (OSError, ValueError):
        return []


def main():
    total, rows, by_asset = collect()
    now = datetime.datetime.now(TZ)
    today = now.date()

    snaps = load_history()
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

    os.makedirs(STATS_DIR, exist_ok=True)
    with open(os.path.join(STATS_DIR, "history.json"), "w", encoding="utf-8") as f:
        json.dump({"snapshots": snaps}, f, ensure_ascii=False, indent=1)
        f.write("\n")

    page = render(total, rows, today_delta, week_delta, now)
    with open(os.path.join(STATS_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)
    print("total=%d assets=%d today=%s week=%s" % (total, len(rows), today_delta, week_delta))


def render(total, rows, today_delta, week_delta, now):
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


    return """<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>تبصرة · إحصاءات التحميل</title>
<meta name="description" content="عدد مرات تحميل تطبيق تبصرة، محدَّث تلقائياً من أرقام GitHub.">
<meta name="theme-color" content="#0d1512">
<link rel="icon" href="../assets/favicon.png" type="image/png">
<style>
  html,body{{margin:0;padding:0}}
  html{{-webkit-text-size-adjust:100%}}
  body{{
    background:#0d1512;
    background-image:linear-gradient(180deg,#0b1a16 0%,#0d1512 40%,#0a120f 100%);
    color:#f5f8f6;
    font-family:"Noto Naskh Arabic","Noto Sans Arabic","Droid Arabic Naskh","Segoe UI",Tahoma,Arial,sans-serif;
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
    <h1>إحصاءات التحميل</h1>
    <p class="sub">تطبيق تبصرة · الأرقام من GitHub نفسه، من غير أي وسيط</p>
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
      <li>كل مرة حد بينزّل ملف الـAPK من صفحة الإصدارات بتتحسب هنا، والرقم جاي من GitHub مباشرة.</li>
      <li>لو نفس الشخص نزّل أكتر من مرة، بتتحسب كل مرة. يعني الرقم ده عدد التحميلات، وممكن يكون أكتر من عدد الأشخاص.</li>
      <li>التحميلات اللي حصلت قبل ما ننقل الملف لصفحة الإصدارات (٢٦ ديسمبر ٢٠٢٦) مش محسوبة هنا، لأن الملف وقتها كان بيتحمّل من غير عدّاد.</li>
      <li>GitHub بيجمّع الأرقام ويحدّثها كل ١٠ دقايق تقريباً، فممكن الرقم يظهر متأخر شوية.</li>
      <li>العدّ بدأ ٢٦ ديسمبر ٢٠٢٦، فـ«النهارده» و«آخر ٧ أيام» بيساووا الإجمالي لحد ما تعدّي أول ٧ أيام.</li>
      <li>الصفحة بتتحدث تلقائياً كل ٣ ساعات، وأول ما تنشر نسخة جديدة بتتحدث على طول.</li>
    </ul>
  </section>

  <footer>
    <div><a href="../">صفحة التحميل</a> · <a href="https://github.com/{repo}/releases">صفحة الإصدارات على GitHub</a></div>
    <div>تبصرة · إحصاءات التحميل</div>
    <div>التطبيق مدرج على <a href="https://www.appgeolist.com">AppGeoList</a></div>
  </footer>

</div>
</body>
</html>
""".format(
        total=fmt_int(total),
        updated=e(ar_datetime(now)),
        today=e(delta(today_delta)),
        week=e(delta(week_delta)),
        table_rows=table_rows,
        repo=e(REPO),
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print("failed: %s" % exc, file=sys.stderr)
        raise
