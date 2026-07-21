# Features backlog — "do these last"

Explicitly deferred by the client until after the core (recognition + attendance +
retention) works. Recorded here so nothing is lost. Not scheduled into a phase yet.

## Live-view / GUI (Odoo side)
- [x] **Multi-camera view** — Camera Wall page (Face Attendance → Camera Wall,
      `/face_attendance/wall`): grid of all enabled cameras' live feeds, auto-reconnect. ✅
- [x] **Capture snapshot from the GUI** — "Capture Snapshot" button on a camera pulls the
      current frame (server `/api/snapshot/<cam>`) and stores it on the record. ✅
- [x] **Start/Stop the server from Odoo** — Pause / Resume / Restart / Shutdown buttons on
      `face.server` (server `/api/control`). Cold-start needs systemd (Restart=always). ✅
- [ ] **Camera audio** — listen to the mic while viewing live (needs WebRTC/go2rtc; MJPEG
      can't carry audio). Bring the WebRTC migration forward to unlock this.
- [ ] **Record a clip** (not just snapshot) + client-side download.
- [ ] **Timeline / time-frame slider** — scrub recorded footage (needs recording storage).
- [ ] **Draw zones on the camera image** — mark entry/exit/workplace areas (canvas overlay
      → `face.camera.line_config`).

## Camera control (device side, ONVIF/vendor)
- [ ] **PTZ rotate** — pan/tilt/zoom the camera from Odoo if the device supports it (ONVIF PTZ).
- [ ] **Access the camera's local storage** — read SD-card / on-device recordings if the
      device exposes them (ONVIF replay / vendor API).

## Alerts / security (theft-detection family)
- [ ] **Motion-detect notification** — alert when motion is seen.
- [ ] **After-hours intrusion alert** — if a person appears after a configured time window,
      raise an **alert + audio/siren** (theft detection). Ties into schedules per camera/zone.

## Deployment
- [x] **In-app Setup Guide** — a page inside the Odoo app (Face Attendance → Setup Guide,
      `/face_attendance/setup`) walking users through deploying the GitHub-hosted server app.
      Repo URL = system param `face_attendance.github_url`. ✅ done.
- [ ] **`server/DEPLOYMENT.md`** — the deeper ops reference (systemd hardening, firewall,
      reverse proxy/TLS, multi-server scaling, backups). Complements the in-app quickstart.

## Notes
- Several of these (audio, multi-cam, timeline, recording) are much easier once the live
  feed moves from MJPEG to **WebRTC/go2rtc** — see ARCHITECTURE Phase 6. Consider bringing
  that forward when we start this backlog.
- Siren/audio-out may need a camera that supports two-way audio / alarm output (ONVIF).
