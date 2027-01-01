#!/usr/bin/env python3
"""TabsiraTube ingest: YouTube Data API v3 -> Supabase `videos`.

Design notes
------------
* Credentials come from the environment only (YT_KEY, SB_URL, SB_SERVICE_KEY). Nothing is
  written into the repo or the APK.
* Two passes so the daily quota goes where it matters:
    1. ids    - playlistItems on each channel's uploads playlist: 50 videos per unit.
    2. meta   - videos.list for rows that still have meta_at IS NULL: 50 ids per unit.
* Resume: `ingest/state.json` keeps a per-channel cursor (page token), the number of videos
  collected and whether the channel is finished, so a stopped run continues where it left off.
* Quota guard: --id-units and --meta-units cap the run (defaults 9000 / 900 = the agreed split,
  leaving 100 of the 10,000 daily units untouched). The script stops cleanly when either runs out.
* --plan prints what a run would do without spending a single unit.

Usage
    YT_KEY=... SB_URL=... SB_SERVICE_KEY=... python3 ingest/ingest.py --run
    python3 ingest/ingest.py --plan
    python3 ingest/ingest.py --run --channels data/channels_priority.txt --id-units 9000
"""
import argparse, json, os, re, sys, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "state.json")
QUOTA = os.path.join(HERE, "quota.json")
DAILY_UNITS = 10000
YT = "https://www.googleapis.com/youtube/v3/"
KEY = os.environ.get("YT_KEY", "")
SB = os.environ.get("SB_URL", "").rstrip("/")
SBS = os.environ.get("SB_SERVICE_KEY", "")

# Big, trusted channels first (parent-approved order), then everything else in the catalog.
PRIORITY = [
    # 1) Qur'an first: full mushaf, recitations, tafsir-by-ayah channels.
    ("UCrZNAOv_KBLfb-3TFgxIZqg", "إذاعة القرآن الكريم"),
    ("UCzShkcuIDNuvrEG0RH4tvXA", "مصحف القرآن مصور مكتوب و مصاحف مقسمة ايات"),
    ("UCOqFL5Uqe3MOts8L-0b-2eQ", "مصحف القرآن صوتي و فيديو"),
    ("UCkdyjOzo6jkrM2tvC4pnx7A", "أجمل تلاوات القرآن الكريم"),
    ("UCKzj1OiGvK5FNAF31oN9aGQ", "معاني و تفسير القرآن الكريم"),
    ("UCepbfsR1CeIfY7enhQ7Cs4w", "قناة القرآن الكريم الجزائرية"),
    ("UCZpQ8E962TlDCz_HsePVLbA", "أنا مسلم - I'm a Muslim"),
    ("UCKg2dp4g9Y0VOmciYlwsR7g", "قناة المجد للقرآن الكريم"),
    ("UCn8lMRYDANs_1yAL3iuw7_g", "إذاعة وقناة القرآن الكريم من الشارقة"),
    ("UCR0gJmg3IZuyOA2qBfbXwkA", "ايات الرحمن Ayat Rahman"),
    ("UC9ugVkTKP-M3mzLGi62MTBQ", "الهدى قرآن كريم"),
    # 2) Qur'an radio stations, Cairo first.
    ("UCksKK6CLiTpphgPs_1sf4pA", "إذاعة القرآن الكريم من القاهرة"),
    ("UCoETJxkpBpS1WP2c2HRnoPQ", "إذاعة نــداء الإسلام"),
    # 3) The sheikhs the user named, then the hand-verified channels.
    ("UCch6Y4YgssEzMa4Q5zw4xjw", "قناة الشيخ سمير مصطفى الرسمية"),
    ("UCwLgnvgp32d8bHtQljXqWeQ", "Alaa Hamed - علاء حامد"),
    ("UC_FFy2YxiElNMba-t-6VwTA", "أمجد سمير"),
    ("UCtF3YygTiodnYSw8vD3UJtQ", "قناة الشيخ محمد ابن عثيمين الرسمية"),
    ("UCi7vzSJrU3beV_6Sdgpowng", "العلامة الدكتور صالح الفوزان"),
    ("UCWSfNmixfPlKg9OCoqghwwg", "الشيخ عبد الرزاق البدر"),
    ("UCr4Kz8-cozLWzGYa1WICePw", "القناة الرسمية للشيخ الدكتور محمد حسان"),
    ("UCdwmI3CAhNtmtr2Q8n44tlA", "محمد حسين يعقوب"),
    ("UCiiJRwQ0MUaQo8ZZuf18pPw", "القناة الرسمية لموقع سماحة الشيخ عبدالعزيز بن باز"),
    ("UCtOsU834bv-MbopdxHBeKZQ", "المختصر في تفسير القرآن الكريم"),
    ("UCSeRAGKRNUtpxhqSl8xeMDw", "تبصرة"),
    # 4) Everything else in the catalogue, largest first (channel_list() appends it).
]


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def quota():
    """Local ledger of today's unit spend: YouTube does not expose remaining quota."""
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


def remaining_units():
    return max(0, DAILY_UNITS - quota().get("used", 0))


def api(path, units=1, **q):
    q["key"] = KEY
    url = YT + path + "?" + urllib.parse.urlencode(q)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=40) as r:
                out = json.load(r)
                spend(units)
                return out
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "ignore")[:200]
            if e.code in (403, 429) and "quota" in body.lower():
                raise SystemExit("QUOTA EXHAUSTED: " + body)
            if attempt == 3:
                raise
            time.sleep(2 * (attempt + 1))
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2 * (attempt + 1))


def sb(method, path, body=None, headers=None):
    # Supabase's new secret keys (sb_secret_...) go in `apikey` only. The Bearer header belongs to
    # legacy JWT keys (eyJ...); sending it with a secret key is rejected with 403.
    h = {"apikey": SBS, "Content-Type": "application/json"}
    if SBS.startswith("eyJ"):
        h["Authorization"] = "Bearer " + SBS
    if headers:
        h.update(headers)
    req = urllib.request.Request(SB + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            raw = r.read().decode("utf-8", "ignore")
            return json.loads(raw) if raw.strip() else []
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "ignore")[:300]
        raise RuntimeError("Supabase %s %s -> %s %s" % (method, path.split("?")[0], e.code, detail))


BATCH = 150
STATS = {"written": 0, "skipped": 0, "skipped_batches": 0}
COLS = set()


def probe_columns():
    """Ask PostgREST which columns the videos table really has, so a schema drift cannot break a run."""
    global COLS
    want = ["video_id", "channel_id", "channel_title", "title", "description",
            "published_at", "thumbnail", "thumb", "duration_s", "meta_at"]
    found = set()
    for c in want:
        try:
            sb("GET", "/rest/v1/videos?select=%s&limit=0" % c)
            found.add(c)
        except Exception:
            pass
    if not found:
        # The probe itself failed (permissions, wrong key). Assume the schema we know exists and
        # write only those columns, so a bad probe cannot make the run write unknown fields.
        found = {"video_id", "channel_id", "channel_title", "title", "published_at", "thumbnail"}
        log("column probe failed; falling back to the known schema:", ", ".join(sorted(found)))
    COLS = found
    log("videos columns:", ", ".join(sorted(found)))
    return found


def upsert(rows):
    """Writes in small batches with retries; a batch that keeps failing is skipped, not fatal."""
    if not rows:
        return 0
    written = 0
    for i in range(0, len(rows), BATCH):
        chunk = rows[i:i + BATCH]
        ok = False
        last = ""
        for wait in (0, 2, 5, 10):
            if wait:
                time.sleep(wait)
            try:
                sb("POST", "/rest/v1/videos?on_conflict=video_id", chunk,
                   {"Prefer": "resolution=merge-duplicates,return=minimal"})
                ok = True
                break
            except Exception as e:
                last = str(e)
                retryable = any(c in last for c in ("429", "500", "502", "503", "504", "57014"))
                if not retryable:
                    break
        if ok:
            written += len(chunk)
            STATS["written"] += len(chunk)
        else:
            STATS["skipped"] += len(chunk)
            STATS["skipped_batches"] += 1
            log("skipped %d rows: %s" % (len(chunk), last[:160]))
    return written


def unique_count():
    """Exact row count of the catalogue, straight from PostgREST."""
    h = {"apikey": SBS, "Prefer": "count=exact", "Range": "0-0"}
    if SBS.startswith("eyJ"):
        h["Authorization"] = "Bearer " + SBS
    try:
        req = urllib.request.Request(SB + "/rest/v1/videos?select=video_id", headers=h)
        with urllib.request.urlopen(req, timeout=60) as r:
            cr = r.headers.get("Content-Range", "")
        return cr.split("/")[-1] if "/" in cr else "?"
    except Exception as e:
        return "? (%s)" % str(e)[:60]


def load_state():
    if os.path.exists(STATE):
        try:
            return json.load(open(STATE))
        except Exception:
            pass
    return {}


SAVE = [True]


def save_state(st):
    if not SAVE[0]:
        return
    tmp = STATE + ".tmp"
    json.dump(st, open(tmp, "w"), ensure_ascii=False, indent=1)
    os.replace(tmp, STATE)


def channel_list(path):
    out, seen = [], set()
    for cid, name in PRIORITY:
        if cid not in seen:
            out.append((cid, name)); seen.add(cid)
    if path and os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t") if "\t" in line else line.split(",")
            cid = parts[0].strip()
            name = parts[1].strip() if len(parts) > 1 else ""
            if cid and cid not in seen:
                out.append((cid, name)); seen.add(cid)
    else:
        cat = os.path.join(os.path.dirname(HERE), "data", "channels_catalog_filtered.json")
        if os.path.exists(cat):
            for r in json.load(open(cat, encoding="utf-8")):
                if r["id"] not in seen:
                    out.append((r["id"], r["title"])); seen.add(r["id"])
    return out


def measure_capped(st):
    """Record the real upload count of channels that already sit at the playlistItems ceiling.

    Those channels are marked done, so the walk never looks them up again and the gap would stay
    invisible. One channels.list call each (the same single unit the walk spends on any channel)
    writes statistics.videoCount into the state and logs what is missing.
    """
    for cid, ch in st.items():
        if not isinstance(ch, dict) or ch.get("api_total") or (ch.get("videos") or 0) < 20000:
            continue
        try:
            d = api("channels", part="statistics", id=cid)
            it = (d.get("items") or [{}])[0]
            ch["api_total"] = int((it.get("statistics") or {}).get("videoCount") or 0)
            ch["capped"] = True
            save_state(st)
            log("capped channel", ch.get("name") or cid, "have", ch.get("videos", 0),
                "of", ch["api_total"], "| missing", max(0, ch["api_total"] - ch.get("videos", 0)))
        except SystemExit:
            raise
        except Exception as e:
            log("measure failed", ch.get("name") or cid, e)


def pass_ids(channels, id_units, st, dry=False):
    """Walk uploads playlists until the unit budget is spent or every channel is done."""
    units = 0
    videos = 0
    fails = 0
    if not dry:
        measure_capped(st)
    for cid, name in channels:
        if fails >= 3:
            log("3 channels failed in a row; stopping so a bad key/quota does not burn the run")
            break
        ch = st.setdefault(cid, {"token": None, "videos": 0, "done": False, "name": name})
        if ch.get("done"):
            continue
        if units >= id_units:
            log("id budget spent; stopping")
            break
        if ch.get("token") is None:
            try:
                d = api("channels", part="contentDetails,statistics", id=cid)
            except Exception as e:
                fails += 1
                log("skip", name or cid, e); ch["done"] = True; save_state(st); continue
            items = d.get("items") or []
            if not items:
                log("no channel", name or cid); ch["done"] = True; save_state(st); continue
            fails = 0
            ch["uploads"] = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
            try:
                ch["api_total"] = int((items[0].get("statistics") or {}).get("videoCount") or 0)
            except Exception:
                ch["api_total"] = 0
            ch["token"] = ""
            save_state(st)
        while units < id_units:
            q = dict(part="snippet", maxResults=50, playlistId=ch["uploads"])
            if ch.get("token"):
                q["pageToken"] = ch["token"]
            try:
                d = api("playlistItems", **q)
            except SystemExit:
                raise
            except Exception as e:
                log("page error", name or cid, e)
                time.sleep(3)
                break
            units += 1
            items = d.get("items") or []
            rows = []
            for it in items:
                s = it.get("snippet") or {}
                rid = s.get("resourceId") or {}
                vid = rid.get("videoId", "")
                if not vid:
                    continue
                row = {
                    "video_id": vid, "channel_id": cid, "channel_title": s.get("channelTitle") or name,
                    "title": s.get("title", ""), "published_at": s.get("publishedAt"),
                }
                turl = ((s.get("thumbnails") or {}).get("medium") or {}).get("url")
                if not COLS or "thumbnail" in COLS:
                    row["thumbnail"] = turl
                elif "thumb" in COLS:
                    row["thumb"] = turl
                rows.append(row)
            if not dry:
                upsert(rows)
            videos += len(rows)
            ch["videos"] = ch.get("videos", 0) + len(rows)
            ch["token"] = d.get("nextPageToken") or ""
            if not ch["token"]:
                ch["done"] = True
                save_state(st)
                log("channel done", name or cid, "total", ch["videos"], "units", units)
                total = ch.get("api_total") or 0
                if total and ch["videos"] < total:
                    # playlistItems stops at 20000 items, so the rest of a big channel is unreachable
                    # this way. Record the gap instead of pretending the channel is complete.
                    ch["capped"] = True
                    log("channel capped", name or cid, "have", ch["videos"], "of", total,
                        "| missing", total - ch["videos"], "- playlistItems stops at 20000")
                break
            save_state(st)
    return units, videos


def pass_meta(meta_units, dry=False):
    units = 0
    done = 0
    while units < meta_units:
        marker = "meta_at" if (not COLS or "meta_at" in COLS) else "description"
        try:
            need = sb("GET", "/rest/v1/videos?select=video_id&%s=is.null&limit=50" % marker)
        except Exception as e:
            log("supabase read failed", e)
            break
        ids = [r["video_id"] for r in need]
        if not ids:
            log("no rows need metadata")
            break
        try:
            d = api("videos", part="snippet,contentDetails", id=",".join(ids), maxResults=50)
        except SystemExit:
            raise
        except Exception as e:
            log("meta error", e); time.sleep(3); continue
        units += 1
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        rows = []
        for it in d.get("items", []):
            cd = it.get("contentDetails") or {}
            sn = it.get("snippet") or {}
            row = {"video_id": it["id"], "description": (sn.get("description") or "")[:4000]}
            if not COLS or "duration_s" in COLS:
                row["duration_s"] = iso_dur(cd.get("duration", ""))
            if not COLS or "meta_at" in COLS:
                row["meta_at"] = now
            rows.append(row)
        if not dry:
            upsert(rows)
        done += len(rows)
    return units, done


def iso_dur(s):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    if not m:
        return None
    h, mi, se = (int(x) if x else 0 for x in m.groups())
    return h * 3600 + mi * 60 + se


def pass_playlists(cid, budget, dry=False):
    """Walk the channel's own playlists instead of its uploads playlist.

    playlistItems stops at 20,000 items on one playlist, so a big channel's older videos are
    unreachable through uploads. The same channel's playlists hold many of them and cost the same
    unit per 50 videos, which makes this the only affordable way past the ceiling.
    """
    units = 0
    videos = 0
    seen = set()
    playlists = []
    token = ""
    while units < budget:
        q = dict(part="contentDetails,snippet", channelId=cid, maxResults=50)
        if token:
            q["pageToken"] = token
        d = api("playlists", **q)
        units += 1
        for it in d.get("items") or []:
            sn = it.get("snippet") or {}
            playlists.append((it["id"], sn.get("title") or "",
                              (it.get("contentDetails") or {}).get("itemCount") or 0))
        token = d.get("nextPageToken") or ""
        if not token:
            break
    log("playlists found:", len(playlists), "| units", units)
    for pid, title, count in playlists:
        if units >= budget:
            break
        ptoken = ""
        while units < budget:
            q = dict(part="snippet", maxResults=50, playlistId=pid)
            if ptoken:
                q["pageToken"] = ptoken
            try:
                d = api("playlistItems", **q)
            except SystemExit:
                raise
            except Exception as e:
                log("playlist page error", title or pid, e)
                break
            units += 1
            rows = []
            for it in d.get("items") or []:
                s = it.get("snippet") or {}
                rid = s.get("resourceId") or {}
                vid = rid.get("videoId", "")
                if not vid or vid in seen:
                    continue
                seen.add(vid)
                row = {"video_id": vid, "channel_id": cid,
                       "channel_title": s.get("channelTitle") or "",
                       "title": s.get("title", ""), "published_at": s.get("publishedAt")}
                turl = ((s.get("thumbnails") or {}).get("medium") or {}).get("url")
                if not COLS or "thumbnail" in COLS:
                    row["thumbnail"] = turl
                elif "thumb" in COLS:
                    row["thumb"] = turl
                rows.append(row)
            if not dry:
                upsert(rows)
            videos += len(rows)
            ptoken = d.get("nextPageToken") or ""
            if not ptoken:
                break
        log("playlist done", title or pid, "| collected", videos, "| units", units)
    log("playlist fill: units", units, "videos", videos)
    return units, videos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="store_true", help="actually write to Supabase")
    ap.add_argument("--plan", action="store_true", help="print the plan, spend nothing")
    ap.add_argument("--channels", default=os.path.join(os.path.dirname(HERE), "data", "channels_priority.txt"))
    ap.add_argument("--id-units", type=int, default=9000)
    ap.add_argument("--meta-units", type=int, default=900)
    ap.add_argument("--max-seconds", type=int, default=0, help="stop after N seconds (0 = no limit)")
    ap.add_argument("--meta-only", action="store_true", help="skip the ids pass; only fill description+duration")
    ap.add_argument("--dry-run", action="store_true", help="call the API for real but write nothing (no Supabase needed)")
    ap.add_argument("--playlist-channel", default="", help="channel id: walk this channel's own playlists instead of the normal pass")
    ap.add_argument("--playlist-units", type=int, default=0, help="unit budget for --playlist-channel")
    a = ap.parse_args()

    channels = channel_list(a.channels)
    st = load_state()
    pending = [c for c in channels if not st.get(c[0], {}).get("done")]
    if KEY and not re.match(r"^AIza[0-9A-Za-z_\-]{35}$", KEY):
        sys.exit("YT_KEY does not look like a Google API key (expected AIza + 35 chars)")

    if a.dry_run:
        if not KEY:
            sys.exit("dry run needs YT_KEY")
        SAVE[0] = False
        u, v = pass_ids(pending, min(a.id_units, 5), {}, dry=True)
        print("DRY RUN ok: units", u, "videos read", v, "(nothing written)")
        return 0

    if a.plan or not a.run:
        print("channels total      :", len(channels))
        print("channels not done   :", len(pending))
        rem = remaining_units()
        eff = max(0, min(a.id_units, rem - a.meta_units - 100))
        print("quota used today    :", quota().get("used", 0), "of", DAILY_UNITS, "| remaining", rem)
        print("id budget           :", a.id_units, "units =", a.id_units * 50, "videos")
        print("effective today     :", eff, "id units =", eff * 50, "videos (after meta + 100 reserve)")
        print("meta budget         :", a.meta_units, "units =", a.meta_units * 50, "videos enriched")
        print("resume state        :", STATE, "(exists)" if os.path.exists(STATE) else "(new)")
        print("credentials         :", "env OK" if (KEY and SB and SBS) else "MISSING (YT_KEY/SB_URL/SB_SERVICE_KEY)")
        print("first 7 to run      :", ", ".join((n or i) for i, n in pending[:7]))
        return 0 if (a.plan or (KEY and SB and SBS)) else 2

    if not (KEY and SB and SBS):
        sys.exit("set YT_KEY, SB_URL and SB_SERVICE_KEY")

    if a.playlist_channel and a.playlist_units > 0:
        before = unique_count()
        log("playlist fill start", a.playlist_channel, "| budget", a.playlist_units, "| table now", before)
        probe_columns()
        u, v = pass_playlists(a.playlist_channel, a.playlist_units)
        after = unique_count()
        log("playlist fill end: units", u, "videos fetched", v, "| table", before, "->", after)
        return 0

    rem = remaining_units()
    a.id_units = max(0, min(a.id_units, rem - a.meta_units - 100))
    if a.id_units <= 0:
        log("no quota left today; nothing to do (resets at Pacific midnight)")
        return 0
    t0 = time.time()
    probe_columns()
    log("today's id budget after the ledger:", a.id_units, "units =", a.id_units * 50, "videos")
    log("starting: channels pending", len(pending))
    if a.meta_only:
        u1, v1 = 0, 0
        log("meta-only run: skipping the ids pass")
    else:
        u1, v1 = pass_ids(pending, a.id_units, st, dry=False)
    log("ids pass: units", u1, "videos", v1, "elapsed", int(time.time() - t0), "s")
    u2, v2 = pass_meta(a.meta_units, dry=False)
    log("meta pass: units", u2, "videos", v2)
    log("done. total units used", u1 + u2, "of", a.id_units + a.meta_units + 100)
    log("rows written:", STATS["written"], "| rows skipped:", STATS["skipped"],
        "in", STATS["skipped_batches"], "batches")
    log("unique videos in table:", unique_count())
    return 0


if __name__ == "__main__":
    sys.exit(main())
