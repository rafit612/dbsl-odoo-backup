# -*- coding: utf-8 -*-
import logging

from odoo import models

_logger = logging.getLogger(__name__)


class HotelNotificationMixin(models.AbstractModel):
    """Shared email/SMS sending for every hotel document that notifies a
    guest: a room booking, a spa appointment, an activity ticket, a
    transport request.

    One method instead of six near-identical copies, because the shape is
    always the same: check the property's master switch for the channel,
    check the property's switch for this specific event, render the
    matching template, send it, and never let a notification failure (bad
    SMS credentials, no email configured, a deleted template) break the
    business transaction it was attached to -- a booking must stay
    confirmed even if the confirmation text never went out.

    ``event`` names the pair of templates to use: ``dotbd_hotel_management.
    mail_template_hotel_<event>`` and ``..sms_template_hotel_<event>``, and
    the pair of switches on hotel.property: ``notify_<event>_email`` /
    ``notify_<event>_sms``. See data/hotel_notification_templates.xml and
    hotel.property's notification fields for the fixed list of events.
    """

    _name = 'hotel.notification.mixin'
    _description = 'Hotel Notification Sending'

    def _hotel_send_notification(self, event, property_id,
                                  email_to=None, mobile_to=None):
        self.ensure_one()
        if not property_id:
            return
        if email_to and property_id.notify_email_enabled \
                and property_id[f'notify_{event}_email']:
            self._hotel_send_notification_email(event, email_to)
        if mobile_to and property_id.notify_sms_enabled \
                and property_id[f'notify_{event}_sms']:
            self._hotel_send_notification_sms(event, mobile_to)

    def _hotel_send_notification_email(self, event, email_to):
        self.ensure_one()
        template = self.env.ref(
            f'dotbd_hotel_management.mail_template_hotel_{event}',
            raise_if_not_found=False,
        )
        if not template:
            return
        try:
            template.send_mail(
                self.id, force_send=True,
                email_values={'email_to': email_to},
            )
        except Exception:
            _logger.exception(
                "Could not send the %s email for %s to %s",
                event, self.display_name, email_to,
            )

    def _hotel_send_notification_sms(self, event, mobile_to):
        self.ensure_one()
        template = self.env.ref(
            f'dotbd_hotel_management.sms_template_hotel_{event}',
            raise_if_not_found=False,
        )
        if not template:
            return
        try:
            self._message_sms_with_template(
                template=template, sms_numbers=[mobile_to],
            )
        except Exception:
            _logger.exception(
                "Could not send the %s SMS for %s to %s",
                event, self.display_name, mobile_to,
            )
