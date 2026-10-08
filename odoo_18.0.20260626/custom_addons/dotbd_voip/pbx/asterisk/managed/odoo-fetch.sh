#!/bin/sh
# Prints the Asterisk configuration Odoo generates (pjsip or extensions).
# Called by Asterisk through "#exec" in pjsip.conf / extensions.conf.
# The link comes from Odoo: Phone > Configuration > PBX Providers > Asterisk
# Link > Configuration Link. Put it on the single line of odoo-link.conf.
# If Odoo cannot be reached, the last good copy is used, so a reload while
# Odoo restarts does not wipe the extensions.
umask 077
DIR=$(dirname "$0")
KIND=$1
LINK=$(head -n1 "$DIR/odoo-link.conf" 2>/dev/null)
CACHE="$DIR/odoo-$KIND.cache"
URL=$(printf '%s' "$LINK" | sed "s#/pjsip?#/$KIND?#")
if [ -n "$LINK" ] && curl -sf --max-time 5 "$URL" -o "$CACHE.new"; then
  mv "$CACHE.new" "$CACHE"
fi
rm -f "$CACHE.new"
if [ -f "$CACHE" ]; then
  chmod 600 "$CACHE"
fi
if [ "$KIND" = "extensions" ] && [ -f "$CACHE" ]; then
  AST_CONF=${ASTERISK_CONF:-"$DIR/asterisk.conf"}
  AST_DATA=$(sed -n 's/^[[:space:]]*astdatadir[[:space:]]*=>[[:space:]]*//p' "$AST_CONF" 2>/dev/null | head -n1)
  AST_DATA=${AST_DATA:-/var/lib/asterisk}
  mkdir -p "$AST_DATA/sounds/dotbd_voip" "$AST_DATA/moh"
  convert_wav() {
    source_file=$1
    output_file=$2
    if command -v ffmpeg >/dev/null 2>&1; then
      ffmpeg -nostdin -hide_banner -loglevel error -y -i "$source_file" \
        -ac 1 -ar 8000 -c:a pcm_s16le -f wav "$output_file" </dev/null
    elif command -v sox >/dev/null 2>&1; then
      sox "$source_file" -c 1 -r 8000 -b 16 -t wav "$output_file"
    else
      echo "Neither ffmpeg nor sox is installed; cannot prepare Asterisk WAV audio." >&2
      return 1
    fi
  }
  while IFS='|' read -r marker audio_id audio_slot audio_url; do
    case "$marker" in
      '; DOTBD-AUDIO') ;;
      *) continue ;;
    esac
    case "$audio_id" in ''|*[!0-9]*) continue ;; esac
    [ -n "$audio_url" ] || continue
    SOURCE="$AST_DATA/sounds/dotbd_voip/.prompt-$audio_id.source.new"
    TEMP="$AST_DATA/sounds/dotbd_voip/.prompt-$audio_id.wav.new"
    if curl -sf --max-time 20 "$audio_url" -o "$SOURCE" \
      && convert_wav "$SOURCE" "$TEMP"; then
      if [ "$audio_slot" = "hold" ]; then
        mv "$TEMP" "$AST_DATA/moh/odoo-hold.wav"
      else
        mv "$TEMP" "$AST_DATA/sounds/dotbd_voip/prompt_$audio_id.wav"
      fi
    else
      rm -f "$SOURCE" "$TEMP"
    fi
    rm -f "$SOURCE"
  done <<EOF_AUDIO
$(sed -n 's/^; DOTBD-AUDIO|/; DOTBD-AUDIO|/p' "$CACHE")
EOF_AUDIO
  while IFS='|' read -r marker outbound_id outbound_url; do
    case "$marker" in
      '; DOTBD-OUTBOUND') ;;
      *) continue ;;
    esac
    case "$outbound_id" in ''|*[!0-9]*) continue ;; esac
    [ -n "$outbound_url" ] || continue
    SOURCE="$AST_DATA/sounds/dotbd_voip/.outbound-$outbound_id.source.new"
    TEMP="$AST_DATA/sounds/dotbd_voip/.outbound-$outbound_id.wav.new"
    if curl -sf --max-time 30 "$outbound_url" -o "$SOURCE" \
      && convert_wav "$SOURCE" "$TEMP"; then
      mv "$TEMP" "$AST_DATA/sounds/dotbd_voip/outbound_$outbound_id.wav"
    else
      rm -f "$SOURCE" "$TEMP"
    fi
    rm -f "$SOURCE"
  done <<EOF_OUTBOUND
$(sed -n 's/^; DOTBD-OUTBOUND|/; DOTBD-OUTBOUND|/p' "$CACHE")
EOF_OUTBOUND
  # Remove cached prompt audio no longer referenced by the latest Odoo
  # dialplan. Otherwise an archived/deleted greeting leaves a stale WAV behind
  # on the PBX, even though the current dialplan should never play it.
  ACTIVE_AUDIO_IDS='|'
  while IFS='|' read -r marker audio_id _audio_slot _audio_url; do
    [ "$marker" = '; DOTBD-AUDIO' ] || continue
    case "$audio_id" in ''|*[!0-9]*) continue ;; esac
    ACTIVE_AUDIO_IDS="${ACTIVE_AUDIO_IDS}${audio_id}|"
  done <<EOF_ACTIVE_AUDIO
$(sed -n 's/^; DOTBD-AUDIO|/; DOTBD-AUDIO|/p' "$CACHE")
EOF_ACTIVE_AUDIO
  for CACHED_AUDIO in "$AST_DATA/sounds/dotbd_voip"/prompt_*.wav; do
    [ -f "$CACHED_AUDIO" ] || continue
    CACHED_ID=${CACHED_AUDIO##*/prompt_}
    CACHED_ID=${CACHED_ID%.wav}
    case "$ACTIVE_AUDIO_IDS" in
      *"|$CACHED_ID|"*) ;;
      *) rm -f -- "$CACHED_AUDIO" ;;
    esac
  done
fi
# Odoo asks for the AI phone agent: start odoo-ai-agent.py (next to this
# script) unless it already listens on its port.
AI_PORT=$(sed -n 's/^; DOTBD-AI-AGENT|\([0-9][0-9]*\)$/\1/p' "$CACHE" 2>/dev/null | head -n1)
if [ "$KIND" = "extensions" ] && [ -n "$AI_PORT" ] && [ -f "$DIR/odoo-ai-agent.py" ]; then
  PYTHON=${ODOO_AI_AGENT_PYTHON:-python3}
  if ! "$PYTHON" -c "import socket,sys; socket.create_connection(('127.0.0.1', int(sys.argv[1])), 1)" \
      "$AI_PORT" 2>/dev/null; then
    HOLD_AUDIO=${AST_DATA:-/var/lib/asterisk}/moh/odoo-hold.wav
    nohup "$PYTHON" "$DIR/odoo-ai-agent.py" --port "$AI_PORT" --link "$DIR/odoo-link.conf" \
      --hold-audio "$HOLD_AUDIO" \
      >/dev/null 2>&1 </dev/null &
  fi
fi
cat "$CACHE" 2>/dev/null
