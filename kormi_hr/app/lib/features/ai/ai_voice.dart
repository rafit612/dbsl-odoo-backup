import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:audioplayers/audioplayers.dart';
import 'package:flutter_tts/flutter_tts.dart';
import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';

/// The language the person talks in ('bn' or 'en'), remembered on the phone.
const aiLanguageKey = 'kormi_ai_language';

/// Voice languages offered when automatic detection misses. 'auto' first:
/// the server detects whatever language is spoken.
const aiVoiceLanguages = <(String, String)>[
  ('auto', 'Auto'),
  ('en', 'English'),
  ('bn', 'বাংলা'),
  ('hi', 'हिन्दी'),
  ('ur', 'اردو'),
  ('ar', 'العربية'),
  ('zh', '中文'),
  ('es', 'Español'),
  ('fr', 'Français'),
  ('de', 'Deutsch'),
  ('pt', 'Português'),
  ('ru', 'Русский'),
  ('ja', '日本語'),
  ('ko', '한국어'),
  ('id', 'Bahasa Indonesia'),
  ('ms', 'Bahasa Melayu'),
  ('tr', 'Türkçe'),
  ('ta', 'தமிழ்'),
  ('ne', 'नेपाली'),
  ('th', 'ไทย'),
  ('vi', 'Tiếng Việt'),
];

/// Phone voice locale for a language code.
String aiTtsLocale(String code) => switch (code) {
  'bn' => 'bn-BD',
  'hi' => 'hi-IN',
  'ur' => 'ur-PK',
  'ar' => 'ar-SA',
  'zh' => 'zh-CN',
  'es' => 'es-ES',
  'fr' => 'fr-FR',
  'de' => 'de-DE',
  'pt' => 'pt-BR',
  'ru' => 'ru-RU',
  'ja' => 'ja-JP',
  'ko' => 'ko-KR',
  'id' => 'id-ID',
  'ms' => 'ms-MY',
  'tr' => 'tr-TR',
  'ta' => 'ta-IN',
  'ne' => 'ne-NP',
  'th' => 'th-TH',
  'vi' => 'vi-VN',
  _ => 'en-US',
};

/// Microphone in, voice out, for the HR assistant.
///
/// Recording is WAV (16 kHz mono) — every "Listen" model reads it — and ends
/// by itself a moment after the person stops talking, judged from the
/// microphone level, so a live conversation needs no buttons. Replies play
/// the server's voice ("Speak" model lines) or, without one, the phone's own.
class AiVoice {
  final _recorder = AudioRecorder();
  final _player = AudioPlayer();
  final _tts = FlutterTts();
  bool _stopped = false;

  /// Level 0..1 while listening or speaking, for the animation.
  final level = StreamController<double>.broadcast();

  Future<bool> microphoneAllowed() => _recorder.hasPermission();

  /// Records one utterance; base64 WAV, or null when nothing was said.
  /// [manualStop] completes to end it early (the chat's mic button).
  Future<String?> listen({
    Duration maxLength = const Duration(seconds: 25),
    Duration silence = const Duration(milliseconds: 1300),
    Duration waitForSpeech = const Duration(seconds: 8),
    Future<void>? manualStop,
  }) async {
    _stopped = false;
    final dir = await getTemporaryDirectory();
    final path =
        '${dir.path}/kormi_ai_${DateTime.now().millisecondsSinceEpoch}.wav';
    await _recorder.start(
      const RecordConfig(
        encoder: AudioEncoder.wav,
        sampleRate: 16000,
        numChannels: 1,
      ),
      path: path,
    );
    final done = Completer<void>();
    final started = DateTime.now();
    DateTime? speechAt;
    DateTime? quietSince;
    var loud = 0;
    final sub = _recorder
        .onAmplitudeChanged(const Duration(milliseconds: 100))
        .listen((a) {
          final db = a.current.isFinite ? a.current : -160.0;
          level.add(((db + 55) / 45).clamp(0.0, 1.0));
          final now = DateTime.now();
          if (db > -38) {
            loud++;
            if (loud >= 2) speechAt ??= now;
            quietSince = null;
          } else {
            loud = 0;
            if (db < -45) quietSince ??= now;
          }
          final talked = speechAt != null;
          if ((talked &&
                  quietSince != null &&
                  now.difference(quietSince!) >= silence) ||
              (!talked && now.difference(started) >= waitForSpeech) ||
              now.difference(started) >= maxLength) {
            if (!done.isCompleted) done.complete();
          }
        });
    manualStop?.then((_) {
      speechAt ??= DateTime.now();
      if (!done.isCompleted) done.complete();
    });
    await done.future;
    await sub.cancel();
    level.add(0);
    final file = await _recorder.stop();
    if (_stopped || file == null || speechAt == null) {
      _delete(file);
      return null;
    }
    final bytes = await File(file).readAsBytes();
    _delete(file);
    return base64Encode(bytes);
  }

  void _delete(String? path) {
    if (path == null) return;
    File(path).delete().ignore();
  }

  /// Plays the server's speech ({audio, mime}) or speaks [fallbackText] with
  /// the phone's voice. Completes when it has finished.
  Future<void> say(
    Map<String, Object?>? speech,
    String fallbackText, {
    String language = 'en',
  }) async {
    _stopped = false;
    final pulse = Timer.periodic(const Duration(milliseconds: 120), (t) {
      // Speech has no level stream here; a gentle breathing is enough.
      level.add(0.35 + 0.35 * ((t.tick % 6) / 5));
    });
    try {
      final audio = speech?['audio'];
      if (audio is String && audio.isNotEmpty) {
        final finished = _player.onPlayerComplete.first;
        await _player.play(BytesSource(base64Decode(audio)));
        await finished;
      } else if (fallbackText.trim().isNotEmpty) {
        await _tts.setLanguage(aiTtsLocale(language));
        await _tts.awaitSpeakCompletion(true);
        await _tts.speak(fallbackText);
      }
    } finally {
      pulse.cancel();
      level.add(0);
    }
  }

  /// Stops listening and speaking at once (the person pressed stop).
  Future<void> stop() async {
    _stopped = true;
    if (await _recorder.isRecording()) await _recorder.stop();
    await _player.stop();
    await _tts.stop();
    level.add(0);
  }

  Future<void> dispose() async {
    await stop();
    await _recorder.dispose();
    await _player.dispose();
    await level.close();
  }
}

/// Markdown answer → plain text for the phone's own voice.
String aiSpokenText(String markdown) => markdown
    .replaceAllMapped(RegExp(r'\[([^\]]+)\]\([^)]*\)'), (m) => m[1] ?? '')
    .replaceAll(RegExp(r'^\s*\|?\s*:?-{2,}.*$', multiLine: true), '')
    .replaceAll('|', ', ')
    .replaceAll(RegExp(r'[*_`#>]+'), '')
    .replaceAll(RegExp(r'\s+'), ' ')
    .trim();
