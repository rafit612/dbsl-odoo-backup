# AI provider documentation mirror

Offline Markdown copies of the official documentation for every AI provider the
`dotbd_voip` module talks to, saved 2026-10-03 with Scrapling 0.4.15.

| Folder | Source index | Pages |
| --- | --- | --- |
| `elevenlabs/` | https://elevenlabs.io/docs/llms.txt | 1,358 |
| `vapi/` | https://docs.vapi.ai/llms.txt | 441 |
| `gemini/` | https://ai.google.dev/gemini-api/docs/llms.txt | 211 |
| `aistudio/` | https://aistudio.google.com/docs/llms.txt | 171 |
| `groq/` | https://console.groq.com/llms.txt | 133 |

Each folder has an `INDEX.md` (page title, source URL, local file, status) and
the provider's original `_llms.txt`. Every page starts with a
`<!-- source: URL -->` line.

Findings from reading these docs against the module are in `FINDINGS.md`.

## Refresh

```
.venv/bin/python scrape_docs.py                # all providers
.venv/bin/python scrape_docs.py groq vapi      # some providers
SCRAPE_CONCURRENCY=2 .venv/bin/python scrape_docs.py aistudio   # gentler
```

Saved pages are skipped, so delete a folder to download it again. The scraper
prefers each page's Markdown twin (`.md` / `.md.txt`), converts HTML with
Scrapling only when no twin exists, and takes AI Studio model pages from
ai.google.dev when the AI Studio Markdown is unavailable.

Not mirrored: Odoo 20 (its source code under `odoo_20.0.20260920/` is the
reference) and Asterisk (docs.asterisk.org has no page index).
