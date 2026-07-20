"""Credential storage backed by the Windows Credential Manager via ``keyring``.

Same public API as the Linux libsecret version, so client.py works unchanged.
"""
import keyring

from .constants import APP_ID


def store_secret(login: str, secret: str):
    if not login:
        raise ValueError("Login is required before storing a secret.")
    keyring.set_password(APP_ID, login, secret)


def lookup_secret(login: str):
    if not login:
        return None
    try:
        return keyring.get_password(APP_ID, login)
    except Exception:
        return None


def clear_secret(login: str):
    if not login:
        return
    try:
        keyring.delete_password(APP_ID, login)
    except Exception:
        pass
