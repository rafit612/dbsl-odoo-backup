import 'dart:async';

import 'package:audioplayers/audioplayers.dart';
import 'package:video_player/video_player.dart';
import 'package:material_ui/material_ui.dart';
import 'package:intl/intl.dart';

import '../data/chat_files.dart';
import '../data/chat_models.dart';
import '../data/chat_store.dart';
import 'chat_widgets.dart';
import 'poll_card.dart';

/// One message: text, files, reply quote, reactions, time and ticks.
class MessageBubble extends StatelessWidget {
  const MessageBubble({
    super.key,
    required this.message,
    required this.showAuthor,
    required this.allowDownload,
    this.onLongPress,
    this.onReplyTap,
    this.onReactionTap,
  });

  final ChatMessage message;
  final bool showAuthor;
  final bool allowDownload;
  final VoidCallback? onLongPress;
  final VoidCallback? onReplyTap;
  final void Function(ChatReaction reaction)? onReactionTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final m = message;
    final mine = m.mine;
    final bg = mine
        ? theme.colorScheme.primaryContainer
        : theme.colorScheme.surface;
    final fg = mine
        ? theme.colorScheme.onPrimaryContainer
        : theme.colorScheme.onSurface;
    final soft = fg.withValues(alpha: 0.7);
    final radius = BorderRadius.only(
      topLeft: const Radius.circular(20),
      topRight: const Radius.circular(20),
      bottomLeft: Radius.circular(mine ? 20 : 6),
      bottomRight: Radius.circular(mine ? 6 : 20),
    );

    final body = <Widget>[
      if (showAuthor && !mine)
        Padding(
          padding: const EdgeInsets.only(bottom: 2),
          child: Text(
            m.authorName,
            style: TextStyle(
              color: colorFor(m.authorName),
              fontWeight: FontWeight.w700,
              fontSize: 12.5,
            ),
          ),
        ),
      if (m.replyToId != null)
        GestureDetector(
          onTap: onReplyTap,
          child: Container(
            margin: const EdgeInsets.only(bottom: 6),
            padding: const EdgeInsets.fromLTRB(8, 6, 8, 6),
            decoration: BoxDecoration(
              color: fg.withValues(alpha: 0.10),
              borderRadius: BorderRadius.circular(8),
              border: Border(
                left: BorderSide(color: fg.withValues(alpha: 0.6), width: 3),
              ),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  m.replyToAuthor ?? '',
                  style: TextStyle(
                    color: fg,
                    fontWeight: FontWeight.w600,
                    fontSize: 12,
                  ),
                ),
                Text(
                  (m.replyToText ?? '').isEmpty ? 'Attachment' : m.replyToText!,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(color: soft, fontSize: 12.5),
                ),
              ],
            ),
          ),
        ),
      if (m.deleted)
        Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.block_rounded, size: 15, color: soft),
            const SizedBox(width: 6),
            Text(
              'This message was deleted',
              style: TextStyle(color: soft, fontStyle: FontStyle.italic),
            ),
          ],
        )
      else ...[
        for (final a in m.attachments)
          Padding(
            padding: const EdgeInsets.only(bottom: 4),
            child: _AttachmentView(
              attachment: a,
              fg: fg,
              allowDownload: allowDownload,
            ),
          ),
        if (m.poll != null)
          PollCard(message: m, color: fg)
        else if (m.text.isNotEmpty)
          MentionText(message: m, color: fg),
      ],
      const SizedBox(height: 2),
      Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (m.pinned) ...[
            Icon(Icons.push_pin_rounded, size: 12, color: soft),
            const SizedBox(width: 3),
          ],
          Text(
            DateFormat.Hm().format(m.date),
            style: TextStyle(color: soft, fontSize: 11),
          ),
          if (mine) ...[
            const SizedBox(width: 4),
            MessageTicks(state: m.state, size: 15, color: soft),
          ],
        ],
      ),
    ];

    return Align(
      alignment: mine ? Alignment.centerRight : Alignment.centerLeft,
      child: ConstrainedBox(
        constraints: BoxConstraints(
          maxWidth: MediaQuery.of(context).size.width * 0.78,
        ),
        child: Column(
          crossAxisAlignment: mine
              ? CrossAxisAlignment.end
              : CrossAxisAlignment.start,
          children: [
            GestureDetector(
              onLongPress: onLongPress,
              child: Container(
                margin: const EdgeInsets.symmetric(vertical: 4),
                padding: const EdgeInsets.fromLTRB(14, 11, 14, 8),
                decoration: BoxDecoration(
                  color: bg,
                  borderRadius: radius,
                  border: Border.all(
                    color: theme.colorScheme.outlineVariant.withValues(
                      alpha: 0.55,
                    ),
                  ),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    Align(
                      alignment: Alignment.centerLeft,
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: body.sublist(0, body.length - 2),
                      ),
                    ),
                    ...body.sublist(body.length - 2),
                  ],
                ),
              ),
            ),
            if (m.reactions.isNotEmpty)
              Wrap(
                spacing: 4,
                children: [
                  for (final r in m.reactions)
                    GestureDetector(
                      onTap: () => onReactionTap?.call(r),
                      child: Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 7,
                          vertical: 2,
                        ),
                        decoration: BoxDecoration(
                          color: r.mine
                              ? theme.colorScheme.primary.withValues(
                                  alpha: 0.15,
                                )
                              : theme.colorScheme.surfaceContainerHighest,
                          borderRadius: BorderRadius.circular(12),
                          border: Border.all(
                            color: theme.colorScheme.outlineVariant,
                          ),
                        ),
                        child: Text(
                          r.count > 1 ? '${r.emoji} ${r.count}' : r.emoji,
                          style: const TextStyle(fontSize: 13),
                        ),
                      ),
                    ),
                ],
              ),
          ],
        ),
      ),
    );
  }
}

class _AttachmentView extends StatelessWidget {
  const _AttachmentView({
    required this.attachment,
    required this.fg,
    required this.allowDownload,
  });
  final ChatAttachment attachment;
  final Color fg;
  final bool allowDownload;

  @override
  Widget build(BuildContext context) {
    final a = attachment;
    if (a.isImage) {
      return GestureDetector(
        onTap: () => Navigator.push(
          context,
          MaterialPageRoute(
            builder: (_) =>
                ImageViewerPage(attachment: a, allowDownload: allowDownload),
          ),
        ),
        child: ClipRRect(
          borderRadius: BorderRadius.circular(10),
          child: ConstrainedBox(
            constraints: const BoxConstraints(
              maxHeight: 260,
              minWidth: 160,
              minHeight: 120,
            ),
            child: OdooImage(
              path: a.url,
              placeholder: Container(
                height: 160,
                width: 200,
                color: fg.withValues(alpha: 0.08),
                alignment: Alignment.center,
                child: Icon(
                  Icons.image_outlined,
                  color: fg.withValues(alpha: 0.5),
                ),
              ),
            ),
          ),
        ),
      );
    }
    if (a.isAudio) return VoiceNotePlayer(attachment: a, color: fg);
    if (a.isVideo) {
      return GestureDetector(
        onTap: () => Navigator.push(
          context,
          MaterialPageRoute(
            builder: (_) =>
                VideoViewerPage(attachment: a, allowDownload: allowDownload),
          ),
        ),
        child: Container(
          width: 220,
          height: 140,
          decoration: BoxDecoration(
            color: Colors.black87,
            borderRadius: BorderRadius.circular(10),
          ),
          child: Stack(
            alignment: Alignment.center,
            children: [
              const Icon(
                Icons.play_circle_fill_rounded,
                color: Colors.white,
                size: 56,
              ),
              Positioned(
                left: 10,
                right: 10,
                bottom: 8,
                child: Text(
                  a.name,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(color: Colors.white70, fontSize: 12),
                ),
              ),
            ],
          ),
        ),
      );
    }
    final kb = a.size / 1024;
    final size = kb > 1024
        ? '${(kb / 1024).toStringAsFixed(1)} MB'
        : '${kb.toStringAsFixed(0)} KB';
    return InkWell(
      onTap: () async {
        final opened = await ChatFiles.open(a);
        if (!opened && context.mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('This file could not be opened.')),
          );
        }
      },
      child: Container(
        padding: const EdgeInsets.all(10),
        decoration: BoxDecoration(
          color: fg.withValues(alpha: 0.10),
          borderRadius: BorderRadius.circular(10),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.insert_drive_file_rounded, color: fg),
            const SizedBox(width: 8),
            Flexible(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    a.name,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(color: fg, fontWeight: FontWeight.w600),
                  ),
                  Text(
                    size,
                    style: TextStyle(
                      color: fg.withValues(alpha: 0.7),
                      fontSize: 11.5,
                    ),
                  ),
                ],
              ),
            ),
            if (allowDownload) ...[
              const SizedBox(width: 6),
              IconButton(
                visualDensity: VisualDensity.compact,
                tooltip: 'Save',
                icon: Icon(Icons.download_rounded, color: fg),
                onPressed: () async {
                  final saved = await ChatFiles.saveCopy(a);
                  if (context.mounted) {
                    ScaffoldMessenger.of(context).showSnackBar(
                      SnackBar(content: Text(saved ? 'Saved' : 'Not saved')),
                    );
                  }
                },
              ),
            ],
          ],
        ),
      ),
    );
  }
}

/// Full-screen photo with pinch zoom and, when allowed, a save button.
/// A video sent in the chat, played inside the app (downloaded first with
/// the session, like any attachment, so no other app is needed).
class VideoViewerPage extends StatefulWidget {
  const VideoViewerPage({
    super.key,
    required this.attachment,
    required this.allowDownload,
  });
  final ChatAttachment attachment;
  final bool allowDownload;

  @override
  State<VideoViewerPage> createState() => _VideoViewerPageState();
}

class _VideoViewerPageState extends State<VideoViewerPage> {
  VideoPlayerController? _c;
  String? _error;

  @override
  void initState() {
    super.initState();
    _open();
  }

  Future<void> _open() async {
    final file = await ChatFiles.fetch(widget.attachment);
    if (!mounted) return;
    if (file == null) {
      setState(() => _error = 'This video could not be downloaded.');
      return;
    }
    final c = VideoPlayerController.file(file);
    try {
      await c.initialize();
      if (!mounted) {
        await c.dispose();
        return;
      }
      setState(() => _c = c);
      await c.play();
    } catch (_) {
      await c.dispose();
      if (mounted) {
        setState(() => _error = 'This video cannot be played on this phone.');
      }
    }
  }

  @override
  void dispose() {
    _c?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final c = _c;
    return Scaffold(
      backgroundColor: Colors.black,
      appBar: AppBar(
        backgroundColor: Colors.black,
        foregroundColor: Colors.white,
        iconTheme: const IconThemeData(color: Colors.white),
        title: Text(
          widget.attachment.name,
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: const TextStyle(color: Colors.white, fontSize: 16),
        ),
        actions: [
          if (widget.allowDownload)
            IconButton(
              tooltip: 'Save',
              icon: const Icon(Icons.download_rounded),
              onPressed: () async {
                final saved = await ChatFiles.saveCopy(widget.attachment);
                if (context.mounted && saved) {
                  ScaffoldMessenger.of(
                    context,
                  ).showSnackBar(const SnackBar(content: Text('Saved')));
                }
              },
            ),
        ],
      ),
      body: Center(
        child: _error != null
            ? Text(_error!, style: const TextStyle(color: Colors.white70))
            : c == null
            ? const CircularProgressIndicator()
            : Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  AspectRatio(
                    aspectRatio: c.value.aspectRatio,
                    child: VideoPlayer(c),
                  ),
                  VideoProgressIndicator(
                    c,
                    allowScrubbing: true,
                    padding: const EdgeInsets.all(12),
                  ),
                  ValueListenableBuilder(
                    valueListenable: c,
                    builder: (context, v, _) => IconButton(
                      iconSize: 48,
                      color: Colors.white,
                      icon: Icon(
                        v.isPlaying
                            ? Icons.pause_circle_filled_rounded
                            : Icons.play_circle_fill_rounded,
                      ),
                      onPressed: () => v.isPlaying ? c.pause() : c.play(),
                    ),
                  ),
                ],
              ),
      ),
    );
  }
}

class ImageViewerPage extends StatelessWidget {
  const ImageViewerPage({
    super.key,
    required this.attachment,
    required this.allowDownload,
  });
  final ChatAttachment attachment;
  final bool allowDownload;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.black,
      appBar: AppBar(
        backgroundColor: Colors.black,
        foregroundColor: Colors.white,
        title: Text(attachment.name, style: const TextStyle(fontSize: 15)),
        actions: [
          if (allowDownload)
            IconButton(
              tooltip: 'Save',
              icon: const Icon(Icons.download_rounded),
              onPressed: () async {
                final saved = await ChatFiles.saveCopy(attachment);
                if (context.mounted) {
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(content: Text(saved ? 'Saved' : 'Not saved')),
                  );
                }
              },
            ),
        ],
      ),
      body: InteractiveViewer(
        maxScale: 5,
        child: Center(
          child: OdooImage(path: attachment.url, fit: BoxFit.contain),
        ),
      ),
    );
  }
}

/// Play / pause a voice note, with its progress.
class VoiceNotePlayer extends StatefulWidget {
  const VoiceNotePlayer({
    super.key,
    required this.attachment,
    required this.color,
  });
  final ChatAttachment attachment;
  final Color color;

  @override
  State<VoiceNotePlayer> createState() => _VoiceNotePlayerState();
}

class _VoiceNotePlayerState extends State<VoiceNotePlayer> {
  final _player = AudioPlayer();
  final List<StreamSubscription> _subs = [];
  Duration _position = Duration.zero;
  Duration _total = Duration.zero;
  bool _playing = false;
  bool _loading = false;

  @override
  void initState() {
    super.initState();
    _subs
      ..add(
        _player.onPositionChanged.listen((p) => setState(() => _position = p)),
      )
      ..add(_player.onDurationChanged.listen((d) => setState(() => _total = d)))
      ..add(
        _player.onPlayerComplete.listen(
          (_) => setState(() {
            _playing = false;
            _position = Duration.zero;
          }),
        ),
      )
      // A player error arrives on the event stream, not from play(); without
      // a listener it was an unhandled exception and the button stuck.
      ..add(
        _player.eventStream.listen(
          (_) {},
          onError: (Object _) {
            _fail('This voice message could not be played.');
          },
        ),
      );
  }

  @override
  void dispose() {
    for (final s in _subs) {
      s.cancel();
    }
    _player.dispose();
    super.dispose();
  }

  Future<void> _toggle() async {
    if (_playing) {
      await _player.pause();
      setState(() => _playing = false);
      return;
    }
    setState(() => _loading = true);
    final file = await ChatFiles.fetch(widget.attachment);
    if (!mounted) return;
    setState(() => _loading = false);
    if (file == null) {
      _fail('This voice message could not be downloaded.');
      return;
    }
    try {
      // Plain media playback: the loudspeaker (or headphones), with audio
      // focus — not the call's earpiece route.
      await _player.setAudioContext(
        AudioContext(
          android: const AudioContextAndroid(
            usageType: AndroidUsageType.media,
            contentType: AndroidContentType.speech,
            audioFocus: AndroidAudioFocus.gainTransientMayDuck,
          ),
        ),
      );
      await _player.play(DeviceFileSource(file.path));
      if (mounted) setState(() => _playing = true);
    } catch (_) {
      _fail('This voice message could not be played.');
    }
  }

  void _fail(String text) {
    if (!mounted) return;
    setState(() => _playing = false);
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
  }

  String _fmt(Duration d) =>
      '${d.inMinutes}:${(d.inSeconds % 60).toString().padLeft(2, '0')}';

  @override
  Widget build(BuildContext context) {
    final c = widget.color;
    final progress = _total.inMilliseconds == 0
        ? 0.0
        : _position.inMilliseconds / _total.inMilliseconds;
    return SizedBox(
      width: 220,
      child: Row(
        children: [
          IconButton(
            onPressed: _toggle,
            icon: _loading
                ? SizedBox(
                    width: 20,
                    height: 20,
                    child: CircularProgressIndicator(strokeWidth: 2, color: c),
                  )
                : Icon(
                    _playing ? Icons.pause_rounded : Icons.play_arrow_rounded,
                    color: c,
                    size: 30,
                  ),
          ),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                LinearProgressIndicator(
                  value: progress.clamp(0.0, 1.0),
                  backgroundColor: c.withValues(alpha: 0.25),
                  color: c,
                  minHeight: 3,
                ),
                const SizedBox(height: 4),
                Text(
                  _fmt(
                    _playing || _position > Duration.zero ? _position : _total,
                  ),
                  style: TextStyle(
                    color: c.withValues(alpha: 0.75),
                    fontSize: 11,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// A message's text with its "@" mentions picked out: bold, and on a
/// tinted background when it is you (or "@everyone") being mentioned.
class MentionText extends StatelessWidget {
  const MentionText({super.key, required this.message, required this.color});

  final ChatMessage message;
  final Color color;

  @override
  Widget build(BuildContext context) {
    final m = message;
    final base = TextStyle(color: color, fontSize: 15, height: 1.3);
    final names = [
      for (final n in m.mentionNames) '@$n',
      if (m.mentionAll) '@everyone',
    ]..sort((a, b) => b.length.compareTo(a.length));
    if (names.isEmpty) return Text(m.text, style: base);
    final me = ChatStore.instance.capabilities?.partnerId ?? 0;
    final myName =
        m.mentionIds.indexOf(me) >= 0 &&
            m.mentionIds.indexOf(me) < m.mentionNames.length
        ? '@${m.mentionNames[m.mentionIds.indexOf(me)]}'
        : null;
    final accent = Theme.of(context).colorScheme.primary;
    final spans = <TextSpan>[];
    var i = 0, plainFrom = 0;
    while (i < m.text.length) {
      final hit = names.where((n) => m.text.startsWith(n, i)).firstOrNull;
      if (hit == null) {
        i++;
        continue;
      }
      if (plainFrom < i) {
        spans.add(TextSpan(text: m.text.substring(plainFrom, i)));
      }
      final aboutMe = hit == myName || hit == '@everyone';
      spans.add(
        TextSpan(
          text: hit,
          style: TextStyle(
            fontWeight: FontWeight.w700,
            color: m.mine ? color : accent,
            backgroundColor: aboutMe && !m.mine
                ? accent.withValues(alpha: 0.14)
                : null,
          ),
        ),
      );
      i += hit.length;
      plainFrom = i;
    }
    if (plainFrom < m.text.length) {
      spans.add(TextSpan(text: m.text.substring(plainFrom)));
    }
    return Text.rich(TextSpan(style: base, children: spans));
  }
}
