#!/usr/bin/env python3
"""Grow the channel catalogue: search YouTube for Islamic topics and merge the good channels.

Each search.list call costs 100 quota units, so this spends the ingest project's budget too.
Run it after the day's ingest, or with its own key. `--plan` shows what would happen for free.

Usage
    YT_KEY=... python3 ingest/expand.py --plan
    YT_KEY=... python3 ingest/expand.py --max-queries 20
"""
import argparse, json, os, re, sys, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CATALOG = os.path.join(os.path.dirname(HERE), "data", "channels_catalog_filtered.json")
QUOTA = os.path.join(HERE, "quota.json")
DAILY_UNITS = 10000
KEY = os.environ.get("YT_KEY", "")

DEFAULT_QUERIES = [
    "شرح بلوغ المرام", "شرح رياض الصالحين", "تفسير السعدي", "تفسير الطبري", "أحكام التجويد",
    "حفظ القرآن الكريم", "دروس المسجد الأقصى", "خطب منبرية", "محاضرات دينية", "شرح كتاب التوحيد",
    "شرح العقيدة الواسطية", "شرح الأربعين النووية", "شرح عمدة الأحكام", "فقه العبادات", "الرقية الشرعية",
    "قصص الأنبياء", "السيرة النبوية", "أذكار الصباح والمساء", "فتاوى اللجنة الدائمة", "تلاوات خاشعة",
    "مصحف مرتل كامل", "دروس الحرم المكي", "دروس الحرم النبوي", "دروس الفقه المالكي", "دروس الفقه الحنبلي",
    "دروس الفقه الشافعي", "دروس الفقه الحنفي", "شرح صحيح البخاري", "شرح صحيح مسلم", "شرح سنن أبي داود",
    "الشيخ عبدالله بن جبرين", "الشيخ محمد المنجد", "الشيخ صالح المغامسي", "الشيخ سعد الشثري",
    "الشيخ عبدالعزيز الطريفي", "الشيخ خالد الجليل", "إذاعة القرآن الكريم", "قناة فتاوى", "دروس العلم الشرعي",
    "برامج دعوية",
]
BAD = ['أغاني', 'اغاني', 'أغنية', 'اغنية', 'موسيقى', 'موسيقي', 'music', 'song', 'أناشيد', 'اناشيد', 'نشيد',
       'nasheed', 'أفلام', 'افلام', 'فيلم', 'مسلسل', 'مسلسلات', 'تمثيل', 'دراما', 'رقص', 'فنانات', 'فنانة',
       'مطرب', 'مغني', 'نساء', 'بنات', 'كوميديا', 'كوميدي', 'ترفيه', 'ألعاب', 'العاب', 'games', 'gaming',
       'رياضة', 'كرة', 'كورة', 'طبخ', 'مكياج', 'موضة', 'تجميل', 'أخبار', 'اخبار', 'سياسة', 'بنك', 'تداول', 'عملات']
GOOD = ['قرآن', 'قران', 'تفسير', 'حديث', 'سنة', 'سنه', 'فقه', 'عقيدة', 'عقيده', 'خطب', 'خطبة', 'دروس', 'درس',
        'شيخ', 'الشيخ', 'فتوى', 'فتاوى', 'أذكار', 'اذكار', 'دعاء', 'سيرة', 'سيره', 'إسلام', 'اسلام', 'علم',
        'مصحف', 'تلاوة', 'تلاوه', 'رقائق', 'شرح']


def quota():
    today = time.strftime("%Y-%m-%d", time.gmtime())
    try:
        q = json.load(open(QUOTA))
    except Exception:
        q = {}
    if q.get("date") != today:
        q = {"date": today, "used": 0}
    return q


def spend(units):
    q = quota()
    q["used"] = q.get("used", 0) + units
    try:
        json.dump(q, open(QUOTA, "w"))
    except Exception:
        pass


def api(path, **q):
    q["key"] = KEY
    url = "https://www.googleapis.com/youtube/v3/" + path + "?" + urllib.parse.urlencode(q)
    for i in range(3):
        try:
            with urllib.request.urlopen(url, timeout=40) as r:
                out = json.load(r)
                spend(100 if path == "search" else 1)
                return out
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "ignore")[:200]
            if e.code in (403, 429) and "quota" in body.lower():
                raise SystemExit("QUOTA EXHAUSTED: " + body)
            if i == 2:
                raise
            time.sleep(2 * (i + 1))


def accept(title, desc, videos):
    if videos < 10:
        return False
    blob = (title + " " + desc).lower()
    if any(b.lower() in blob for b in BAD):
        return False
    return any(g.lower() in blob for g in GOOD)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-queries", type=int, default=20, help="searches to spend (100 units each)")
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--catalog", default=CATALOG)
    a = ap.parse_args()

    old = json.load(open(a.catalog, encoding="utf-8")) if os.path.exists(a.catalog) else []
    have = {r["id"] for r in old}
    left = max(0, DAILY_UNITS - quota().get("used", 0))
    room = left // 100
    a.max_queries = max(0, min(a.max_queries, room))
    queries = DEFAULT_QUERIES[:a.max_queries]
    print("catalog now      :", len(old), "channels,", sum(r["videos"] for r in old), "videos")
    print("quota left today :", left, "units ->", room, "searches max")
    print("queries this run :", len(queries), "=", len(queries) * 100, "quota units")
    if a.plan:
        print("plan only, nothing spent")
        return 0
    if not KEY:
        sys.exit("set YT_KEY")

    cands = {}
    for q in queries:
        d = api("search", part="snippet", q=q, type="channel", maxResults=50)
        for it in d.get("items", []):
            cid = it["id"]["channelId"]
            if cid not in have:
                cands.setdefault(cid, q)
    print("new candidates   :", len(cands))

    ids = list(cands)
    added, added_videos = [], 0
    for i in range(0, len(ids), 50):
        d = api("channels", part="snippet,statistics", id=",".join(ids[i:i + 50]))
        for it in d.get("items", []):
            sn = it["snippet"]
            vc = int(it["statistics"].get("videoCount", 0))
            if not accept(sn.get("title", ""), sn.get("description", ""), vc):
                continue
            added.append({"id": it["id"], "title": sn.get("title", ""), "videos": vc,
                          "country": sn.get("country", ""), "published": sn.get("publishedAt", ""),
                          "query": cands.get(it["id"], ""), "trust": "needs_review",
                          "desc": " ".join((sn.get("description") or "").split())[:110]})
            added_videos += vc

    merged = old + added
    merged.sort(key=lambda r: -r["videos"])
    json.dump(merged, open(a.catalog, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("added channels   :", len(added), "with", added_videos, "videos")
    print("catalog after    :", len(merged), "channels,", sum(r["videos"] for r in merged), "videos")
    return 0


if __name__ == "__main__":
    sys.exit(main())
