"""Signed-link media storage.

In "link" mode (the default), event photos/clips stay as files on THIS server instead of
being uploaded into Odoo as attachments — Odoo just gets a small, signed download URL. This
matters for Odoo.sh (limited/priced filestore) and low-power on-prem Odoo installs (uploading
multi-MB video through the Odoo worker on every event is wasteful).

The signature is an HMAC of the filename keyed by the same API key already shared between
this server and Odoo (`X-Face-Api-Key`) — no extra secret to manage. It's not a full ACL,
just enough to stop the filename from being guessable; treat it like a share link.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re

_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+$")


def is_safe_filename(name: str | None) -> bool:
    return bool(name) and len(name) < 200 and bool(_SAFE_NAME_RE.match(name)) and ".." not in name


def sign(secret: str, filename: str) -> str:
    return hmac.new(secret.encode(), filename.encode(), hashlib.sha256).hexdigest()[:24]


def verify(secret: str, filename: str, token: str) -> bool:
    if not secret or not token or not is_safe_filename(filename):
        return False
    return hmac.compare_digest(sign(secret, filename), token)


def save_bytes(dirpath: str, filename: str, data: bytes) -> str:
    os.makedirs(dirpath, exist_ok=True)
    with open(os.path.join(dirpath, filename), "wb") as fh:
        fh.write(data)
    return filename
