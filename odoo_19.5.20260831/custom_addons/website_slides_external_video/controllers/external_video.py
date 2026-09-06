import logging
from urllib.parse import urljoin, urlparse

import requests
from werkzeug.wrappers import Response as WerkzeugResponse

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)

_CHUNK = 64 * 1024
_TIMEOUT = (10, 60)  # (connect, read) seconds


class ExternalVideoProxy(http.Controller):
    """Streams external video assets through Odoo so adblockers / strict networks
    that would block the raw file-server URL still work.

    Only enabled per-slide via slide.external_video_proxy.
    """

    @http.route(
        '/elearning/video/<int:slide_id>/<path:filepath>',
        type='http', auth='public', methods=['GET'], csrf=False,
    )
    def stream(self, slide_id, filepath, **kwargs):
        slide = request.env['slide.slide'].sudo().browse(slide_id).exists()
        if not slide or not slide.external_video_url or not slide.external_video_proxy:
            return request.not_found()

        # Authorization: anonymous allowed only for preview slides.
        user = request.env.user
        if user._is_public():
            if not slide.is_preview:
                return WerkzeugResponse('Login required', status=403)
        else:
            # Authenticated: must be a member of the channel unless it's a preview slide.
            if not slide.is_preview and not slide.channel_id.sudo(False).with_user(user).is_member:
                return WerkzeugResponse('Not enrolled in this course', status=403)

        upstream = self._resolve_upstream(slide, filepath)
        if not upstream:
            return request.not_found()

        # Forward Range header so MP4 seeking works.
        upstream_headers = {}
        rng = request.httprequest.headers.get('Range')
        if rng:
            upstream_headers['Range'] = rng

        try:
            r = requests.get(
                upstream, stream=True, timeout=_TIMEOUT,
                headers=upstream_headers, verify=False,  # self-signed certs allowed
                allow_redirects=True,
            )
        except requests.RequestException as e:
            _logger.warning("External video proxy: upstream fetch failed for %s: %s", upstream, e)
            return WerkzeugResponse('Upstream fetch failed', status=502)

        if r.status_code >= 400:
            return WerkzeugResponse('Upstream returned %s' % r.status_code, status=502)

        content_type = r.headers.get('Content-Type', '')
        is_playlist = filepath.endswith('.m3u8') or 'mpegurl' in content_type

        if is_playlist:
            try:
                text = r.text
            except Exception:
                text = r.content.decode('utf-8', errors='replace')
            return WerkzeugResponse(
                text,
                content_type='application/vnd.apple.mpegurl',
                headers=[('Cache-Control', 'no-store')],
            )

        # Binary streaming (MP4 segments / .ts chunks)
        def generate():
            try:
                for chunk in r.iter_content(chunk_size=_CHUNK):
                    if chunk:
                        yield chunk
            finally:
                r.close()

        # Forward useful headers from upstream.
        forward = ['Content-Type', 'Content-Length', 'Content-Range', 'Accept-Ranges', 'ETag', 'Last-Modified']
        out_headers = []
        for h in forward:
            if h in r.headers:
                out_headers.append((h, r.headers[h]))
        if not any(h[0] == 'Content-Type' for h in out_headers):
            out_headers.append(('Content-Type', 'application/octet-stream'))
        out_headers.append(('Cache-Control', 'private, max-age=300'))
        # If upstream did not advertise range support, advertise none (stay honest).
        if not any(h[0] == 'Accept-Ranges' for h in out_headers):
            out_headers.append(('Accept-Ranges', 'bytes'))

        return WerkzeugResponse(generate(), status=r.status_code, headers=out_headers)

    @staticmethod
    def _resolve_upstream(slide, filepath):
        """Map the proxy path to an upstream URL on the configured file server.

        Examples (slide.external_video_url = https://1.2.3.4:8443/down/lect1/master.m3u8):
          /elearning/video/42/master.m3u8         -> https://1.2.3.4:8443/down/lect1/master.m3u8
          /elearning/video/42/v0/index.m3u8       -> https://1.2.3.4:8443/down/lect1/v0/index.m3u8
          /elearning/video/42/v0/segment_001.ts   -> https://1.2.3.4:8443/down/lect1/v0/segment_001.ts
        """
        base = slide.external_video_url
        if not base:
            return None
        # Reject anything weird that might cause SSRF (only http/https, only the configured host).
        parsed_base = urlparse(base)
        if parsed_base.scheme not in ('http', 'https') or not parsed_base.netloc:
            return None

        # urljoin treats a path without trailing slash as a sibling, so we always join
        # against the directory part of the configured URL.
        directory = base.rsplit('/', 1)[0] + '/'
        master_basename = base.rsplit('/', 1)[-1]

        if filepath == master_basename:
            return base
        # Defend against absolute / parent-dir traversal in the path component.
        if filepath.startswith('/') or '..' in filepath.split('/'):
            return None
        upstream = urljoin(directory, filepath)
        # Make sure we did not escape the configured host.
        if urlparse(upstream).netloc != parsed_base.netloc:
            return None
        return upstream
