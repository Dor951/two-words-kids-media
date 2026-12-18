# Two Words Kids media

Public pin images for the Two Words Kids Etsy shop. Pinterest's bulk upload loads them from here by their raw URL, so keep file names stable:
`https://raw.githubusercontent.com/Dor951/two-words-kids-media/main/pins/<id>.png`

Source and build scripts live in the private shop repo (`tools/make_pins.py`, `tools/pinterest_bulk.py`).

## Instagram

`instagram/schedule.json` lists feed posts (`type: post`: JPEG, caption, alt text) and Reels (`type: reel`: MP4 in `instagram/reels/`, cover JPEG, caption), each with a date and UTC time. Reels are built by `tools/make_reels.py` in the shop repo. The `instagram-post` workflow runs daily and publishes the oldest due post, at most one per day, through the Instagram API. Posts with a `hold` field are skipped until the hold is removed. Published posts are logged in `instagram/posted.json`.
Secrets: `IG_ACCESS_TOKEN` (long-lived token, Instagram API with Instagram Login) and `IG_USER_ID`. Without them the workflow does nothing.

## Reels autopilot

Since Dec 18, 2026 Reels are made and scheduled automatically. The `reels-autopilot` workflow runs every morning (06:15 UTC) and fills the next 7 days of `instagram/schedule.json` with one "Guess it!" Reel a day (Pip makes a silly guess, NOPE!, a 3-2-1 countdown, then Pop reveals the word). Days that already have a post are left alone.

- Content queue: `reels/bank.json` (word, pronunciation, Pip's wrong guess, tip, product; optional `since`/`until` for holidays). Used entries are logged in `reels/used.json`.
- Renderer: `scripts/make_reel.py` (Playwright + ffmpeg, original synthesised music). Fonts, colours, mascot and product drawings are in `reels/assets/`, exported from the shop repo by `tools/export_reel_assets.py`. Fredoka and Rubik are SIL Open Font License fonts.
- To stop it: set `"autopilot": false` at the top of `reels/bank.json`. To skip one Reel: add `"hold": "reason"` to it in the schedule.
