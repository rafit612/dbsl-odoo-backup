---
name: odoo-client-demo-video
description: Make client-ready marked screenshots and a human-looking, voice-narrated video of an Odoo feature (Playwright cursor, red boxes, subtitles, edge-tts voice), plus a short WhatsApp message. Use when asked for screenshots, a demo video, a video with voice, or "show the client the flow".
---

# Client screenshots + narrated video of an Odoo feature

Ask the user (if not given): the feature/flow to show, the module, the demo database, the output folder
(default `~/Downloads/<Feature_Name>/`).

Helpers to reuse (copy, don't rewrite): `/home/odoo-dbsl/Downloads/odoo/pakistan garments/tools/rec/`
- `rec.py` — visible cursor (curved moves, click ripple), `h.sub()` subtitles, `h.box()` red boxes, typing
- `annotate.py` — red boxes, numbers, labels and a title banner on screenshots
- `narrate.py` — voice clips per subtitle, cached; `mix()` lays them on the video
- `restore.sh` — reset the demo database to its snapshot and serve it on port 8179
- examples: `shots_27oct.py` (screenshots), `video_27oct.py`, `video_rejection.py` (narrated video)
- edge-tts voice wrapper: `/home/odoo-dbsl/Downloads/odoo/client_crescent_syndicate/req_2026_10_30/rec/narrate_cs.py`

## 1. Data
1. Demo / test database only — never the client's live server.
2. Seed realistic records for the flow with an `odoo shell` script, then commit.
3. Snapshot it: `createdb -T <db> <db>_snap` **and** copy `data-dir/filestore/<db>` — every retake
   starts from the same "before" state (`restore.sh`).
4. Serve with `--db-filter='^<db>$'` on its own port.

## 2. Screenshots
5. Playwright, Chrome, headless, 1440x900. One per step: `1_....png`, `2_....png`.
6. Mark with plain red boxes + number + short red label + red title banner. No arrows, emojis, decoration.
7. Hide subtitles before a shot; wait a fixed time (Odoo keeps a long-poll open — never `networkidle`).
8. Open every image and check it. Boxes on the wrong spot (sticky header, column off-screen, label over a
   button) → fix the selector / scroll and retake.

## 3. Video
9. Record like a person on a call: cursor moves, clicks, typing letter by letter, red boxes, one-line
   subtitles. No title card, intro or outro.
10. Narration in **first person** ("I open…", "I press…"), the voice keeps going while things happen.
11. After recording, keep the speech at normal speed and speed up only the quiet stretches (page loads)
    — see the "Edit" block at the end of `video_rejection.py`.
12. Check a frame sheet (`ffmpeg -vf fps=1/8,scale=480:-1,tile=4x4`) before delivering.

## 4. Voice
13. Use **edge-tts**, voice `en-US-AndrewNeural` (no key, clean ending) via `narrate_cs.py`.
    ElevenLabs key is dead; Gemini TTS clips end in a loud noise and read any style instruction aloud.
14. Generate all clips first (cached), so each length is known; `h.sub()` waits for the previous
    sentence; `h.finish_voice()` before leaving a screen.
15. Subtitles are for reading; give the voice spoken versions in `narrate.SPOKEN`
    ("PO #" → "P.O. number", "0001" → "one", "S 4, M 8" → "small 4, medium 8").
16. Keys (if any) only in `~/.config/gp_rec/keys` (chmod 600) — never in code, a repo, a doc or chat.

## 5. Deliver
17. Output folder: screenshots, the mp4, and any PDF / Excel the feature makes.
18. A short WhatsApp message for the client: first person ("I"), plain words, where to click step by
    step, no technical terms or file paths.
19. Say plainly what could not be shown and why.

## Traps seen before
- Many2one search does not match variant attributes ("Red, L"): search the template name and pick the
  dropdown line containing "(Red, L)", or use "Search More".
- A confirmed sales line's unit is read-only — show unit choices on a new quotation.
- After a Playwright upgrade: `wenv/bin/python -m playwright install ffmpeg`.
- The session scratchpad is wiped on reboot: keep scripts in `tools/rec/`, not the scratchpad.
- Kill servers by PID from `ss -ltnp`, never `pkill -f` (it kills your own shell).
