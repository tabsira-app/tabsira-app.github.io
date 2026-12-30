# Ingest

Fills Supabase `videos` from the YouTube Data API v3. Credentials live in the environment only.

## Environment

| var | what |
|---|---|
| `YT_KEY` | YouTube Data API key of the **ingest-only** Google Cloud project (`tabsira-ingest`). Never commit it, never ship it in the APK. |
| `SB_URL` | `https://<project>.supabase.co` |
| `SB_SERVICE_KEY` | Supabase service-role key (server side only) |

## Commands

```bash
# what a run would do, spends nothing
python3 ingest/ingest.py --plan

# real API calls, writes nothing (needs YT_KEY only)
YT_KEY=... python3 ingest/ingest.py --dry-run --id-units 3

# the real run: 9000 id units + 900 meta units, resume-safe
YT_KEY=... SB_URL=... SB_SERVICE_KEY=... python3 ingest/ingest.py --run
```

## How the budget maps to videos

* `playlistItems`: 1 unit returns 50 videos → 9000 units = 450,000 videos.
* `videos.list` (description + duration): 1 unit returns 50 ids → 900 units = 45,000 enriched.
* 100 units are left untouched of the 10,000 daily units.
* Quota resets at midnight Pacific. A 403 "quotaExceeded" stops the run cleanly; rerun after reset.

## Resume

`ingest/state.json` keeps, per channel: uploads playlist, the page token, how many videos were
collected, and whether the channel is finished. A stopped run continues from the same page. Delete
the file to start over.

## Order

`PRIORITY` in `ingest.py` holds the approved order (Ibn Uthaymeen, Al-Fawzan, Al-Badr, Mohamed
Hassan, Hussein Yaqoub, Ibn Baz, Mukhtasar Tafsir, Tabsira), then every channel in
`data/channels_catalog_filtered.json`.

## Not tested yet

The Supabase write path (`upsert`, `pass_meta`) needs the `videos` table to exist. Until then only
`--plan` and `--dry-run` are proven.
