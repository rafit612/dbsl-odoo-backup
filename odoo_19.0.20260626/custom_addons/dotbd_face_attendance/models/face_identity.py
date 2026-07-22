# -*- coding: utf-8 -*-
import json
import logging
from datetime import timedelta

import requests

from odoo import api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

_SESSION_GAP_S = 300  # no sighting for 5 minutes = the presence session ends

# ---- Gemini REST helpers (no SDK dependency — plain `requests`, same pattern this module
# already uses for the face server's own REST API). Verified against the live Gemini API docs
# (ai.google.dev/api/models, ai.google.dev/api/generate-content) before writing these:
#   GET  https://generativelanguage.googleapis.com/v1beta/models?key=API_KEY
#        -> {"models": [{"name": "models/gemini-2.0-flash", "supportedGenerationMethods": [...]}]}
#   POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key=API_KEY
#        body: {"contents":[{"parts":[{"text":...}, {"inline_data":{"mime_type":..., "data":b64}}]}],
#               "generationConfig": {"response_mime_type": "application/json", "response_schema": {...}}}
_GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"


def gemini_list_models(api_key: str) -> tuple[list[str], str | None]:
    """Returns (model_names, recommended_name). Only keeps models that support
    generateContent — every current Gemini model accepts image input through that same
    method (there's no separate 'vision' flag in the API), so this is the right filter, not
    an approximation.

    Recommendation heuristic: a raw reverse-alphabetical sort is NOT good enough here — a
    real account's model list mixes in plenty of generateContent-capable models that aren't
    general-purpose vision-chat models at all (image/music GENERATION models like
    'nano-banana-*'/'lyria-*', robotics/computer-use/research AGENTS, TTS models, open-weight
    'gemma-*' models) and picking one of those for a same-person judgment call would either
    fail outright or behave unpredictably. So: (1) drop anything clearly not a general
    chat/vision model by name, (2) drop '-preview' builds (unstable, can change or vanish
    without notice — a poor fit for a recurring automated feature), (3) STRONGLY prefer a
    '-latest' alias if one exists — Google keeps those pointed at their current recommended
    model of that tier, so picking one means never having to chase version bumps by hand as
    Gemini evolves, (4) among what's left, prefer 'flash' (cost/speed) over 'pro'."""
    resp = requests.get(f"{_GEMINI_BASE}/models", params={"key": api_key}, timeout=20)
    resp.raise_for_status()
    data = resp.json()
    names = [
        m["name"] for m in data.get("models", [])
        if "generateContent" in (m.get("supportedGenerationMethods") or [])
        and "embedding" not in m["name"] and "aqa" not in m["name"]
    ]
    names.sort(reverse=True)

    _NOT_A_CHAT_MODEL = (
        "image", "banana", "lyria", "clip", "gemma", "robotics", "computer-use",
        "research", "antigravity", "tts", "audio",
    )
    general_purpose = [
        n for n in names
        if not any(bad in n for bad in _NOT_A_CHAT_MODEL)
    ]
    stable = [n for n in general_purpose if "preview" not in n]
    pool = stable or general_purpose or names  # fall back rather than recommend nothing

    latest = [n for n in pool if n.endswith("-latest")]
    # 'flash-lite' trades accuracy for even lower cost/latency than plain 'flash' — fine as a
    # fallback, but plain 'flash' is the better default for a judgment call like this one.
    latest_flash = [n for n in latest if "flash" in n and "lite" not in n]
    flash = [n for n in pool if "flash" in n and "lite" not in n]
    pro = [n for n in pool if "pro" in n]
    recommended = (
        latest_flash or latest or flash or pro or pool or [None]
    )[0]
    return names, recommended


def _gemini_verify_same_person(api_key: str, model: str, candidate_b64: str,
                               reference_b64: str) -> dict:
    """Asks Gemini to compare two face photos and judge whether they're the same person.
    Returns {"same_person": bool, "confidence": float, "reason": str} — uses Gemini's
    structured-output mode (response_schema) so the answer is guaranteed valid JSON, not
    something that needs fragile text parsing."""
    url = f"{_GEMINI_BASE}/models/{model.removeprefix('models/')}:generateContent"
    body = {
        "contents": [{
            "parts": [
                {"text": (
                    "You are verifying face-recognition matches for an attendance system. "
                    "Image 1 is a NEW sighting from a camera. Image 2 is a REFERENCE photo of "
                    "a person already enrolled by name. Judge ONLY whether they show the SAME "
                    "individual (ignore lighting/angle/expression differences; focus on facial "
                    "structure). Be conservative — if genuinely uncertain, say not the same "
                    "person with lower confidence rather than guessing yes."
                )},
                {"inline_data": {"mime_type": "image/jpeg", "data": candidate_b64}},
                {"inline_data": {"mime_type": "image/jpeg", "data": reference_b64}},
            ],
        }],
        "generationConfig": {
            "response_mime_type": "application/json",
            "response_schema": {
                "type": "OBJECT",
                "properties": {
                    "same_person": {"type": "BOOLEAN"},
                    "confidence": {"type": "NUMBER"},
                    "reason": {"type": "STRING"},
                },
                "required": ["same_person", "confidence", "reason"],
            },
        },
    }
    resp = requests.post(url, params={"key": api_key}, json=body, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(text)


def _b64_of(image_field_value) -> str | None:
    """Odoo Image/Binary fields already hold base64 bytes — just decode to str if needed."""
    if not image_field_value:
        return None
    if isinstance(image_field_value, bytes):
        return image_field_value.decode()
    return image_field_value


class FaceIdentity(models.Model):
    _name = "face.identity"
    _description = "Enrolled Face Identity"
    _inherit = ["mail.thread"]
    _order = "name"

    name = fields.Char(compute="_compute_name", store=True)
    kind = fields.Selection(
        [
            ("employee", "Employee"),
            ("contact", "Contact"),
            ("resident", "Resident"),
            ("guest", "Guest"),
        ],
        required=True, default="employee", tracking=True,
    )
    employee_id = fields.Many2one("hr.employee", string="Employee", ondelete="cascade")
    partner_id = fields.Many2one("res.partner", string="Contact", ondelete="cascade")

    image = fields.Image(string="Reference Photo", max_width=1024, max_height=1024)
    photo_ids = fields.One2many(
        "face.identity.photo", "identity_id", string="Additional Reference Photos",
        help="Extra training photos, mainly learned automatically from resolved Unknown "
             "Visitors. The server matches against ALL of these plus the primary photo "
             "(whichever is closest), so accuracy improves as more get added.",
    )
    photo_count = fields.Integer(compute="_compute_photo_count")
    embedding_version = fields.Integer(
        default=0, readonly=True,
        help="Bumped by the server each time it (re)builds this identity's embedding.",
    )
    active = fields.Boolean(default=True)

    @api.depends("photo_ids")
    def _compute_photo_count(self):
        for rec in self:
            rec.photo_count = len(rec.photo_ids)

    _employee_or_partner = models.Constraint(
        "CHECK (employee_id IS NOT NULL OR partner_id IS NOT NULL)",
        "An identity must link to either an employee or a contact.",
    )

    @api.depends("employee_id", "partner_id", "kind")
    def _compute_name(self):
        for rec in self:
            if rec.employee_id:
                rec.name = rec.employee_id.name
            elif rec.partner_id:
                rec.name = rec.partner_id.name
            else:
                rec.name = "New Identity"

    @api.constrains("kind", "employee_id")
    def _check_employee_kind(self):
        for rec in self:
            if rec.kind == "employee" and not rec.employee_id:
                raise ValidationError("Employee identities must have an employee set.")

    # ---- keep the server gallery in sync when enrollment changes ----
    _GALLERY_FIELDS = {"image", "active", "employee_id", "partner_id"}

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._notify_gallery()
        return records

    def write(self, vals):
        res = super().write(vals)
        if self._GALLERY_FIELDS & set(vals):
            self._notify_gallery()
        return res

    def unlink(self):
        servers = self.env["face.server"].sudo()
        res = super().unlink()
        servers.notify_gallery_changed()   # rebuild drops the deleted identity server-side
        return res

    def _notify_gallery(self):
        self.env["face.server"].sudo().notify_gallery_changed()

    def _resolve_image_source(self):
        """Fall back to the employee/partner photo when no explicit reference is set."""
        self.ensure_one()
        if self.image:
            return self.image
        if self.employee_id:
            return self.employee_id.image_1920
        if self.partner_id:
            return self.partner_id.image_1920
        return False

    def _all_reference_images(self):
        """Every image the gallery should embed for this identity: the primary photo plus
        every learned/manual photo in photo_ids. Multiple images per identity let the server
        match against whichever is closest instead of a single posed reference shot."""
        self.ensure_one()
        images = []
        primary = self._resolve_image_source()
        if primary:
            images.append(primary)
        images += [p.image for p in self.photo_ids if p.image]
        return images

    def _prune_auto_learned_photos(self, max_keep: int | None = 20):
        """Auto-learning runs unattended and indefinitely, so by default it's capped: beyond
        `max_keep` auto-learned photos per identity, drop the OLDEST ones first. Pass
        `max_keep=None` to skip pruning entirely (uncapped — see run_auto_learn_scan's
        'Full Master Scan' mode). Manually-added and resolved-unknown photos are never
        touched by this — only the passive auto_learned source, since that's the one with
        no human review per photo."""
        if max_keep is None:
            return
        Photo = self.env["face.identity.photo"].sudo()
        for identity in self:
            auto = Photo.search(
                [("identity_id", "=", identity.id), ("source", "=", "auto_learned")],
                order="create_date desc",
            )
            if len(auto) > max_keep:
                auto[max_keep:].unlink()

    # ---- manual/bulk auto-learn: re-scan EXISTING history --------------------------
    @api.model
    def run_auto_learn_scan(self, days: int | None = None, max_keep: int | None = None) -> dict:
        """The manual counterpart to the passive per-sighting auto-learn (server-side
        pipeline._maybe_auto_learn, which only sees NEW sightings as they happen). This
        re-scans EVERY source of already-identity-linked photos in the module — not just
        face.recognition.event (which has a logged match score) but also resolved
        face.unknown.visitor sightings (an even stronger signal: a human confirmed the
        identity, not just a score threshold) — and pulls them into the gallery as training
        photos. Idempotent: each photo's event_uid is derived from the source record's, so
        running this repeatedly (e.g. after enrolling someone new) only ever adds what's
        missing, never duplicates.

        `days=None` (default) = full history, no time cutoff — "Full Master Scan".
        `max_keep=None` (default) = uncapped — every qualifying sighting becomes a training
        photo, no pruning. Pass an int for either to bound a run (e.g. the old default was
        days=90, max_keep=20 for a lighter incremental pass). NOTE on the uncapped default:
        live matching compares a new sighting against EVERY photo in an identity's gallery,
        so a very large gallery makes matching linearly slower and increases the server's
        RAM footprint — fine at the scale of dozens-to-low-hundreds of photos per person,
        worth revisiting (pass an explicit max_keep) if a gallery grows into the thousands.

        Triggered from Settings → Auto-Learning → "Scan & Learn Now" (Full Master Scan)."""
        threshold = float(self.env["ir.config_parameter"].sudo().get_param(
            "face_attendance.auto_learn_min_score", "0.62"))
        cutoff = (fields.Datetime.now() - timedelta(days=days)) if days is not None else False

        Photo = self.env["face.identity.photo"].sudo()
        # Build every new photo's vals first and create them in ONE batched call at the end —
        # face.identity.photo.create() notifies the server to resync its gallery (a real,
        # multi-second embedding rebuild) once per create() CALL, not once per row, so calling
        # create() individually inside this loop would fire one full gallery rebuild PER
        # matching event — with even a modest history that's minutes of sequential HTTP calls
        # for no benefit. One batch = one rebuild.
        vals_list = []
        touched = self.browse()
        scanned = 0

        Event = self.env["face.recognition.event"].sudo()
        rec_domain = [("identity_id", "!=", False), ("score", ">=", threshold)]
        if cutoff:
            rec_domain.append(("ts", ">=", cutoff))
        rec_events = Event.search(rec_domain)
        scanned += len(rec_events)
        for ev in rec_events:
            uid = f"learn-{ev.event_uid}" if ev.event_uid else f"learn-rec-{ev.id}"
            if Photo.search_count([("event_uid", "=", uid)]):
                continue
            image_b64 = ev.snapshot or ev._fetch_bytes("snapshot", ev.snapshot_filename)
            if not image_b64:
                continue
            vals_list.append({
                "identity_id": ev.identity_id.id, "image": image_b64,
                "source": "auto_learned", "match_score": ev.score, "event_uid": uid,
            })
            touched |= ev.identity_id

        # Resolved unknown-visitor sightings: no `score` field (they're not raw recognition
        # matches), but a human explicitly confirmed the identity when resolving — a stronger
        # signal than a score threshold, so these belong in a full scan too.
        Unknown = self.env["face.unknown.visitor"].sudo()
        unk_domain = [("resolved_identity_id", "!=", False)]
        if cutoff:
            unk_domain.append(("last_seen", ">=", cutoff))
        unk_events = Unknown.search(unk_domain)
        scanned += len(unk_events)
        for ev in unk_events:
            uid = f"learn-unk-{ev.event_uid}" if ev.event_uid else f"learn-unk-{ev.id}"
            # Resolving an Unknown Visitor already learns a photo at resolve-time
            # (_learn_from_sighting, source='resolved_unknown') WITHOUT setting event_uid — it
            # links via unknown_visitor_id instead — so dedup on BOTH or this scan would create
            # a second, redundant photo for every already-resolved sighting.
            if Photo.search_count(["|", ("event_uid", "=", uid),
                                   ("unknown_visitor_id", "=", ev.id)]):
                continue
            image_b64 = ev.snapshot or ev._fetch_bytes("snapshot", ev.snapshot_filename)
            if not image_b64:
                continue
            vals_list.append({
                "identity_id": ev.resolved_identity_id.id, "image": image_b64,
                "source": "auto_learned", "match_score": 1.0, "event_uid": uid,
            })
            touched |= ev.resolved_identity_id

        if vals_list:
            Photo.create(vals_list)
            for identity in touched:
                identity.embedding_version += 1
        touched._prune_auto_learned_photos(max_keep=max_keep)
        return {"scanned": scanned, "created": len(vals_list)}

    # ---- AI-assisted learning: Gemini as a second opinion on BORDERLINE matches ------
    @api.model
    def run_ai_assisted_learn_scan(self, limit: int = 50) -> dict:
        """Plain auto-learn only accepts sightings scoring >= auto_learn_min_score (0.62
        default) — anything below that is deliberately left alone because the local
        cosine-similarity score alone isn't trustworthy enough there. That gray zone (a
        floor of 0.35 up to that threshold) is exactly where a second opinion helps: this
        sends each candidate's face crop, alongside the identity's current primary photo, to
        Gemini's vision model and asks it to judge same-person or not. Only sightings Gemini
        confirms (same_person=true, confidence >= 0.6) become training photos — this is a
        CORRECTIVE gate, not a rubber stamp: it's expected to reject a meaningful fraction of
        candidates, that's the point.

        `limit` caps how many Gemini calls one run makes (default 50) — each one is a real,
        metered API call, so an accidental scan across years of history shouldn't silently
        burn through a quota; run it again to keep working through a larger backlog
        (idempotent, same as run_auto_learn_scan).

        Triggered from Settings → AI-Assisted Learning → "Start Learning with AI"."""
        params = self.env["ir.config_parameter"].sudo()
        api_key = params.get_param("face_attendance.gemini_api_key")
        model = params.get_param("face_attendance.gemini_model") or "models/gemini-2.0-flash"
        if not api_key:
            raise ValidationError("Set a Gemini API Key in Settings first.")

        upper = float(params.get_param("face_attendance.auto_learn_min_score", "0.62"))
        lower = float(params.get_param("face_attendance.ai_learn_min_score", "0.35"))
        Event = self.env["face.recognition.event"].sudo()
        events = Event.search([
            ("identity_id", "!=", False), ("score", ">=", lower), ("score", "<", upper),
        ], order="ts desc", limit=limit)

        Photo = self.env["face.identity.photo"].sudo()
        confirmed = rejected = errors = 0
        vals_list = []
        touched = self.browse()
        for ev in events:
            uid = f"ai-{ev.event_uid}" if ev.event_uid else f"ai-rec-{ev.id}"
            if Photo.search_count([("event_uid", "=", uid)]):
                continue
            candidate_b64 = _b64_of(ev.snapshot) or ev._fetch_bytes("snapshot", ev.snapshot_filename)
            reference_b64 = _b64_of(ev.identity_id._resolve_image_source())
            if not candidate_b64 or not reference_b64:
                continue
            try:
                verdict = _gemini_verify_same_person(api_key, model, candidate_b64, reference_b64)
            except Exception as exc:
                errors += 1
                _logger.warning("Gemini verify failed for event %s: %s", ev.id, exc)
                continue
            if verdict.get("same_person") and float(verdict.get("confidence", 0)) >= 0.6:
                confirmed += 1
                vals_list.append({
                    "identity_id": ev.identity_id.id, "image": candidate_b64,
                    "source": "ai_verified", "match_score": ev.score, "event_uid": uid,
                })
                touched |= ev.identity_id
            else:
                rejected += 1
                _logger.info("Gemini rejected event %s as %s: %s (confidence %.2f)",
                            ev.id, ev.identity_id.name, verdict.get("reason", ""),
                            float(verdict.get("confidence", 0)))

        if vals_list:
            Photo.create(vals_list)
            for identity in touched:
                identity.embedding_version += 1
        return {"scanned": len(events), "confirmed": confirmed, "rejected": rejected,
                "errors": errors, "created": len(vals_list)}

    # ---- presence-duration tracking (see face.presence.session) --------------------
    def _touch_presence_session(self, camera, ts) -> None:
        """Called on every recognition sighting (face_recognition_event.create). Extends the
        identity's currently-open session if it's the same camera within the gap window,
        otherwise closes it and opens a new one — this is what "how long was X here" is built
        from, for every identity kind (employee/contact/resident/guest alike)."""
        self.ensure_one()
        if not ts:
            return
        Session = self.env["face.presence.session"].sudo()
        cam_id = camera.id if camera else False
        open_sess = Session.search(
            [("identity_id", "=", self.id), ("closed", "=", False)], limit=1)
        if open_sess:
            same_camera = open_sess.camera_id.id == cam_id
            within_gap = (ts - open_sess.last_ts) <= timedelta(seconds=_SESSION_GAP_S)
            if same_camera and within_gap:
                open_sess.last_ts = ts
                return
            open_sess.write({"closed": True, "end_ts": open_sess.last_ts})
        Session.create({
            "identity_id": self.id, "camera_id": cam_id, "start_ts": ts, "last_ts": ts,
        })

    @api.model
    def _cron_close_stale_presence_sessions(self) -> None:
        """A session only closes when a NEW sighting tells us to (see _touch_presence_session
        above) — if someone simply leaves and is never seen again, nothing would ever close
        their open session without this sweep."""
        cutoff = fields.Datetime.now() - timedelta(seconds=_SESSION_GAP_S)
        stale = self.env["face.presence.session"].sudo().search([
            ("closed", "=", False), ("last_ts", "<", cutoff),
        ])
        for sess in stale:
            sess.write({"closed": True, "end_ts": sess.last_ts})
