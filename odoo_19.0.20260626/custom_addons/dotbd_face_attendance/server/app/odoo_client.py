"""Thin REST client to push events into the Odoo module (API-key auth, retry via queue).

Endpoints live under /face_attendance/api/* in the Odoo module (Phase 2). Until that module
exists, posts simply fail and stay queued — the server keeps running and retries.
"""
from __future__ import annotations

import logging

import requests

log = logging.getLogger("odoo")


class OdooClient:
    def __init__(self, odoo_cfg):
        self.cfg = odoo_cfg
        self._session = requests.Session()

    def _url(self, path: str) -> str:
        return f"{self.cfg.base_url.rstrip('/')}/face_attendance/api/{path.lstrip('/')}"

    def post(self, path: str, payload: dict) -> int:
        """POST and return the HTTP status code. 0 means a transport failure (Odoo
        unreachable), which is retryable; any real HTTP status means Odoo answered."""
        headers = {"X-Face-Api-Key": self.cfg.api_key, "Content-Type": "application/json"}
        try:
            resp = self._session.post(
                self._url(path), json=payload, headers=headers, timeout=self.cfg.request_timeout
            )
            if resp.status_code != 200:
                log.debug("odoo POST %s -> HTTP %s", path, resp.status_code)
            return resp.status_code
        except requests.RequestException as exc:
            log.debug("odoo POST %s failed: %s", path, exc)
            return 0

    def heartbeat(self, payload: dict) -> bool:
        return self.post("heartbeat", payload) == 200

    def get_cameras(self) -> list | None:
        """Pull the dynamic camera list from Odoo. None if unreachable."""
        headers = {"X-Face-Api-Key": self.cfg.api_key}
        try:
            resp = self._session.get(
                self._url("cameras"), headers=headers, timeout=self.cfg.request_timeout
            )
            if resp.status_code != 200:
                return None
            return resp.json().get("cameras", [])
        except (requests.RequestException, ValueError) as exc:
            log.debug("cameras fetch failed: %s", exc)
            return None

    def get_settings(self) -> dict | None:
        """Pull feature settings (recording, detection toggles) configured in Odoo."""
        headers = {"X-Face-Api-Key": self.cfg.api_key}
        try:
            resp = self._session.get(
                self._url("settings"), headers=headers, timeout=self.cfg.request_timeout
            )
            if resp.status_code != 200:
                return None
            return resp.json().get("settings", {})
        except (requests.RequestException, ValueError) as exc:
            log.debug("settings fetch failed: %s", exc)
            return None

    def get_gallery(self) -> dict | None:
        """Pull enrolled identities + reference images. None if Odoo is unreachable."""
        headers = {"X-Face-Api-Key": self.cfg.api_key}
        try:
            resp = self._session.get(
                self._url("gallery"), headers=headers, timeout=self.cfg.request_timeout
            )
            return resp.json() if resp.status_code == 200 else None
        except (requests.RequestException, ValueError) as exc:
            log.debug("gallery fetch failed: %s", exc)
            return None

    def flush_queue(self, queue, batch: int = 50, max_attempts: int = 5) -> int:
        """Try to send queued events. Returns number sent this pass.

        A transport failure (status 0) means Odoo is down → stop and retry the whole queue
        later. But an HTTP rejection (e.g. 422 from a stale/duplicate event) means Odoo IS up
        and this specific event is bad — we must NOT let it block everything behind it, so we
        skip past it and, after `max_attempts` rejections, quarantine it (mark_dead)."""
        sent = 0
        for event_id, kind, payload, attempts in queue.pending(limit=batch):
            status = self.post(f"event/{kind}", payload)
            if status == 200:
                queue.mark_sent(event_id)
                sent += 1
            elif status == 0:
                queue.mark_attempt(event_id)
                break  # Odoo unreachable — stop this pass, retry later
            else:
                # Odoo answered with an error for THIS event — poison. Keep draining the rest.
                queue.mark_attempt(event_id)
                if attempts + 1 >= max_attempts:
                    queue.mark_dead(event_id)
                    log.warning("odoo rejected %s event %s (HTTP %s) %d times — quarantined",
                                kind, event_id, status, attempts + 1)
        return sent
