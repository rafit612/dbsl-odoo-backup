# -*- coding: utf-8 -*-
"""iCalendar availability exchange.

Channel managers and the large travel sites all speak iCal for availability, and
unlike their booking APIs it needs no credentials, no contract and no approval:
you hand them a URL and they poll it. That makes it the one piece of OTA
integration that can be built and shipped without an account, so it is what this
module implements.

Two directions:

* **Export** — a read-only feed per room type. Each confirmed or in-house night
  becomes a VEVENT, which the far end reads as "not available". This is what
  stops a room being sold twice across channels.
* **Import** — a booked-elsewhere calendar is pulled in and turned into
  ``hotel.room.block`` records, so an Airbnb reservation takes the room off sale
  here too.

Deliberately *not* attempted: rates, restrictions and reservation details. iCal
cannot carry them, and pretending otherwise would produce a feed that looks
richer than it is.
"""
import logging
import re
from datetime import date, datetime, timedelta
from urllib.request import Request, urlopen

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)

# Deliberately small. A calendar this size is already a red flag, and an
# unbounded read from a third-party URL is how a cron job takes a server down.
MAX_ICAL_BYTES = 2 * 1024 * 1024
ICAL_TIMEOUT = 20


def _ical_escape(value):
    """Escape a string for an iCalendar text field (RFC 5545 §3.3.11)."""
    if not value:
        return ''
    return (
        str(value)
        .replace('\\', '\\\\')
        .replace(';', r'\;')
        .replace(',', r'\,')
        .replace('\n', r'\n')
    )


def _fold(line):
    """Fold a content line to 75 octets, as the spec requires."""
    raw = line.encode('utf-8')
    if len(raw) <= 75:
        return line
    chunks, start = [], 0
    while start < len(raw):
        end = min(start + (75 if not chunks else 74), len(raw))
        # Never split a multi-byte character.
        while end < len(raw) and (raw[end] & 0xC0) == 0x80:
            end -= 1
        chunk = raw[start:end].decode('utf-8')
        chunks.append(chunk if not chunks else ' ' + chunk)
        start = end
    return '\r\n'.join(chunks)


class HotelIcalChannel(models.Model):
    """One external calendar, in or out."""

    _name = 'hotel.ical.channel'
    _description = 'Availability Calendar Channel'
    _order = 'property_id, name'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    property_id = fields.Many2one(
        'hotel.property', required=True, index=True, ondelete='cascade',
    )
    company_id = fields.Many2one(
        related='property_id.company_id', store=True, index=True,
    )
    room_type_id = fields.Many2one(
        'hotel.room.type', required=True,
        domain="[('property_id', '=', property_id)]",
        help="Which room type this calendar represents.",
    )
    direction = fields.Selection(
        [
            ('export', 'Export our availability'),
            ('import', 'Import their bookings'),
        ],
        default='export', required=True,
    )
    channel_kind = fields.Selection(
        [
            ('airbnb', 'Airbnb'),
            ('booking', 'Booking.com'),
            ('agoda', 'Agoda'),
            ('vrbo', 'Vrbo'),
            ('expedia', 'Expedia'),
            ('google', 'Google Hotels'),
            ('other', 'Other'),
        ],
        default='other', required=True,
        help="Informational. iCal is the same everywhere; this only labels the "
             "channel in reports.",
    )

    # --- export ----------------------------------------------------------
    access_token = fields.Char(
        readonly=True, copy=False,
        help="Makes the feed URL unguessable. Regenerate it to revoke a URL "
             "you have already handed out.",
    )
    feed_url = fields.Char(compute='_compute_feed_url')

    # --- import ----------------------------------------------------------
    source_url = fields.Char(
        string='Their Calendar URL',
        help="The iCal URL the channel gives you. Polled on a schedule and "
             "turned into room blocks.",
    )
    room_id = fields.Many2one(
        'hotel.room', string='Block This Room',
        domain="[('room_type_id', '=', room_type_id)]",
        help="Which of our rooms an imported booking takes off sale. Required "
             "for an import: a calendar says a room is gone, not which one.",
    )
    last_sync = fields.Datetime(readonly=True)
    last_sync_message = fields.Char(readonly=True)
    imported_block_count = fields.Integer(compute='_compute_block_count')

    _token_unique = models.Constraint(
        'unique (access_token)',
        'That calendar token is already in use.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('access_token'):
                vals['access_token'] = self.env['ir.sequence'].sudo().next_by_code(
                    'hotel.ical.channel'
                ) or self._new_token()
        return super().create(vals_list)

    @staticmethod
    def _new_token():
        import uuid
        return uuid.uuid4().hex

    @api.depends('access_token', 'direction')
    def _compute_feed_url(self):
        # get_base_url() rather than reading web.base.url by hand: 19.5 replaced
        # ir.config_parameter.get_param with typed accessors, and this helper
        # also honours a website-specific domain when one is configured.
        base = self.get_base_url()
        for channel in self:
            if channel.direction == 'export' and channel.access_token:
                channel.feed_url = (
                    f"{base}/hotel/ical/{channel.id}/{channel.access_token}.ics"
                )
            else:
                channel.feed_url = False

    @api.depends('room_id')
    def _compute_block_count(self):
        counts = dict(self.env['hotel.room.block']._read_group(
            [('ical_channel_id', 'in', self.ids)],
            groupby=['ical_channel_id'], aggregates=['__count'],
        ))
        for channel in self:
            channel.imported_block_count = counts.get(channel, 0)

    @api.constrains('direction', 'source_url', 'room_id')
    def _check_import_setup(self):
        for channel in self:
            if channel.direction != 'import':
                continue
            if not channel.source_url:
                raise ValidationError(self.env._(
                    "%(name)s imports a calendar, so it needs their calendar "
                    "URL.", name=channel.name,
                ))
            if not channel.room_id:
                raise ValidationError(self.env._(
                    "%(name)s needs to know which of our rooms to take off "
                    "sale. An iCal feed says a room is gone, not which one.",
                    name=channel.name,
                ))

    def action_regenerate_token(self):
        """Revoke the URL already handed out and mint a new one."""
        for channel in self:
            channel.access_token = self._new_token()
            _logger.info(
                "Availability calendar token regenerated for %s by %s",
                channel.display_name, self.env.user.login,
            )
        return True

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------
    def build_ical(self):
        """The feed for this channel.

        One VEVENT per booked stretch of the room type. Dates are written as
        DTSTART/DTEND VALUE=DATE with an exclusive end, which is exactly how
        hotel nights work and how every channel expects to read them.
        """
        self.ensure_one()
        today = fields.Date.context_today(self)
        horizon = today + timedelta(days=730)

        lines = self.env['hotel.booking.line'].sudo().search([
            ('room_type_id', '=', self.room_type_id.id),
            ('booking_state', 'in', ('confirmed', 'checked_in')),
            ('date_to', '>', today),
            ('date_from', '<', horizon),
        ], order='date_from')

        blocks = self.env['hotel.room.block'].sudo().search([
            ('room_id.room_type_id', '=', self.room_type_id.id),
            ('state', '=', 'active'),
            ('date_to', '>=', today),
            ('date_from', '<', horizon),
        ], order='date_from')

        stamp = fields.Datetime.now().strftime('%Y%m%dT%H%M%SZ')
        out = [
            'BEGIN:VCALENDAR',
            'VERSION:2.0',
            'PRODID:-//DotBD//Hotel Management//EN',
            'CALSCALE:GREGORIAN',
            'METHOD:PUBLISH',
            f'X-WR-CALNAME:{_ical_escape(self.room_type_id.display_name)}',
        ]

        for line in lines:
            out += self._vevent(
                uid=f'booking-{line.id}@{self.id}.dotbd',
                start=line.date_from,
                end=line.date_to,
                summary=self.env._("Booked"),
                stamp=stamp,
            )
        for block in blocks:
            out += self._vevent(
                uid=f'block-{block.id}@{self.id}.dotbd',
                start=block.date_from,
                # Blocks are inclusive of their last day; iCal DTEND is not.
                end=block.date_to + timedelta(days=1),
                summary=self.env._("Not available"),
                stamp=stamp,
            )

        out.append('END:VCALENDAR')
        return '\r\n'.join(_fold(line) for line in out) + '\r\n'

    def _vevent(self, uid, start, end, summary, stamp):
        return [
            'BEGIN:VEVENT',
            f'UID:{uid}',
            f'DTSTAMP:{stamp}',
            f'DTSTART;VALUE=DATE:{start.strftime("%Y%m%d")}',
            f'DTEND;VALUE=DATE:{end.strftime("%Y%m%d")}',
            f'SUMMARY:{_ical_escape(summary)}',
            'TRANSP:OPAQUE',
            'END:VEVENT',
        ]

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------
    def action_sync_now(self):
        """Pull the remote calendar and reconcile our blocks against it."""
        for channel in self.filtered(lambda c: c.direction == 'import'):
            channel._sync_import()
        return True

    def _sync_import(self):
        self.ensure_one()
        try:
            payload = self._fetch(self.source_url)
        except Exception as exc:  # noqa: BLE001 - reported, not swallowed
            self.write({
                'last_sync': fields.Datetime.now(),
                'last_sync_message': self.env._(
                    "Could not read the calendar: %(error)s", error=str(exc)[:180],
                ),
            })
            _logger.warning(
                "iCal import failed for channel %s: %s", self.display_name, exc,
            )
            return False

        periods = self._parse_events(payload)
        created, removed = self._apply_periods(periods)
        self.write({
            'last_sync': fields.Datetime.now(),
            'last_sync_message': self.env._(
                "%(found)s booked period(s); %(created)s block(s) added, "
                "%(removed)s released.",
                found=len(periods), created=created, removed=removed,
            ),
        })
        return True

    def _fetch(self, url):
        """Read a remote calendar, bounded in time and size.

        Both bounds matter: this runs on a schedule against a URL somebody else
        controls, and neither a hanging connection nor a huge response should be
        able to take the server with it.
        """
        if not url or not url.lower().startswith(('http://', 'https://')):
            raise UserError(self.env._(
                "A calendar URL must be http or https."
            ))
        request = Request(url, headers={'User-Agent': 'Odoo-Hotel-iCal/1.0'})
        with urlopen(request, timeout=ICAL_TIMEOUT) as response:  # noqa: S310
            raw = response.read(MAX_ICAL_BYTES + 1)
        if len(raw) > MAX_ICAL_BYTES:
            raise UserError(self.env._(
                "That calendar is larger than %(mb)s MB and was not read.",
                mb=MAX_ICAL_BYTES // (1024 * 1024),
            ))
        return raw.decode('utf-8', 'replace')

    @staticmethod
    def _unfold(text):
        """Undo RFC 5545 line folding before parsing."""
        return re.sub(r'\r?\n[ \t]', '', text)

    def _parse_events(self, payload):
        """``[(date_from, date_to_inclusive, uid), ...]`` from an iCal body.

        A deliberately small parser. Only VEVENT with all-day DTSTART/DTEND is
        of interest, because that is what an availability calendar contains;
        anything richer is ignored rather than half-understood.
        """
        periods = []
        for block in re.findall(
            r'BEGIN:VEVENT(.*?)END:VEVENT', self._unfold(payload), re.S | re.I,
        ):
            start = self._read_date(block, 'DTSTART')
            end = self._read_date(block, 'DTEND')
            if not start:
                continue
            if not end:
                end = start + timedelta(days=1)
            if end <= start:
                continue
            uid_match = re.search(r'^UID:(.*)$', block, re.M | re.I)
            uid = (uid_match.group(1).strip() if uid_match else '')[:120]
            # iCal DTEND is exclusive; our blocks are inclusive of the last day.
            periods.append((start, end - timedelta(days=1), uid))
        return periods

    @staticmethod
    def _read_date(block, prop):
        match = re.search(
            rf'^{prop}[^:]*:(\d{{8}})', block, re.M | re.I,
        )
        if match:
            return datetime.strptime(match.group(1), '%Y%m%d').date()
        # Some feeds send a full timestamp even for whole days.
        match = re.search(
            rf'^{prop}[^:]*:(\d{{8}})T\d{{6}}', block, re.M | re.I,
        )
        if match:
            return datetime.strptime(match.group(1), '%Y%m%d').date()
        return None

    def _apply_periods(self, periods):
        """Reconcile imported periods with the blocks we created before.

        Blocks are keyed by the remote UID so a calendar that shifts a
        reservation updates the existing block instead of stacking a second one,
        and a cancelled reservation releases its block. Blocks created by staff
        are never touched.
        """
        self.ensure_one()
        Block = self.env['hotel.room.block'].sudo()
        today = fields.Date.context_today(self)

        existing = Block.search([('ical_channel_id', '=', self.id)])
        by_uid = {b.ical_uid: b for b in existing if b.ical_uid}

        created = 0
        seen = set()
        for date_from, date_to, uid in periods:
            if date_to < today:
                continue  # history is not worth blocking
            key = uid or f'{date_from}:{date_to}'
            seen.add(key)
            block = by_uid.get(key)
            if block:
                if (block.date_from, block.date_to) != (date_from, date_to):
                    block.write({'date_from': date_from, 'date_to': date_to})
                continue
            Block.create({
                'room_id': self.room_id.id,
                'date_from': date_from,
                'date_to': date_to,
                'reason': 'other',
                'state': 'active',
                'note': self.env._(
                    "Booked on %(channel)s (imported).", channel=self.name,
                ),
                'ical_channel_id': self.id,
                'ical_uid': key,
            })
            created += 1

        # Anything we imported before and the channel no longer lists has been
        # cancelled at their end, so release it.
        stale = existing.filtered(
            lambda b: b.ical_uid and b.ical_uid not in seen and b.date_to >= today
        )
        removed = len(stale)
        if stale:
            stale.action_release()
            stale.unlink()
        return created, removed

    # ------------------------------------------------------------------
    # Cron
    # ------------------------------------------------------------------
    @api.model
    def _cron_sync_channels(self):
        """Poll every import channel. One bad feed must not stop the rest."""
        for channel in self.search([('direction', '=', 'import')]):
            try:
                channel._sync_import()
                self.env.cr.commit()
            except Exception:  # noqa: BLE001
                self.env.cr.rollback()
                _logger.exception(
                    "iCal sync crashed for channel %s", channel.display_name,
                )
        return True
