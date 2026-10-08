# dotbd_kormi_chat — plan

Chat, voice and video calls between colleagues (internal and portal users)
inside kormiDotHRM, plus an HR-only AI assistant for managers. Optional module
on top of `dotbd_kormi_hr`; runs on Odoo 18, 19 and 20.

Replaces the lost OdooHub Flutter app. Its backend (`odoo_messenger_api`,
dbsl_store 19.0) was read for reference only; nothing is copied, because its
chat layer ran portal users as superuser, let anyone enumerate every user,
did not enforce blocking when a chat was created, had no hang-up signal for
an ongoing call and read the call's video flag before the camera was on.

## Built on Odoo Discuss, not beside it

Chats are `discuss.channel` rows (`chat` for one-to-one, `group` for
groups), so a conversation started on the phone is the same one in Odoo's web
Discuss, and a call from the browser rings the phone. What Odoo already has on
all three versions is used as is:

| Need | Odoo 18 | 19 | 20 | Used |
|---|---|---|---|---|
| Seen | `seen_message_id` | same | same | native |
| Delivered | `fetched_message_id` | same | **gone** | own `kormi.chat.receipt` |
| Mute 8 h / 1 day / 7 days | `mute_until_dt` | same | same | native |
| Pin a message | `pinned_at`, `set_message_pin` | same | same | native |
| Presence (online dot) | `bus.presence` | `mail.presence` | `mail.presence` | `res.partner.im_status` |
| Call history | **none** | `discuss.call.history` | same | own `kormi.call.log` |
| Call signalling | `/mail/rtc/*`, `discuss.channel.rtc.session/*` bus events | same | same | native |
| ICE servers | `mail.ice.server` | same | same | native, edited from our settings |

Own models only where a version lacks the feature, so behaviour is identical
everywhere.

## Admin settings (Kormi configuration → Chat & Calls)

- Chat on/off; portal users may chat (yes/no); portal users may call.
- Voice calls, video calls on/off.
- Attachments: max file size (MB), and each kind on/off — gallery images,
  camera photos, documents, voice notes, downloads, GIFs/stickers.
- Groups: who may create them (everyone / internal only / managers only).
- ICE: STUN and TURN servers (URL, username, credential). On install a public
  STUN server is set if none exists. TURN needs the company's own server
  (coturn); without it calls between different networks can fail, and the
  app says so instead of ringing forever.
- Blocking: a user or portal partner can be blocked from chat, from calls,
  or both, with a reason shown to them ("You are blocked from chat: …").

## Errors the app shows, by code

`chat_disabled`, `calls_disabled`, `video_disabled`, `portal_not_allowed`,
`blocked` (+ reason), `recipient_blocked`, `file_too_large` (+ limit),
`file_type_not_allowed`, `ice_not_configured` ("Ask your administrator to
set up a call server"), `turn_unreachable` (app-side, when ICE gathering
finds no relay candidate and the call fails).

## Calls — the bugs to fix from OdooHub

- Other side hangs up → both sides end: server ends the call for everyone
  when a one-to-one call drops to one participant, broadcasts
  `discuss.channel.rtc.session/ended`, and sends a data-only `call_ended`
  push so a phone whose socket is asleep also stops ringing.
- Correct ring type: the invite carries `video` from the caller's request,
  not from the camera state.
- Audio quality: echo cancellation, noise suppression, auto gain on the
  capture; Android in communication mode; Opus with FEC.
- Routing: earpiece by default for voice, speaker for video, wired headset and
  Bluetooth picked up when plugged, switchable in call.
- Proximity sensor turns the screen off at the ear.
- Camera flip, camera off, voice ⇄ video switch mid-call.
- Survives lock screen/background: foreground service during a call;
  incoming calls through the full-screen call UI (CallKit / ConnectionService).
- Call log: who, direction, voice/video, answered/missed/declined, start,
  duration.

## Messages

Text, emoji, GIF, images (gallery/camera), documents, voice notes; download;
reply; edit/delete own; pin; reactions; typing; sent → delivered → seen ticks;
online/last-seen; unread counts; mute per chat (8 h, 1 day, 7 days, always);
push for messages (respecting mute) and calls, with ringtone and sounds.

## App

Bottom bar: Team is replaced by **Chat** (Chats | Calls tabs). Team opens
from the Employees card on Overview. Notifications stay behind the bell.
Screens: chat list, contact picker by department, new group, conversation,
attachment sheet, call screen, incoming call, call info.

## AI assistant (managers and HR only)

Answers HR questions only — attendance, lateness, time off, payroll, employee
details, KPIs, reports — through server-side tools that read with the
asking user's own Odoo rights, so it can never show more than Odoo would.
Provider and key set by the admin. Off by default. Every question logged.

## Phases — status 2026-09-24

1. **Done.** Backend module: settings, blocking, receipts, call log, chat API,
   call hooks, push. 26 tests green on 18, 19 and 20.
2. **Done.** App chat: list, contacts by department, groups, conversation,
   attachments, voice notes, emoji, receipts, presence, typing, mute, pins,
   reactions, push. Verified on the emulator against the 19 demo: live
   receive over the websocket, sent → seen ticks turning blue live.
3. **Built and verified phone ⇄ Odoo web (2026-09-24).** Emulator app ⇄
   Odoo 19 web Discuss in Chromium with fake camera/mic: ring delivered live,
   two-way audio (0 packets lost, ~6 ms jitter), two-way video, voice → video
   switch, camera flip, camera off, and the web side hanging up ends the phone
   at once (server: no sessions left, log `ended`, duration recorded).
   Odoo protocol details that had to be matched (peer_to_peer.js):
   - the web's first offer carries only the data channel; the answerer adds
     audio/camera/screen transceivers and sends its own offer back;
   - Odoo marks a peer ready (and only then attaches its tracks) after a
     `broadcast {sequence}` arrives on the data channel, sent after `info`;
   - send `info {isCameraOn}` before adding a camera track, not after;
   - offer and ICE candidate arrive together — create one connection per peer.
   Needs a TURN server when the two sides cannot reach each other directly
   (here: emulator NAT + Cloudflare WARP). **Still needs a real phone:** sound
   quality, earpiece/speaker/Bluetooth/wired routing, proximity screen-off.
4. **Done** as its own module, `dotbd_kormi_ai` (6 tests green on 18/19/20).
   Verified the app → Odoo → Anthropic path; a real key is needed for a
   real answer.

## Group calls, meetings, screen sharing, SFU — status 2026-09-24

Built on the same Odoo RTC sessions, so phone and web share one call.

- **Group calls.** Grid of everyone (name, camera or avatar, muted badge);
  "Leave" instead of "End". `kormi.call/state {count}` goes to every member
  on each join/leave, so a group or `#channel` shows
  "Call in progress · N people · Join" to anyone not in it.
- **Channels (#general…) are meetings.** Listed in Chat with `#`; joining
  does not ring everyone (Odoo only rings in chats and groups); pushes in a
  channel go to mentioned people only. "New meeting" (Calls tab → +) makes a
  group and starts a video call.
- **Someone leaves:** the rest carry on. **Everyone else leaves:** "Waiting
  for others… (m:ss)" for 3 minutes, then the phone leaves and the call log
  closes. **Dropped by the network:** the heartbeat finds its session gone
  and rejoins (up to 3 tries) while anyone is still in the call.
- **Link repair.** Every heartbeat, a link to someone still in the call that
  is missing, failed, or never connected for 12 s is rebuilt with a fresh
  offer (newer `sequence`, or Odoo refuses it). A peer `disconnect` is only
  a hint: Odoo addresses peer messages to the person, so after a rejoin a
  disconnect meant for our old session arrives too.
- **Offer collisions** follow Odoo's rule (`hasPriority`): the higher
  session id's offer wins; the other side rolls back.
- **Signalling is batched** (100 ms, one request — `/call/signal` takes
  `notifications=[{targets, content}]`), as Odoo's own client does: a
  request per ICE candidate exhausted the demo server's DB pool and lost an
  offer.
- **One WebRTC step at a time** on the phone (`_serial`): interleaving a
  track hookup on one connection with an answer or a close on another
  crashed libwebrtc (SIGABRT/SIGSEGV on its signalling thread).
- **Screen sharing, both ways.** Web → phone: shown large (pinch-zoom), people
  in a strip. Phone → web: Android's consent, a mediaProjection foreground
  service, then the third ("screen") transceiver; Odoo web shows it LIVE.
- **SFU.** Odoo moves a call of 3+ to its SFU (odoo/sfu, mediasoup) only when
  Discuss settings have an RTC server. Odoo web keeps a peer-to-peer link for
  clients not on the SFU ("users who failed to connect to the SFU"), and the
  app uses that: web users talk through the SFU, the phone stays
  peer-to-peer with each of them. A native SFU client in the app is not built
  (mediasfu_mediasoup_client 0.1.4 would be the base); the fallback's cost is
  that the phone uploads one stream per web user, fine for small meetings.

Verified on the emulator against the 19 demo (2 headless Chromium users +
the app), 2026-09-24: 3-way audio on every link; one leaves, the rest carry
on; they rejoin; web screen share on the phone, started before or during the
phone's time in the call; phone screen share seen LIVE in Odoo web; network
cut ~100 s → session timed out → app rejoined, links rebuilt, no crash;
everyone else left → waiting countdown → auto-leave after 3 min, log `ended`;
local odoo/sfu 1.3.3 on Node 24: web on SFU, phone on p2p, audio both ways.
**Not verified:** real phones, many participants, a phone as SFU client.
Headless Chromium quirk: rejoining in the same page gets no media even
web↔web — a fresh page is fine.

## Meetings, in-call extras, recording — status 2026-09-24 (module 1.1.0)

**Odoo 18/19/20, checked live, not only by tests.** Two real bugs were found
that the server tests could not see, both fixed:
- Odoo 20: the websocket `subscribe` needs `check_outdated` (KeyError
  otherwise) — the phone received nothing live on 20 (no calls, messages,
  typing). The app now sends it; 18/19 ignore it. Verified: call + live chat.
- All versions: Odoo only drops a silent call session when a participant's
  client runs `_rtc_sync_sessions`; our heartbeat did not, so a phone left
  with a vanished web user stayed in the call. `/call/ping` now syncs.
  Verified live on 18.
Live phone ⇄ web calls verified on 18 (audio, video both ways, hang-up) and
20 (audio, web video, hang-up, live chat); 19 as before.

**Meetings.** Chat › Meetings tab: going on now (Join), coming up, last 7
days; "Start now" (meeting group + video call, alone is fine — share the
link) and "Schedule" (name, date, time, length, people, agenda; creates a
Calendar event with the join link when Calendar is installed). Groups and
channels have Odoo's invite link (`/chat/<id>/<uuid>`, guests enter a name).
Conversation menu as in Odoo: join the call (with camera), invite people
(adds, and rings them when a call is on), share link, mute 15 min / 1 h /
3 h / 8 h / 24 h / until turned back on, members, leave (with confirmation).

**In the call.** Speaking indicator from WebRTC audio levels (green glowing
tile, breathing ring, bouncing bars; our own state sent as Odoo's
`isTalking`), raise hand ✋ (Odoo's `isRaisingHand`), deafen, participants
with Add people, messages (with "Return to call"), grid / speaker layout (tap
a tile to pin), share invite link, "Reconnecting…" after two missed
heartbeats, picture-in-picture when leaving the app (floating 6.0).
Not built: blur background, push-to-talk, microphone choice (Android routes
input with the output).

**Recording** (Odoo web; the phone cannot mix call audio). People in
"kormiDotHRM: Record meetings" get Record in the call bar (under More on
19/20). The browser mixes everyone's audio and draws a canvas (grid, or a
shared screen large with people beside it), MediaRecorder VP9/Opus in 10 s
chunks uploaded as it goes; stopping (or leaving the call) joins them and,
when the server has ffmpeg, adds the duration/seek index (stream copy).
Everyone sees "REC · X is recording" (web badge, app badge) and a line in the
conversation. Access: private to the recorder; share with internal or portal
users; share link "only people it is shared with" (sign-in) or "anyone with
the link" (token, renewable); download for the recorder and managers
("kormiDotHRM: Manage all meeting recordings", implied by kormiDotHRM
Administrator), who also see every recording and delete to free disk space
(file deleted with it). Discuss › Meeting Recordings in Odoo; Chat ›
Meetings › Meeting recordings in the app (play, share, link, download,
delete). One JS file for 18/19/20: registry API differs per version (18
`callActionsRegistry.add`, 19/20 `registerCallAction`); Odoo 20's Owl has no
`reactive` and `@mail/core/common/action` does not exist on 18 — both read at
run time, since a failed import breaks the whole web client.
Verified on the 19 demo: 3-person call recorded 72 s with a screen share,
REC shown on web and phone, file VP9 1280×720 + Opus, shared → played in the
app. Web bundle loads cleanly on 18, 19 and 20.


## Real-world round and Odoo 20 extras — status 2026-09-25 (module 1.1.10 / 20.0.1.1.10)

Tested on dbsl_odoo2 with two phones and Odoo web: voice, video, decline → busy, both calling at
once, busy from web, offline callee ("Calling…" → unavailable), locked phone (full-screen ring with
photo), add a person (1:1 → group), screen share (one at a time), group network drop, @mentions,
meeting reminders — all pass.

Fixed in this round (server and app):
- Answering built the connection before ICE servers were known; `max-bundle` (76 → 14 candidates).
- A heartbeat reply that missed a just-joined person closed working links at 3 s → only drop a
  link missing from two replies, or missing and not connected.
- One-way black video after a reconnect (re-attach the renderer).
- Ring ids per call (not per chat) — orphaned Android Telecom calls blocked later rings.
- `activeCalls()` returns CallKitParams — the "caller hung up" handler never ended the ring.
- Links behind Cloudflare now https (`compat.public_base_url`), so photos and invite links load.
- Invites from inside Odoo's join created the call log too late (call id 0).
- Decline: "busy" reaches the caller before Odoo's "session ended".

Added:
- @mentions (+ @everyone), pushes even in muted chats, `html2plaintext` link footnotes removed.
- Add people to a 1:1 call (`/call/upgrade`), meeting reminders (cron, 10 min before and at start),
  "Calling…" vs "Ringing…" (`/call/ringing`), busy check for Odoo web callers, one screen share at a
  time on Odoo web too (`static/src/call/one_screen_share.js`, 18/19/20).
- Odoo 20: polls (`/poll/create`, `/poll/vote`, `/poll/end`, `/message`; `kormi.chat/poll` event),
  favorite chats (`/favorite`); `/settings` says which exist (`polls`, `poll_create`, `favorites`).
