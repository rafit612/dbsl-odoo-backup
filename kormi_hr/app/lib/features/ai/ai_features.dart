import 'dart:async';
import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../core/api/kormi_api.dart';
import '../../core/design/kormi_tokens.dart';
import '../../core/design/kormi_widgets.dart';
import '../../core/providers/language_provider.dart';
import 'ai_assistant_page.dart';
import 'ai_live_page.dart';

/// The AI helpers placed around the app (dotbd_kormi_ai 1.2).
///
/// One rule everywhere: a helper that cannot run — AI off, not allowed for
/// this person, every model at its limit, the token budget used up, or an
/// error — is simply not shown. No error cards, no dead buttons.

/// Which AI features this person may use right now (`/ai/features`),
/// fetched once and kept a few minutes.
class AiFeatures {
  AiFeatures._();

  static final instance = AiFeatures._();

  Map<String, bool> _flags = const {};
  DateTime? _at;
  Future<Map<String, bool>>? _loading;

  static const _fresh = Duration(minutes: 5);

  Future<Map<String, bool>> load({bool force = false}) {
    if (!force && _at != null && DateTime.now().difference(_at!) < _fresh) {
      return Future.value(_flags);
    }
    return _loading ??= _fetch().whenComplete(() => _loading = null);
  }

  Future<Map<String, bool>> _fetch() async {
    final r = await KormiApi.call('/ai/features');
    _flags = r.ok
        ? {
            for (final e in r.data.entries)
              if (e.value is bool) e.key: e.value as bool,
          }
        : const {};
    _at = DateTime.now();
    return _flags;
  }

  Future<bool> has(String feature) async => (await load())[feature] == true;

  /// A feature just failed at runtime: stop offering it for a while.
  void failed(String feature) {
    _flags = {..._flags, feature: false};
  }

  void clear() {
    _flags = const {};
    _at = null;
  }
}

/// The language AI text should be written in: the app's own language
/// (English unless the person chose another).
String aiLanguage(BuildContext context) {
  try {
    return context.read<LanguageProvider>().currentCode;
  } catch (_) {
    return 'en';
  }
}

/// Calls a feature endpoint; null when it cannot run (the caller hides).
Future<Map<String, Object?>?> aiFeatureCall(
  String feature,
  String path, [
  Map<String, Object?> params = const {},
]) async {
  if (!await AiFeatures.instance.has(feature)) return null;
  final r = await KormiApi.call(path, params);
  if (!r.ok) {
    // Out of models / budget / not allowed: hide it from now on.
    if (const {
      'ai_all_busy',
      'ai_budget',
      'ai_unavailable',
      'ai_disabled',
      'ai_not_allowed',
      'ai_key_invalid',
    }.contains(r.error)) {
      AiFeatures.instance.failed(feature);
    }
    return null;
  }
  return r.data;
}

/// Shows [builder] only when [feature] is available; nothing otherwise.
class AiGate extends StatelessWidget {
  const AiGate({super.key, required this.feature, required this.builder});

  final String feature;
  final WidgetBuilder builder;

  @override
  Widget build(BuildContext context) => FutureBuilder<bool>(
    future: AiFeatures.instance.has(feature),
    builder: (context, snap) =>
        snap.data == true ? builder(context) : const SizedBox.shrink(),
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// The floating assistant on the dashboard
// ─────────────────────────────────────────────────────────────────────────────

/// Puts a draggable AI bubble over [child]. Tap: the assistant opens as a
/// sheet over the dashboard. Long-press: talk live. It snaps to the nearest
/// side and remembers where it was left. Hidden when the AI is not available.
class AiFloatingBubble extends StatefulWidget {
  const AiFloatingBubble({super.key, required this.child, this.enabled = true});

  final Widget child;
  final bool enabled;

  @override
  State<AiFloatingBubble> createState() => _AiFloatingBubbleState();
}

class _AiFloatingBubbleState extends State<AiFloatingBubble>
    with SingleTickerProviderStateMixin {
  static const _size = 58.0;
  static const _prefX = 'kormi_ai_bubble_x';
  static const _prefY = 'kormi_ai_bubble_y';
  bool _available = false;
  Offset? _pos; // top-left, in this widget's box
  double? _savedX; // 0 = left edge, 1 = right edge
  double? _savedY; // fraction of the height
  late final _pulse = AnimationController(
    vsync: this,
    duration: const Duration(seconds: 2),
  )..repeat(reverse: true);

  @override
  void initState() {
    super.initState();
    _init();
  }

  @override
  void dispose() {
    _pulse.dispose();
    super.dispose();
  }

  Future<void> _init() async {
    try {
      final p = await SharedPreferences.getInstance();
      _savedX = p.getDouble(_prefX);
      _savedY = p.getDouble(_prefY);
    } catch (_) {}
    final ok = await AiFeatures.instance.has('chat');
    if (mounted) setState(() => _available = ok);
  }

  Future<void> _save(Size box) async {
    if (_pos == null) return;
    try {
      final p = await SharedPreferences.getInstance();
      await p.setDouble(_prefX, _pos!.dx < box.width / 2 ? 0 : 1);
      await p.setDouble(_prefY, (_pos!.dy / box.height).clamp(0.0, 1.0));
    } catch (_) {}
  }

  void _open() {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      showDragHandle: false,
      clipBehavior: Clip.antiAlias,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (_) => const FractionallySizedBox(
        heightFactor: 0.9,
        child: AiAssistantPage(),
      ),
    );
  }

  void _talk() {
    Navigator.of(context).push(
      MaterialPageRoute(
        fullscreenDialog: true,
        builder: (_) => const AiLivePage(),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, box) {
        final size = Size(box.maxWidth, box.maxHeight);
        if (!widget.enabled || !_available || !size.isFinite) {
          return widget.child;
        }
        const margin = 12.0;
        _pos ??= Offset(
          (_savedX ?? 1) < 0.5 ? margin : size.width - _size - margin,
          (_savedY ?? 0.72) * size.height,
        );
        final pos = Offset(
          _pos!.dx.clamp(margin, size.width - _size - margin),
          _pos!.dy.clamp(margin, math.max(margin, size.height - _size - 90)),
        );
        return Stack(
          children: [
            widget.child,
            AnimatedPositioned(
              duration: const Duration(milliseconds: 180),
              curve: Curves.easeOut,
              left: pos.dx,
              top: pos.dy,
              child: GestureDetector(
                onTap: _open,
                onLongPress: _talk,
                onPanUpdate: (d) => setState(() => _pos = pos + d.delta),
                onPanEnd: (_) {
                  // Snap to the nearer side.
                  setState(() {
                    _pos = Offset(
                      pos.dx + _size / 2 < size.width / 2
                          ? margin
                          : size.width - _size - margin,
                      pos.dy,
                    );
                  });
                  _save(size);
                },
                child: Tooltip(
                  message: 'HR Assistant — tap to ask, hold to talk',
                  child: AnimatedBuilder(
                    animation: _pulse,
                    builder: (context, child) => Container(
                      width: _size,
                      height: _size,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        gradient: const LinearGradient(
                          colors: [KormiColors.brand, Color(0xFF7C3AED)],
                          begin: Alignment.topLeft,
                          end: Alignment.bottomRight,
                        ),
                        boxShadow: [
                          BoxShadow(
                            color: KormiColors.brand.withValues(
                              alpha: 0.25 + 0.2 * _pulse.value,
                            ),
                            blurRadius: 12 + 8 * _pulse.value,
                            spreadRadius: 1,
                          ),
                        ],
                      ),
                      child: child,
                    ),
                    child: const Icon(
                      Icons.auto_awesome_rounded,
                      color: Colors.white,
                      size: 28,
                    ),
                  ),
                ),
              ),
            ),
          ],
        );
      },
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Cards and panels
// ─────────────────────────────────────────────────────────────────────────────

(Color, IconData) _tone(Object? tone) => switch (tone) {
  'warn' => (KormiColors.warning, Icons.error_outline_rounded),
  'good' => (KormiColors.success, Icons.check_circle_outline_rounded),
  _ => (KormiColors.info, Icons.info_outline_rounded),
};

class _AiCardFrame extends StatelessWidget {
  const _AiCardFrame({
    required this.title,
    required this.children,
    this.trailing,
  });

  final String title;
  final List<Widget> children;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      margin: const EdgeInsets.only(top: KormiSpace.md),
      padding: const EdgeInsets.all(KormiSpace.md),
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        borderRadius: KormiRadius.allLg,
        border: Border.all(color: const Color(0x337C3AED)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(
                Icons.auto_awesome_rounded,
                size: 18,
                color: Color(0xFF7C3AED),
              ),
              const SizedBox(width: 8),
              Expanded(child: Text(title, style: theme.textTheme.titleSmall)),
              ?trailing,
            ],
          ),
          const SizedBox(height: 8),
          ...children,
        ],
      ),
    );
  }
}

Widget _line(
  BuildContext context,
  Map<String, Object?> item, {
  VoidCallback? onTap,
}) {
  final (color, icon) = _tone(item['tone']);
  return InkWell(
    onTap: onTap,
    borderRadius: BorderRadius.circular(8),
    child: Padding(
      padding: const EdgeInsets.symmetric(vertical: 5),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 18, color: color),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              [
                if ('${item['employee'] ?? ''}'.isNotEmpty)
                  '${item['employee']}:',
                '${item['text'] ?? ''}',
              ].join(' '),
              style: Theme.of(context).textTheme.bodyMedium,
            ),
          ),
          if (onTap != null) const Icon(Icons.chevron_right_rounded, size: 18),
        ],
      ),
    ),
  );
}

/// Loads [path] once and draws [build]; draws nothing on failure or when
/// there is nothing to say.
class _AiLoaded extends StatefulWidget {
  const _AiLoaded({
    required this.feature,
    required this.path,
    required this.build,
  });

  final String feature;
  final String path;
  final Widget? Function(BuildContext, Map<String, Object?>) build;

  @override
  State<_AiLoaded> createState() => _AiLoadedState();
}

class _AiLoadedState extends State<_AiLoaded> {
  Future<Map<String, Object?>?>? _future;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _future ??= aiFeatureCall(widget.feature, widget.path, {
      'language': aiLanguage(context),
    });
  }

  @override
  Widget build(BuildContext context) => FutureBuilder<Map<String, Object?>?>(
    future: _future,
    builder: (context, snap) {
      final data = snap.data;
      if (data == null) return const SizedBox.shrink();
      return widget.build(context, data) ?? const SizedBox.shrink();
    },
  );
}

List<Map<String, Object?>> _items(Map<String, Object?> data) => [
  for (final i in (data['items'] as List? ?? const []))
    if (i is Map) Map<String, Object?>.from(i),
];

/// Dashboard: up to three things worth attention today.
class AiInsightsCard extends StatelessWidget {
  const AiInsightsCard({super.key, this.onLink});

  /// 'late' | 'approvals' | 'expenses' | 'attendance'
  final void Function(String link)? onLink;

  @override
  Widget build(BuildContext context) => _AiLoaded(
    feature: 'insights',
    path: '/ai/insights',
    build: (context, data) {
      final items = _items(data);
      if (items.isEmpty) return null;
      return _AiCardFrame(
        title: 'Today at a glance',
        children: [
          for (final i in items)
            _line(
              context,
              i,
              onTap: i['link'] != null && onLink != null
                  ? () => onLink!('${i['link']}')
                  : null,
            ),
        ],
      );
    },
  );
}

/// Employee dashboard: "your day" — the brief Kormi AI also posts in Odoo
/// Discuss each morning (yesterday's arrival, time off left, requests
/// waiting, the next holiday). Built from the data, so it needs no AI model
/// and shows whenever the server has the endpoint.
class AiDailyBriefCard extends StatefulWidget {
  const AiDailyBriefCard({super.key});

  @override
  State<AiDailyBriefCard> createState() => _AiDailyBriefCardState();
}

class _AiDailyBriefCardState extends State<AiDailyBriefCard> {
  late final Future<KormiResult> _brief = KormiApi.call('/ai/brief');

  @override
  Widget build(BuildContext context) => FutureBuilder<KormiResult>(
    future: _brief,
    builder: (context, snapshot) {
      final r = snapshot.data;
      final lines = [
        if (r != null && r.ok)
          for (final l in (r.data['lines'] as List? ?? const [])) '$l',
      ];
      if (lines.isEmpty) return const SizedBox.shrink();
      return Padding(
        padding: const EdgeInsets.only(top: KormiSpace.sm),
        child: _AiCardFrame(
          title: 'Your day',
          children: [
            for (final l in lines)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 3),
                child: Text(l, style: Theme.of(context).textTheme.bodyMedium),
              ),
          ],
        ),
      );
    },
  );
}

/// Dashboard: unusual attendance in the last two weeks.
class AiAnomaliesCard extends StatelessWidget {
  const AiAnomaliesCard({super.key});

  @override
  Widget build(BuildContext context) => _AiLoaded(
    feature: 'anomalies',
    path: '/ai/anomalies',
    build: (context, data) {
      final items = _items(data);
      if (items.isEmpty) return null;
      return _AiCardFrame(
        title: 'Worth a look: attendance',
        children: [for (final i in items) _line(context, i)],
      );
    },
  );
}

/// Notifications: the few unread ones that matter, in five lines.
class AiDigestCard extends StatelessWidget {
  const AiDigestCard({super.key, this.onTab});

  final void Function(String tab)? onTab;

  @override
  Widget build(BuildContext context) => _AiLoaded(
    feature: 'digest',
    path: '/ai/digest',
    build: (context, data) {
      final items = _items(data);
      if (items.isEmpty) return null;
      return Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12),
        child: _AiCardFrame(
          title: 'In short (${data['unread'] ?? ''} unread)',
          children: [
            for (final i in items)
              _line(
                context,
                i,
                onTap: onTab == null || i['tab'] == 'general'
                    ? null
                    : () => onTab!('${i['tab']}'),
              ),
          ],
        ),
      );
    },
  );
}

/// Approval helper: a button that turns into a short review of a leave or
/// expense (overlaps, balance, duplicates, limits). The manager decides.
class AiCheckPanel extends StatefulWidget {
  const AiCheckPanel({super.key, required this.model, required this.resId});

  final String model; // 'hr.leave' | 'hr.expense'
  final int resId;

  @override
  State<AiCheckPanel> createState() => _AiCheckPanelState();
}

class _AiCheckPanelState extends State<AiCheckPanel> {
  bool _loading = false;
  bool _gone = false;
  Map<String, Object?>? _data;

  Future<void> _run() async {
    setState(() => _loading = true);
    final data = await aiFeatureCall('approval_check', '/ai/check', {
      'model': widget.model,
      'res_id': widget.resId,
      'language': aiLanguage(context),
    });
    if (!mounted) return;
    setState(() {
      _loading = false;
      _data = data;
      _gone = data == null;
    });
  }

  @override
  Widget build(BuildContext context) {
    if (_gone) return const SizedBox.shrink();
    return AiGate(
      feature: 'approval_check',
      builder: (context) {
        final d = _data;
        if (d == null) {
          return Align(
            alignment: Alignment.centerLeft,
            child: TextButton.icon(
              onPressed: _loading ? null : _run,
              icon: _loading
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.auto_awesome_rounded, size: 18),
              label: Text(_loading ? 'Checking…' : 'AI check'),
            ),
          );
        }
        final (label, tone) = switch (d['suggestion']) {
          'approve' => ('Looks fine', KormiTone.success),
          'refuse' => ('Consider refusing', KormiTone.danger),
          _ => ('Check first', KormiTone.warning),
        };
        return _AiCardFrame(
          title: 'AI check',
          trailing: KormiStatusPill(label: label, tone: tone),
          children: [
            Text('${d['summary'] ?? ''}'),
            for (final w in (d['warnings'] as List? ?? const []))
              _line(context, {'text': '$w', 'tone': 'warn'}),
            if ('${d['reason'] ?? ''}'.isNotEmpty)
              Padding(
                padding: const EdgeInsets.only(top: 4),
                child: Text(
                  '${d['reason']}',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ),
          ],
        );
      },
    );
  }
}

/// Payslip: "Explain this payslip" in plain words, compared with the last.
class AiPayslipExplain extends StatefulWidget {
  const AiPayslipExplain({super.key, required this.payslipId});

  final int payslipId;

  @override
  State<AiPayslipExplain> createState() => _AiPayslipExplainState();
}

class _AiPayslipExplainState extends State<AiPayslipExplain> {
  bool _loading = false;
  bool _gone = false;
  String? _text;

  Future<void> _run() async {
    setState(() => _loading = true);
    final data = await aiFeatureCall('payslip', '/ai/payslip', {
      'payslip_id': widget.payslipId,
      'language': aiLanguage(context),
    });
    if (!mounted) return;
    setState(() {
      _loading = false;
      _text = data == null ? null : '${data['text'] ?? ''}';
      _gone = data == null;
    });
  }

  @override
  Widget build(BuildContext context) {
    if (_gone) return const SizedBox.shrink();
    return AiGate(
      feature: 'payslip',
      builder: (context) => _text == null
          ? Align(
              alignment: Alignment.centerLeft,
              child: TextButton.icon(
                onPressed: _loading ? null : _run,
                icon: _loading
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.auto_awesome_rounded, size: 18),
                label: Text(_loading ? 'Explaining…' : 'Explain this payslip'),
              ),
            )
          : _AiCardFrame(
              title: 'Your payslip, explained',
              children: [Text(_text!)],
            ),
    );
  }
}

/// Recruitment: CV summary, fit for the job and interview questions.
class AiApplicantBrief extends StatefulWidget {
  const AiApplicantBrief({super.key, required this.applicantId});

  final int applicantId;

  @override
  State<AiApplicantBrief> createState() => _AiApplicantBriefState();
}

class _AiApplicantBriefState extends State<AiApplicantBrief> {
  bool _loading = false;
  bool _gone = false;
  Map<String, Object?>? _data;

  Future<void> _run() async {
    setState(() => _loading = true);
    final data = await aiFeatureCall('recruitment', '/ai/applicant', {
      'applicant_id': widget.applicantId,
      'language': aiLanguage(context),
    });
    if (!mounted) return;
    setState(() {
      _loading = false;
      _data = data;
      _gone = data == null;
    });
  }

  @override
  Widget build(BuildContext context) {
    if (_gone) return const SizedBox.shrink();
    return AiGate(
      feature: 'recruitment',
      builder: (context) {
        final d = _data;
        if (d == null) {
          return Align(
            alignment: Alignment.centerLeft,
            child: TextButton.icon(
              onPressed: _loading ? null : _run,
              icon: _loading
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.auto_awesome_rounded, size: 18),
              label: Text(_loading ? 'Reading the CV…' : 'AI brief of the CV'),
            ),
          );
        }
        final theme = Theme.of(context);
        List<Widget> list(String title, Object? values, String tone) => [
          if ((values as List? ?? const []).isNotEmpty) ...[
            const SizedBox(height: 6),
            Text(title, style: theme.textTheme.labelLarge),
            for (final v in values as List)
              _line(context, {'text': '$v', 'tone': tone}),
          ],
        ];
        return _AiCardFrame(
          title: 'CV brief',
          trailing: d['match'] is num
              ? KormiStatusPill(
                  label: '${d['match']}% fit',
                  tone: (d['match'] as num) >= 70
                      ? KormiTone.success
                      : (d['match'] as num) >= 40
                      ? KormiTone.warning
                      : KormiTone.danger,
                )
              : null,
          children: [
            Text('${d['summary'] ?? ''}'),
            ...list('Strengths', d['strengths'], 'good'),
            ...list('Gaps', d['gaps'], 'warn'),
            ...list('Interview questions', d['questions'], 'info'),
          ],
        );
      },
    );
  }
}

/// Search bars: turn a sentence into the list's own filters.
Future<Map<String, Object?>?> aiParseSearch(
  String text,
  String target,
  String scope,
) => aiFeatureCall('search', '/ai/search', {
  'text': text,
  'target': target,
  'scope': scope,
});

/// Receipts: amount, date, vendor and category read from a photo.
Future<Map<String, Object?>?> aiReadReceipt(String base64Image, String mime) =>
    aiFeatureCall('receipt', '/ai/receipt', {
      'image': base64Image,
      'mimetype': mime,
    });

/// A short wait-and-hide helper for cards that should not flash in.
class AiFadeIn extends StatelessWidget {
  const AiFadeIn({super.key, required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) => TweenAnimationBuilder<double>(
    tween: Tween(begin: 0, end: 1),
    duration: const Duration(milliseconds: 350),
    builder: (context, v, c) => Opacity(opacity: v, child: c),
    child: child,
  );
}
