# Grandstream GXP1620 (192.168.0.132): settings backup

Taken on 2026-09-27, before switching Account 1 to STUN to fix calls with
no audio in either direction.

## What was changed

| Setting (web UI) | P-value | Before | After |
|---|---|---|---|
| Account 1 → Network Settings → NAT Traversal | P52 | `2` (Keep-Alive) | `1` (STUN) |
| Settings → General Settings → STUN Server | P76 | *(empty)* | `stun.l.google.com:19302` |

Unchanged, for reference:

| Setting | P-value | Value |
|---|---|---|
| Use NAT IP | P101 | *(empty)* |
| Symmetric RTP | P291 | `1` (Yes) |
| Local RTP Port | P39 | `5004` |
| Use Random Port | P78 | `0` (No) |
| SIP Transport | P130 | `0` (UDP) |
| SIP Server | P47 | `202.40.176.2` |
| Outbound Proxy | P48 | `202.40.176.2` |

History: before this, another session changed NAT Traversal from No to
Keep-Alive and Symmetric RTP from No to Yes. To go back to that original
state, set P52=0 and P291=0 as well.

## Restore

In the web UI (http://192.168.0.132, log in as admin), set:
- Account 1 → Network Settings → NAT Traversal: **Keep-Alive**
- Settings → General Settings → STUN Server: empty

Then click Save and Apply.

Or use the API (replace `PASSWORD` with the phone's admin password):

```sh
curl -s -c /tmp/gs.cookie -d "username=admin&password=PASSWORD" http://192.168.0.132/cgi-bin/dologin
# copy "sid" from the answer:
curl -s -b /tmp/gs.cookie -d "P52=2&P76=&sid=SID" http://192.168.0.132/cgi-bin/api.values.post
```
