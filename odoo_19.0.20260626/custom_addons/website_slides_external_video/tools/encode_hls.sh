#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# encode_hls.sh
#
# One-shot multi-bitrate HLS encoder for the eLearning External Video module.
#
# Usage:
#   ./encode_hls.sh INPUT.mp4 [OUTPUT_DIR]
#
# Example:
#   ./encode_hls.sh lecture1.mp4 ./hls/lecture1
#
# Produces inside OUTPUT_DIR:
#   master.m3u8               <- give this URL to Odoo
#   v0/index.m3u8 + *.ts      <- 360p  ~  800 kbps
#   v1/index.m3u8 + *.ts      <- 720p  ~ 2500 kbps
#   v2/index.m3u8 + *.ts      <- 1080p ~ 5000 kbps
#
# Requirements: ffmpeg (with libx264 + aac) on PATH.
# ---------------------------------------------------------------------------
set -euo pipefail

INPUT="${1:-}"
OUT="${2:-}"

if [[ -z "${INPUT}" ]]; then
    echo "Usage: $0 INPUT.mp4 [OUTPUT_DIR]" >&2
    exit 1
fi
if [[ ! -f "${INPUT}" ]]; then
    echo "Input file not found: ${INPUT}" >&2
    exit 1
fi
if ! command -v ffmpeg >/dev/null 2>&1; then
    echo "ffmpeg is not installed. Install with: sudo apt install ffmpeg" >&2
    exit 1
fi

if [[ -z "${OUT}" ]]; then
    OUT="./hls/$(basename "${INPUT%.*}")"
fi
mkdir -p "${OUT}"

echo ">> Encoding ${INPUT} -> ${OUT}"

ffmpeg -y -i "${INPUT}" \
    -filter_complex "\
        [0:v]split=3[v1][v2][v3]; \
        [v1]scale=w=640:h=360:force_original_aspect_ratio=decrease,pad=640:360:(ow-iw)/2:(oh-ih)/2[v1out]; \
        [v2]scale=w=1280:h=720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2[v2out]; \
        [v3]scale=w=1920:h=1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2[v3out]" \
    -map "[v1out]" -c:v:0 libx264 -preset veryfast -crf 22 -b:v:0 800k  -maxrate:v:0 856k  -bufsize:v:0 1200k \
    -map "[v2out]" -c:v:1 libx264 -preset veryfast -crf 22 -b:v:1 2500k -maxrate:v:1 2675k -bufsize:v:1 3750k \
    -map "[v3out]" -c:v:2 libx264 -preset veryfast -crf 22 -b:v:2 5000k -maxrate:v:2 5350k -bufsize:v:2 7500k \
    -map a:0 -c:a:0 aac -b:a:0 96k  -ac 2 \
    -map a:0 -c:a:1 aac -b:a:1 128k -ac 2 \
    -map a:0 -c:a:2 aac -b:a:2 192k -ac 2 \
    -g 48 -keyint_min 48 -sc_threshold 0 \
    -f hls \
    -hls_time 6 \
    -hls_playlist_type vod \
    -hls_segment_filename "${OUT}/v%v/segment_%03d.ts" \
    -master_pl_name master.m3u8 \
    -var_stream_map "v:0,a:0 v:1,a:1 v:2,a:2" \
    "${OUT}/v%v/index.m3u8"

echo ""
echo "Done. Upload the entire folder to your file server, e.g.:"
echo "  ${OUT}/  ->  https://your-server/videos/$(basename "${OUT}")/"
echo ""
echo "Then in Odoo, paste this URL into 'External Video URL':"
echo "  https://your-server/videos/$(basename "${OUT}")/master.m3u8"
echo ""
echo "Make sure the server sends:"
echo "  Access-Control-Allow-Origin: <your-odoo-domain>"
echo "  Content-Type: application/vnd.apple.mpegurl  (for .m3u8)"
echo "  Content-Type: video/mp2t                     (for .ts)"
