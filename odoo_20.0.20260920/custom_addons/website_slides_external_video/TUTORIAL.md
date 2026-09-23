# eLearning External Video (HLS/MP4/Bunny Stream) - Tutorial

## 1. Plain self-hosted video (no Bunny, no setup)

On any course, open a video lesson's **Content** tab:

- **External Video URL**: paste a `.m3u8` (HLS) or `.mp4`/`.webm` URL from your own server.
- **External Video Kind**: `HLS Stream` or `Direct File`.
- Save. That is the entire setup - no settings needed.

Optional: tick **Stream via Odoo (bypass adblockers)** to proxy the video through
Odoo's own server, for viewers whose network blocks the direct URL.

## 2. Bunny Stream - one-time setup

Go to **eLearning -> Configuration -> Settings**, scroll to
**"External Video (HLS / MP4 / Bunny Stream)"**.

| Field | What to put | Where to find it in Bunny |
|---|---|---|
| Bunny Default Library ID | your library's numeric ID | Bunny dashboard -> Stream -> your library -> **API** page ("Library ID"), or the dashboard URL |
| Bunny API Key | your library's **API Key** | Same **API** page (not the "Read-only API Key") |
| Bunny Default Collection ID | optional | Bunny -> Manage Library -> Collections -> a collection's GUID |
| Bunny Security Mode | `Flexible` unless you enabled Bunny token authentication | Bunny -> Security |
| Sign Bunny iframe URLs / Token Authentication Key / Signed URL expiry | only if Security Mode = Strict | Bunny -> Security -> "Token authentication key" |

Save once. Everything below uses these defaults unless overridden per course
or per upload.

## 3. Paste a Bunny link directly (no API key needed)

- **External Video URL**: a Bunny iframe/play link
  (`https://player.mediadelivery.net/embed/<library>/<guid>`), the compact
  `<library>/<guid>` form, or - if a Default Library ID is set above - just
  the bare Video GUID.
- **External Video Kind**: `Bunny Stream (iframe)`.
- Save.

## 4. Per-course library/collection (optional)

Open a **Course -> Options tab -> "External Video (Bunny)"**:

- **Bunny Collection**: a dropdown, fetched live from Bunny. Every video
  uploaded for this course defaults into this collection - no need to pick
  it again for every video.

The Library ID is global only (Settings -> eLearning), since Bunny's
per-library API key can only see its own library.

## 5. Upload a video straight from Odoo

On a video lesson, click **Upload Video to Bunny**:

1. Pick the file and a title.
2. Collection - pick from the live dropdown, or type a name under
   **"Or Create New Collection"** to create one on the spot.
3. Click **Upload**.

When it finishes, the lesson is configured automatically (kind = Bunny
Stream, URL = the new video's GUID) - nothing else to do.

Note on large files: the file is sent through Odoo's server in one request.
Very large uploads (multi-GB) may be slow or hit size/timeout limits - for
those, upload from Bunny's own dashboard and use "Pick from Bunny Library"
(below) instead.

## 6. Reuse a video someone already uploaded

On a different video lesson, click **Pick from Bunny Library** instead of
uploading again. This opens (and auto-syncs, the first time) a list of the
course's Bunny videos, with thumbnails, status, duration and view counts.
Click **Use in Slide** on the one you want - it is attached instantly, no
GUID copy-pasting.

## 7. Managing a video afterward

On a lesson already using Bunny:

- **Fetch HLS URL from Bunny**: resolves the video to a direct `.m3u8` and
  switches it to play through Odoo's own watermarked HLS player instead of
  Bunny's iframe (checks the video is actually encoded/playable first, if
  a Bunny API Key is set).
- **Refresh Info from Bunny**: pulls duration, thumbnail, encoding status
  and progress (shown as a progress bar) onto the lesson.
- **Delete Video from Bunny**: asks for confirmation, then deletes the video
  from Bunny and clears the field.
- Renaming the lesson also renames the video on Bunny automatically
  (best-effort - never blocks saving if Bunny is unreachable).

## 8. Browsing a whole course's Bunny videos

On the **Course** form, the **"Bunny Videos"** smart button (top-right,
appears once at least one video has been synced) opens the full synced
list for that course: thumbnail, title, status, encode progress bar,
duration, view count and collection. From there you can:

- **Use in Slide**: attach a video to whichever lesson opened the list.
- **Refresh**: re-pull that one video's info from Bunny.
- **Fetch Statistics**: pull its engagement score from Bunny's analytics.
- **Delete**: remove it from Bunny (with confirmation).

Use **"Sync / Browse Bunny Videos"** on the course's Options tab to
(re-)fetch the list at any time.

## 9. Automatic status updates (webhook) - optional

By default, a video's status only updates in Odoo when you click **Refresh
Info from Bunny**. To make it update automatically the instant Bunny
finishes encoding:

1. In Odoo: **Settings > eLearning**, copy the **"Webhook URL to paste into
   Bunny"** field.
2. In Bunny's dashboard: open your library -> **API** page, copy the
   **Read-Only API Key** (not the regular API Key).
3. Back in Odoo: paste that into **"Bunny Read-Only API Key"** and Save.
4. In Bunny's dashboard: open your library -> **API** page -> **Webhook
   URL** field, paste the URL from step 1, and Save.

That's it - Bunny will now POST to Odoo whenever a video's status changes,
and Odoo verifies the request is genuinely from Bunny (HMAC signature,
using the Read-Only key) before updating anything. Leave the Read-Only
API Key empty to disable this - nothing breaks, status just goes back to
manual Refresh only.

## Tip: don't let Bunny block your own site

In Bunny -> your library -> **Security** page, if **"Block direct URL file
access"** is on, Bunny only allows requests carrying an allowed referrer.
Make sure your Odoo domain (e.g. `learn.yourdomain.com`) is added under
**Allowed domains** there - otherwise playback can silently fail for your
own students even though everything in Odoo looks correctly configured.

## 10. Upload a video into Odoo itself (no Bunny needed)

If you'd rather host video on your own Odoo server instead of a CDN:

On a video lesson, click **Upload Video to Odoo**:

1. Give it a title.
2. Click **Choose video file** - the upload starts immediately and shows a
   real percentage while it transfers.
3. Click **Attach to Lesson**.

The file is stored in Odoo's filestore and streamed back through Odoo, so it
gets everything the other players get: the floating per-viewer watermark,
right-click and download blocking, progress tracking, and resume-where-you-
left-off.

**Reusing and managing them**

- **Pick from Odoo Videos** on a lesson attaches a video that's already been
  uploaded, instead of uploading the same file twice.
- The **Odoo Videos** smart button on a Course lists that course's uploads
  with size, duration and how many lessons use each one.
- **eLearning -> Configuration -> Odoo Videos** lists all of them.
- Opening a video and uploading a new file **replaces** it everywhere it's
  used, keeping the lessons attached.
- Deleting a video removes the file and cleanly detaches it from any lesson
  still pointing at it.

**Formats:** MP4, WebM and OGG only. Those are what browsers can play without
conversion - anything else (MKV, AVI, MOV, FLV) is rejected at upload with a
clear message rather than being stored as a file students can't play.
Converting to MP4 (H.264) first is the fix.

**Size:** uploads go through Odoo in one request, so very large files depend
on your server's upload limit, timeout and disk space. For multi-GB videos a
CDN like Bunny is still the better home.

## 11. Watermark and progress on Bunny videos

Bunny videos now get the same floating per-viewer watermark as the other
players - it sits over Bunny's player rather than inside it.

Because of that, use the **fullscreen button in the bottom-right corner** of
the video. Bunny's own fullscreen control is switched off deliberately: it
would make the video fill the screen *without* the watermark.

Bunny lessons also now mark themselves complete at 90% watched (same as the
YouTube integration) and resume where the student left off.

## What this module cannot do (be aware)

- **No "list all libraries" dropdown.** Bunny's per-library API key can only
  see that one library. Listing every library on your account needs a
  separate, broader Account API Key, which this module does not ask for -
  Library ID stays a manual field (with course-level and global defaults).
- **No real upload progress bar when uploading to Bunny.** That transfer is
  one synchronous request; Odoo shows its normal spinner. (Uploading to
  Odoo itself *does* show a real percentage.) A byte-level bar for Bunny
  needs Bunny's TUS resumable upload protocol - a separate, larger
  feature. The **encoding** progress bar after upload is real and accurate.
- **No video transcoding.** Odoo cannot convert formats, so Odoo-hosted
  uploads must already be MP4/WebM/OGG.
