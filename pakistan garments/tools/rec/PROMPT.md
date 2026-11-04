# Prompt: client screenshots and a narrated video of an Odoo feature

Copy everything below the line into Claude Code, then fill in the three lines at the top.
Or just say "use the odoo-client-demo-video skill" — the same steps are saved as a skill.

---

Feature to show: <what the client asked for, e.g. "inspect many fabric rolls in one go">
Module / database: <module name>, demo database <db name> (or: build a fresh one with demo data)
Output folder: ~/Downloads/<Feature_Name>/

Make client-ready marked screenshots and a short video of this feature, so the client sees it working
without us on a call.

**Data first**
1. Use a demo / test database only, never the client's live server. If it has no good records for
   this feature, seed realistic ones with an `odoo shell` script and commit.
2. Snapshot the seeded database (`createdb -T <db> <db>_snap` plus a copy of its filestore folder), so
   the "before" state can be restored for every new take.
3. Serve it on its own port (e.g. 8179) with `--db-filter='^<db>$'`.

**Screenshots** (Playwright with Chrome, headless, 1440x900)
4. One screenshot per step of the flow, numbered `1_...png`, `2_...png`.
5. Mark each one with plain red boxes, a number on each box, a short red label, and a red title banner
   saying what the step shows. No arrows, emojis or decorations.
6. Before each shot, hide any subtitle and wait for the screen to settle (a fixed wait; Odoo keeps a
   long-poll open, so never wait for `networkidle`).
7. Look at every image yourself. If a box lands on the wrong element (sticky headers, columns off-screen,
   labels covering buttons), fix the selector or scroll target and retake it.

**Video**
8. Record the same flow like a real person: a visible cursor moving in curves, a click ripple, natural
   pauses, typing letter by letter, plain red boxes drawn on the page, and one-line subtitles at the
   bottom. No title cards, intro or outro: open straight on the first screen.
9. Trim the blank start, encode to H.264 mp4 (yuv420p, faststart), and check a frame sheet
   (`ffmpeg ... tile=4x4`) to confirm every step and subtitle is right.

**Voice**
10. Add an English voice-over: one TTS clip per subtitle. Generate all clips first (cache them on disk),
    so every clip's length is known. While recording, the next subtitle waits until the previous clip
    has finished, and each clip's start time is logged. Then lay each clip at its time with ffmpeg
    (`adelay` + `amix`) and normalise loudness (`loudnorm=I=-16`).
11. Voice: edge-tts, voice `en-US-AndrewNeural` (no key needed, clean clip endings), through
    `narrate_cs.py`. Narrate in first person ("I open...", "I press..."). The ElevenLabs key is dead,
    and Gemini TTS clips end in a loud noise.
12. Write subtitles for reading, and give the voice a spoken version where needed ("PO #" → "P.O.
    number", "0001" → "one", "S 4, M 8" → "small 4, medium 8").
13. Transcribe a few clips back (e.g. with Gemini) to check names and numbers are said properly.
14. API keys live only in `~/.config/gp_rec/keys` (chmod 600). Never put a key in code, a repository,
    a document or a chat message.

**Deliver**
15. Put the screenshots, the mp4, and any sample PDF / Excel the feature produces in the output folder.
16. Write me a short WhatsApp message for the client: first person ("I"), plain English, what changed
    and where to click, step by step. No technical terms, no file paths.
17. Tell me what you could not show and why, rather than leaving it out silently.

Reuse the helpers in `/home/odoo-dbsl/Downloads/odoo/pakistan garments/tools/rec/` (`rec.py` for
the cursor, subtitles and boxes; `annotate.py` for screenshot marks; `narrate.py` for the voice;
`restore.sh` to reset the database) and copy an existing `shots_*.py` / `video_*.py` as the start.
