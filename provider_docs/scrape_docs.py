"""Mirror AI provider documentation as Markdown files using Scrapling.

Each provider publishes an llms.txt index of every documentation page. Pages
that have a Markdown twin (".md" / ".md.txt") are saved as-is; HTML-only pages
are converted to Markdown by Scrapling. Re-running skips files already saved.

Usage: .venv/bin/python scrape_docs.py [provider ...]
"""
import asyncio
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

from scrapling.fetchers import AsyncFetcher
from scrapling.core.shell import Convertor

ROOT = Path(__file__).parent
SOURCES = {
    'vapi': ['https://docs.vapi.ai/llms.txt'],
    'elevenlabs': ['https://elevenlabs.io/docs/llms.txt'],
    'groq': ['https://console.groq.com/llms.txt'],
    'gemini': ['https://ai.google.dev/gemini-api/docs/llms.txt'],
    'aistudio': ['https://aistudio.google.com/docs/llms.txt'],
}
ALLOWED_HOSTS = {'docs.vapi.ai', 'elevenlabs.io', 'console.groq.com', 'ai.google.dev', 'aistudio.google.com'}
CONCURRENCY = int(__import__("os").environ.get("SCRAPE_CONCURRENCY", "8"))
LINK = re.compile(r'\[([^\]]*)\]\((https?://[^)\s]+)\)')


def target_path(provider, url):
    parts = urlsplit(url)
    path = re.sub(r'\.(md\.txt|md|txt)$', '', parts.path.strip('/')) or 'index'
    path = re.sub(r'[^A-Za-z0-9/_.-]', '_', path)
    return ROOT / provider / f'{path}.md'


def _body(page):
    return page.body.decode('utf-8', 'replace') if isinstance(page.body, bytes) else str(page.body)


async def fetch_text(url, as_markdown):
    if as_markdown:
        # Most doc sites also serve "<page>.md"; prefer it over converting HTML.
        twin = await AsyncFetcher.get(url.rstrip('/') + '.md', timeout=40, stealthy_headers=True,
                                      follow_redirects=True)
        text = _body(twin) if twin.status == 200 else ''
        if text.strip() and not text.lstrip().lower().startswith(('<!doctype', '<html')):
            return text
    page = await AsyncFetcher.get(url, timeout=40, stealthy_headers=True, follow_redirects=True)
    if page.status != 200:
        raise RuntimeError(f'HTTP {page.status}')
    if as_markdown:
        # HTML page: keep only the article, not the site navigation.
        for selector in ('article', 'main'):
            text = ''.join(Convertor._extract_content(page, extraction_type='markdown', css_selector=selector))
            if len(text.strip()) > 200:
                return text
        return ''.join(Convertor._extract_content(page, extraction_type='markdown', main_content_only=True))
    return _body(page)


async def scrape(provider):
    out_dir = ROOT / provider
    out_dir.mkdir(parents=True, exist_ok=True)
    pages, seen = [], set()
    for index_url in SOURCES[provider]:
        index = await fetch_text(index_url, as_markdown=False)
        (out_dir / '_llms.txt').write_text(index, encoding='utf-8')
        for title, url in LINK.findall(index):
            url = url.split('#', 1)[0]
            if urlsplit(url).hostname not in ALLOWED_HOSTS or url in seen:
                continue
            seen.add(url)
            pages.append((title.strip(), url))
    gate = asyncio.Semaphore(CONCURRENCY)
    results = []

    async def one(title, url):
        path = target_path(provider, url)
        if path.exists() and path.stat().st_size > 0:
            results.append((title, url, path, 'cached'))
            return
        markdown_twin = url.endswith(('.md', '.md.txt', '.txt'))
        async with gate:
            for attempt in range(3):
                try:
                    try:
                        text = await fetch_text(url, as_markdown=not markdown_twin)
                    except RuntimeError:
                        if not markdown_twin:
                            raise
                        # The Markdown twin is down (some AI Studio pages, whose HTML is a
                        # JavaScript shell): use the same page on ai.google.dev instead.
                        twin = re.sub(r'^https://aistudio\.google\.com/docs/(.*)\.md$',
                                      r'https://ai.google.dev/gemini-api/docs/\1.md.txt', url)
                        if twin == url:
                            raise
                        text = await fetch_text(twin, as_markdown=False)
                    if not text.strip():
                        raise RuntimeError('empty page')
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(f'<!-- source: {url} -->\n\n{text.strip()}\n', encoding='utf-8')
                    results.append((title, url, path, 'ok'))
                    return
                except Exception as error:  # noqa: BLE001 - report and keep going
                    if attempt == 2:
                        results.append((title, url, path, f'failed: {error}'))
                    else:
                        await asyncio.sleep(2 * (attempt + 1))
    started = time.time()
    await asyncio.gather(*(one(title, url) for title, url in pages))
    results.sort(key=lambda row: str(row[2]))
    lines = [f'# {provider} documentation mirror', '',
             f'{len(results)} pages from {", ".join(SOURCES[provider])}; '
             f'saved {time.strftime("%Y-%m-%d")}.', '',
             '| Page | File | Status |', '| --- | --- | --- |']
    for title, url, path, status in results:
        lines.append(f'| [{title or url}]({url}) | {path.relative_to(out_dir)} | {status} |')
    (out_dir / 'INDEX.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    ok = sum(1 for row in results if row[3] in ('ok', 'cached'))
    failed = [row for row in results if row[3].startswith('failed')]
    print(f'{provider}: {ok}/{len(results)} pages saved in {time.time() - started:.0f}s; {len(failed)} failed')
    for title, url, _path, status in failed[:10]:
        print('   ', url, status)


async def main(names):
    for name in names or SOURCES:
        await scrape(name)


if __name__ == '__main__':
    asyncio.run(main(sys.argv[1:]))
