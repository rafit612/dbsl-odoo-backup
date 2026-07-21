# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError

_SESSION_GAP_S = 300  # no sighting for 5 minutes = the presence session ends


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

    def _prune_auto_learned_photos(self, max_keep: int = 20):
        """Auto-learning runs unattended and indefinitely, so cap it: beyond `max_keep`
        auto-learned photos per identity, drop the OLDEST ones first. Manually-added and
        resolved-unknown photos are never touched by this — only the passive auto_learned
        source, since that's the one with no human review per photo."""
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
    def run_auto_learn_scan(self, days: int = 90) -> dict:
        """The manual counterpart to the passive per-sighting auto-learn (server-side
        pipeline._maybe_auto_learn, which only sees NEW sightings as they happen). This
        re-scans face.recognition.event history — which already has every sighting's match
        score logged, so no re-matching against embeddings is needed — and pulls any
        high-confidence one into the gallery as a training photo. Idempotent: each photo's
        event_uid is derived from the source event's, so running this repeatedly (e.g. after
        enrolling someone new) only ever adds what's missing.

        Triggered from Settings → Auto-Learning → "Scan & Learn Now"."""
        threshold = float(self.env["ir.config_parameter"].sudo().get_param(
            "face_attendance.auto_learn_min_score", "0.62"))
        cutoff = fields.Datetime.now() - timedelta(days=days)
        Event = self.env["face.recognition.event"].sudo()
        events = Event.search([
            ("identity_id", "!=", False), ("score", ">=", threshold), ("ts", ">=", cutoff),
        ])
        Photo = self.env["face.identity.photo"].sudo()
        # Build every new photo's vals first and create them in ONE batched call at the end —
        # face.identity.photo.create() notifies the server to resync its gallery (a real,
        # multi-second embedding rebuild) once per create() CALL, not once per row, so calling
        # create() individually inside this loop would fire one full gallery rebuild PER
        # matching event — with even a modest history that's minutes of sequential HTTP calls
        # for no benefit. One batch = one rebuild.
        vals_list = []
        touched = self.browse()
        for ev in events:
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
        if vals_list:
            Photo.create(vals_list)
            for identity in touched:
                identity.embedding_version += 1
        touched._prune_auto_learned_photos()
        return {"scanned": len(events), "created": len(vals_list)}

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
