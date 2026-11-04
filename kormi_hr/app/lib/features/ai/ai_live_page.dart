import 'dart:async';
import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../core/api/kormi_api.dart';
import '../../core/design/kormi_tokens.dart';
import 'ai_voice.dart';

enum _Phase { starting, listening, thinking, speaking, paused, stopped }

/// A spoken conversation with the HR assistant: talk, it answers aloud, then
/// it listens again. The orb follows the voice — it swells with yours while
/// listening, turns while thinking, and ripples while it speaks.
///
/// Returns the turns spoken here, so the chat continues from them.
class AiLivePage extends StatefulWidget {
  const AiLivePage({
    super.key,
    this.history = const [],
    this.serverVoice = true,
    this.language = 'auto',
  });

  final List<Map<String, String>> history;

  /// The server has "Speak" lines; otherwise the phone speaks itself.
  final bool serverVoice;
  final String language;

  @override
  State<AiLivePage> createState() => _AiLivePageState();
}

class _AiLivePageState extends State<AiLivePage> with TickerProviderStateMixin {
  final _voice = AiVoice();
  late final _spin = AnimationController(
    vsync: this,
    duration: const Duration(seconds: 2),
  )..repeat();
  late final _ripple = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1600),
  )..repeat();
  late final List<Map<String, String>> _turns = [...widget.history];
  final List<Map<String, String>> _spoken = [];
  late String _language = widget.language;
  int? _conversationId;
  _Phase _phase = _Phase.starting;
  double _level = 0;
  String _heard = '';
  String _answer = '';
  List<Map<String, Object?>> _refs = const [];
  String? _notice;
  int _quiet = 0;
  StreamSubscription<double>? _levels;

  @override
  void initState() {
    super.initState();
    _levels = _voice.level.stream.listen((v) {
      if (mounted) setState(() => _level = _level * 0.4 + v * 0.6);
    });
    _start();
  }

  @override
  void dispose() {
    _phase = _Phase.stopped;
    _levels?.cancel();
    _voice.dispose();
    _spin.dispose();
    _ripple.dispose();
    super.dispose();
  }

  Future<void> _start() async {
    if (!await _voice.microphoneAllowed()) {
      setState(() {
        _phase = _Phase.paused;
        _notice = 'Allow the microphone to talk with the assistant.';
      });
      return;
    }
    _loop();
  }

  bool get _running =>
      mounted && _phase != _Phase.stopped && _phase != _Phase.paused;

  Future<void> _loop() async {
    setState(() {
      _phase = _Phase.listening;
      _notice = null;
    });
    while (_running) {
      setState(() => _phase = _Phase.listening);
      final audio = await _voice.listen();
      if (!_running) break;
      if (audio == null) {
        // Nobody spoke: after a few quiet rounds, wait for a tap instead of
        // keeping the microphone open forever.
        if (++_quiet >= 3) {
          setState(() {
            _phase = _Phase.paused;
            _notice = 'Paused — tap the circle to talk again.';
          });
          break;
        }
        continue;
      }
      _quiet = 0;
      setState(() => _phase = _Phase.thinking);
      final r = await KormiApi.call('/ai/voice', {
        'audio': audio,
        'format': 'wav',
        'language': _language,
        'history': _turns.take(20).toList(),
        'speak': widget.serverVoice,
        'conversation_id': ?_conversationId,
      });
      if (!_running) break;
      if (!r.ok) {
        if (r.error == 'no_speech') continue;
        // All models out, not allowed, no key: say so and stop.
        setState(() {
          _phase = _Phase.paused;
          _notice = r.displayMessage;
        });
        break;
      }
      final cid = r.data['conversation_id'];
      if (cid is num) _conversationId = cid.toInt();
      final question = '${r.data['question'] ?? ''}';
      final answer = '${r.data['answer'] ?? ''}';
      final turn = [
        {'role': 'user', 'text': question},
        {'role': 'assistant', 'text': answer},
      ];
      _turns.addAll(turn);
      _spoken.addAll(turn);
      setState(() {
        _heard = question;
        _answer = answer;
        _refs = [
          for (final x in (r.data['references'] as List? ?? const []))
            if (x is Map) Map<String, Object?>.from(x),
        ];
        _phase = _Phase.speaking;
      });
      final speech = r.data['speech'];
      await _voice.say(
        speech is Map ? Map<String, Object?>.from(speech) : null,
        aiSpokenText(answer),
        language:
            '${r.data['language'] ?? (_language == 'auto' ? 'en' : _language)}',
      );
    }
  }

  Future<void> _tapOrb() async {
    if (_phase == _Phase.paused) {
      _quiet = 0;
      _loop();
    } else if (_phase == _Phase.speaking) {
      await _voice.stop(); // interrupt the reply and listen again
    }
  }

  Future<void> _close() async {
    _phase = _Phase.stopped;
    await _voice.stop();
    if (mounted) Navigator.pop(context, _spoken);
  }

  String get _status => switch (_phase) {
    _Phase.starting => 'Starting…',
    _Phase.listening =>
      _language == 'bn' ? 'শুনছি… বলুন' : 'Listening… go ahead',
    _Phase.thinking => _language == 'bn' ? 'ভাবছি…' : 'Thinking…',
    _Phase.speaking => _language == 'bn' ? 'বলছি…' : 'Speaking…',
    _Phase.paused => 'Paused',
    _Phase.stopped => '',
  };

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _close();
      },
      child: Scaffold(
        backgroundColor: const Color(0xFF0D1522),
        appBar: AppBar(
          backgroundColor: Colors.transparent,
          foregroundColor: Colors.white,
          title: const Text(
            'Talk with HR Assistant',
            style: TextStyle(color: Colors.white, fontWeight: FontWeight.w600),
            overflow: TextOverflow.ellipsis,
          ),
          leading: IconButton(
            icon: const Icon(Icons.close_rounded),
            onPressed: _close,
          ),
          actions: [
            // Which language the person speaks: the listener needs the hint.
            // Any language: detected by itself; pick one only if it misses.
            PopupMenuButton<String>(
              tooltip: 'Language',
              initialValue: _language,
              onSelected: (v) {
                setState(() => _language = v);
                SharedPreferences.getInstance()
                    .then((p) => p.setString(aiLanguageKey, v))
                    .ignore();
              },
              itemBuilder: (_) => [
                for (final l in aiVoiceLanguages)
                  PopupMenuItem(value: l.$1, child: Text(l.$2)),
              ],
              child: Container(
                padding: const EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 8,
                ),
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(20),
                  border: Border.all(color: Colors.white38),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Icon(
                      Icons.translate_rounded,
                      size: 16,
                      color: Colors.white,
                    ),
                    const SizedBox(width: 6),
                    Text(
                      aiVoiceLanguages
                          .firstWhere(
                            (l) => l.$1 == _language,
                            orElse: () => aiVoiceLanguages.first,
                          )
                          .$2,
                      style: const TextStyle(color: Colors.white),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(width: 12),
          ],
        ),
        body: SafeArea(
          child: Column(
            children: [
              const SizedBox(height: 12),
              Text(
                _status,
                style: theme.textTheme.titleMedium?.copyWith(
                  color: Colors.white70,
                ),
              ),
              Expanded(
                child: Center(
                  child: GestureDetector(
                    onTap: _tapOrb,
                    child: AnimatedBuilder(
                      animation: Listenable.merge([_spin, _ripple]),
                      builder: (context, _) => CustomPaint(
                        size: const Size.square(280),
                        painter: _OrbPainter(
                          phase: _phase,
                          level: _level,
                          spin: _spin.value,
                          ripple: _ripple.value,
                        ),
                      ),
                    ),
                  ),
                ),
              ),
              if (_notice != null)
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 24),
                  child: Text(
                    _notice!,
                    textAlign: TextAlign.center,
                    style: const TextStyle(color: Colors.amberAccent),
                  ),
                ),
              if (_heard.isNotEmpty || _answer.isNotEmpty)
                Container(
                  margin: const EdgeInsets.fromLTRB(16, 12, 16, 8),
                  padding: const EdgeInsets.all(14),
                  constraints: const BoxConstraints(maxHeight: 220),
                  decoration: BoxDecoration(
                    color: Colors.white.withValues(alpha: 0.06),
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: SingleChildScrollView(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        if (_heard.isNotEmpty)
                          Text(
                            _heard,
                            style: const TextStyle(color: Colors.white54),
                          ),
                        const SizedBox(height: 6),
                        Text(
                          _answer,
                          style: const TextStyle(
                            color: Colors.white,
                            fontSize: 16,
                          ),
                        ),
                        if (_refs.isNotEmpty) ...[
                          const SizedBox(height: 8),
                          Wrap(
                            spacing: 6,
                            runSpacing: 4,
                            children: [
                              for (final r in _refs)
                                Chip(
                                  visualDensity: VisualDensity.compact,
                                  avatar: Icon(
                                    r['kind'] == 'document'
                                        ? Icons.description_outlined
                                        : Icons.storage_rounded,
                                    size: 14,
                                  ),
                                  label: Text(
                                    '${r['title']}',
                                    style: const TextStyle(fontSize: 11),
                                  ),
                                ),
                            ],
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
              Padding(
                padding: const EdgeInsets.only(bottom: 20, top: 8),
                child: FilledButton.icon(
                  style: FilledButton.styleFrom(
                    backgroundColor: KormiColors.danger,
                    minimumSize: const Size(160, 52),
                    shape: const StadiumBorder(),
                  ),
                  onPressed: _close,
                  icon: const Icon(Icons.call_end_rounded),
                  label: const Text('End'),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _OrbPainter extends CustomPainter {
  _OrbPainter({
    required this.phase,
    required this.level,
    required this.spin,
    required this.ripple,
  });

  final _Phase phase;
  final double level;
  final double spin;
  final double ripple;

  @override
  void paint(Canvas canvas, Size size) {
    final c = size.center(Offset.zero);
    final base = size.width * 0.26;
    final colors = switch (phase) {
      _Phase.listening => [const Color(0xFFFF4D57), const Color(0xFFD71920)],
      _Phase.thinking => [const Color(0xFF7C9CFF), const Color(0xFF4252D8)],
      _Phase.speaking => [const Color(0xFF7BE0A5), const Color(0xFF1E9E63)],
      _ => [const Color(0xFF5B6B8C), const Color(0xFF34465F)],
    };

    // Ripples going out while it speaks (and faintly while listening).
    if (phase == _Phase.speaking || phase == _Phase.listening) {
      for (var i = 0; i < 3; i++) {
        final t = (ripple + i / 3) % 1.0;
        final strength = phase == _Phase.speaking ? 1.0 : 0.25 + level;
        canvas.drawCircle(
          c,
          base * (1.1 + t * 0.9),
          Paint()
            ..style = PaintingStyle.stroke
            ..strokeWidth = 2
            ..color = colors.first.withValues(
              alpha: (1 - t) * 0.45 * strength.clamp(0.0, 1.0),
            ),
        );
      }
    }

    // The orb swells with the voice.
    final swell = switch (phase) {
      _Phase.listening => 1 + level * 0.35,
      _Phase.speaking => 1 + level * 0.18,
      _Phase.thinking => 1 + 0.04 * math.sin(spin * 2 * math.pi),
      _ => 1.0,
    };
    final r = base * swell;
    canvas.drawCircle(
      c,
      r * 1.25,
      Paint()
        ..color = colors.first.withValues(alpha: 0.18)
        ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 28),
    );
    canvas.drawCircle(
      c,
      r,
      Paint()
        ..shader = RadialGradient(
          colors: colors,
          center: const Alignment(-0.3, -0.35),
        ).createShader(Rect.fromCircle(center: c, radius: r)),
    );

    // Thinking: a bright arc turning around the orb.
    if (phase == _Phase.thinking) {
      canvas.drawArc(
        Rect.fromCircle(center: c, radius: r * 1.18),
        spin * 2 * math.pi,
        math.pi * 0.7,
        false,
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeCap = StrokeCap.round
          ..strokeWidth = 5
          ..color = Colors.white.withValues(alpha: 0.85),
      );
    }

    // Listening: a live bar of the voice across the middle.
    if (phase == _Phase.listening) {
      final bars = 9;
      final w = r * 0.12;
      for (var i = 0; i < bars; i++) {
        final wave =
            math.sin((i / bars) * math.pi) *
            (0.25 + level) *
            (0.7 + 0.3 * math.sin(spin * 2 * math.pi * 3 + i));
        final h = r * 0.9 * wave.clamp(0.08, 1.0);
        final x = c.dx - r * 0.55 + i * (r * 1.1 / (bars - 1));
        canvas.drawRRect(
          RRect.fromRectAndRadius(
            Rect.fromCenter(center: Offset(x, c.dy), width: w, height: h),
            Radius.circular(w),
          ),
          Paint()..color = Colors.white.withValues(alpha: 0.9),
        );
      }
    }

    if (phase == _Phase.paused) {
      final icon = Icons.mic_rounded;
      final tp = TextPainter(
        text: TextSpan(
          text: String.fromCharCode(icon.codePoint),
          style: TextStyle(
            fontSize: r * 0.8,
            fontFamily: icon.fontFamily,
            package: icon.fontPackage,
            color: Colors.white,
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      tp.paint(canvas, c - Offset(tp.width / 2, tp.height / 2));
    }
  }

  @override
  bool shouldRepaint(_OrbPainter old) =>
      old.phase != phase ||
      old.level != level ||
      old.spin != spin ||
      old.ripple != ripple;
}
