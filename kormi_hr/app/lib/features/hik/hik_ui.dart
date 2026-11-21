import 'package:material_ui/material_ui.dart';

import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:kormi_hr/core/design/kormi_type.dart';
import 'package:kormi_hr/core/design/kormi_widgets.dart';
import 'hik_service.dart';

/// Small building blocks shared by every Hikvision screen: a loader with a retry, confirm / ask dialogs, date and time
/// pickers, a status dot, and a generic editor for a terminal's settings answered as a map.

void hikSnack(BuildContext context, String text, {bool error = false}) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(
      SnackBar(
        content: Text(text),
        backgroundColor: error ? KormiColors.danger : null,
        duration: Duration(seconds: error ? 6 : 3),
      ),
    );
}

/// Runs [job] with a working message; shows [done] (or the answer's own words) when it worked, the error otherwise.
Future<T?> hikRun<T>(
  BuildContext context,
  Future<T> Function() job, {
  String? done,
  String working = 'Working on the terminal…',
}) async {
  final messenger = ScaffoldMessenger.of(context);
  messenger
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(working), duration: const Duration(minutes: 3)));
  try {
    final v = await job();
    messenger.hideCurrentSnackBar();
    if (done != null) messenger.showSnackBar(SnackBar(content: Text(done), duration: const Duration(seconds: 3)));
    return v;
  } catch (e) {
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(
        SnackBar(
          content: Text(HikService.errorText(e)),
          backgroundColor: KormiColors.danger,
          duration: const Duration(seconds: 7),
        ),
      );
    return null;
  }
}

Future<bool> hikConfirm(
  BuildContext context,
  String title,
  String body, {
  String ok = 'Yes, do it',
  bool danger = false,
}) async {
  final r = await showDialog<bool>(
    context: context,
    builder: (c) => AlertDialog(
      title: Text(title),
      content: Text(body),
      actions: [
        TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
        TextButton(
          onPressed: () => Navigator.pop(c, true),
          child: Text(ok, style: TextStyle(color: danger ? KormiColors.danger : null)),
        ),
      ],
    ),
  );
  return r == true;
}

/// Asks for one or more values. Returns null when cancelled. Secret fields are typed, sent and never kept.
Future<Map<String, String>?> hikAsk(
  BuildContext context,
  String title, {
  String? body,
  required List<HikAskField> fields,
  String ok = 'Save',
}) async {
  final ctl = {for (final f in fields) f.key: TextEditingController(text: f.initial)};
  final r = await showDialog<Map<String, String>>(
    context: context,
    builder: (c) => AlertDialog(
      title: Text(title),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (body != null) Padding(padding: const EdgeInsets.only(bottom: 12), child: Text(body)),
            for (final f in fields)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: TextField(
                  controller: ctl[f.key],
                  obscureText: f.secret,
                  keyboardType: f.number ? TextInputType.number : null,
                  decoration: InputDecoration(labelText: f.label, hintText: f.hint),
                ),
              ),
          ],
        ),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(c), child: const Text('Cancel')),
        TextButton(
          onPressed: () => Navigator.pop(c, {for (final f in fields) f.key: ctl[f.key]!.text.trim()}),
          child: Text(ok),
        ),
      ],
    ),
  );
  for (final t in ctl.values) {
    t.dispose();
  }
  return r;
}

class HikAskField {
  const HikAskField(this.key, this.label, {this.initial = '', this.secret = false, this.number = false, this.hint});
  final String key;
  final String label;
  final String initial;
  final bool secret;
  final bool number;
  final String? hint;
}

/// The terminal's admin password, asked before clearing the log or resetting. A wrong one is refused by the server.
Future<String?> hikAskPassword(BuildContext context, String what) async {
  final r = await hikAsk(
    context,
    'Terminal admin password',
    body: '$what Type the terminal\'s admin password to continue. It is sent once and never kept in the app.',
    fields: const [HikAskField('pw', 'Admin password', secret: true)],
    ok: 'Continue',
  );
  final pw = r?['pw'];
  return pw == null || pw.isEmpty ? null : pw;
}

Future<String?> hikPickDate(BuildContext context, {String? initial}) async {
  final now = DateTime.now();
  final start = DateTime.tryParse(initial ?? '') ?? now;
  final d = await showDatePicker(
    context: context,
    initialDate: start,
    firstDate: DateTime(2020),
    lastDate: DateTime(2100),
  );
  if (d == null) return null;
  return '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
}

Future<String?> hikPickTime(BuildContext context, {String? initial}) async {
  final parts = (initial ?? '09:00').split(':');
  final t = await showTimePicker(
    context: context,
    initialTime: TimeOfDay(
      hour: int.tryParse(parts.first) ?? 9,
      minute: parts.length > 1 ? int.tryParse(parts[1]) ?? 0 : 0,
    ),
    builder: (c, child) => MediaQuery(data: MediaQuery.of(c).copyWith(alwaysUse24HourFormat: true), child: child!),
  );
  if (t == null) return null;
  return '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';
}

/// Loads something, shows a spinner, an error with Try again, or [builder]. [reload] runs it again.
class HikLoader<T> extends StatefulWidget {
  const HikLoader({super.key, required this.load, required this.builder, this.refreshEvery});
  final Future<T> Function() load;
  final Widget Function(BuildContext context, T data, Future<void> Function() reload) builder;

  /// Refresh by itself (live status), without a spinner.
  final Duration? refreshEvery;

  @override
  State<HikLoader<T>> createState() => _HikLoaderState<T>();
}

class _HikLoaderState<T> extends State<HikLoader<T>> {
  T? _data;
  String? _error;
  bool _loading = true;
  bool _live = true;

  @override
  void initState() {
    super.initState();
    _fetch();
    _tick();
  }

  @override
  void dispose() {
    _live = false;
    super.dispose();
  }

  void _tick() async {
    final every = widget.refreshEvery;
    if (every == null) return;
    while (_live) {
      await Future<void>.delayed(every);
      if (!_live || !mounted) return;
      if (!_loading) await _fetch(quiet: true);
    }
  }

  Future<void> _fetch({bool quiet = false}) async {
    if (!quiet) {
      setState(() {
        _loading = true;
        _error = null;
      });
    }
    try {
      final v = await widget.load();
      if (!mounted) return;
      setState(() {
        _data = v;
        _loading = false;
        _error = null;
      });
    } catch (e) {
      if (!mounted) return;
      if (quiet && _data != null) return;
      setState(() {
        _error = HikService.errorText(e);
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading && _data == null) return const Center(child: CircularProgressIndicator());
    if (_error != null && _data == null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(KormiSpace.lg),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.cloud_off_rounded, size: 40, color: KormiColors.inkFaint),
              const SizedBox(height: 12),
              Text(_error!, textAlign: TextAlign.center, style: KormiType.body()),
              const SizedBox(height: 16),
              KormiButton(label: 'Try again', icon: Icons.refresh_rounded, fullWidth: false, onPressed: _fetch),
            ],
          ),
        ),
      );
    }
    return widget.builder(context, _data as T, _fetch);
  }
}

class HikDot extends StatelessWidget {
  const HikDot({super.key, required this.on, this.size = 10});
  final bool on;
  final double size;
  @override
  Widget build(BuildContext context) => Container(
    width: size,
    height: size,
    decoration: BoxDecoration(color: on ? KormiColors.success : KormiColors.inkFaint, shape: BoxShape.circle),
  );
}

/// A titled card with an optional trailing widget.
class HikSection extends StatelessWidget {
  const HikSection({super.key, required this.title, required this.children, this.trailing, this.hint});
  final String title;
  final String? hint;
  final Widget? trailing;
  final List<Widget> children;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: KormiSpace.md),
    child: KormiCard(
      padding: const EdgeInsets.all(KormiSpace.md),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(child: Text(title, style: KormiType.bodyStrong())),
              ?trailing,
            ],
          ),
          if (hint != null)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text(hint!, style: KormiType.caption(color: KormiColors.inkMuted)),
            ),
          const SizedBox(height: 12),
          ...children,
        ],
      ),
    ),
  );
}

class HikKeyValue extends StatelessWidget {
  const HikKeyValue(this.k, this.v, {super.key});
  final String k;
  final String v;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 3),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(
          flex: 4,
          child: Text(k, style: KormiType.caption(color: KormiColors.inkMuted)),
        ),
        Expanded(flex: 6, child: Text(v.isEmpty ? '-' : v, style: KormiType.body())),
      ],
    ),
  );
}

/// A secret (the ISUP key): shown as dots, with an eye button to show it while it is typed on the terminal.
class HikSecretValue extends StatefulWidget {
  const HikSecretValue(this.k, this.v, {super.key});
  final String k;
  final String v;
  @override
  State<HikSecretValue> createState() => _HikSecretValueState();
}

class _HikSecretValueState extends State<HikSecretValue> {
  bool _shown = false;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 3),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        Expanded(
          flex: 4,
          child: Text(widget.k, style: KormiType.caption(color: KormiColors.inkMuted)),
        ),
        Expanded(
          flex: 6,
          child: Row(
            children: [
              Expanded(child: Text(widget.v.isEmpty ? '-' : (_shown ? widget.v : '•' * 10), style: KormiType.body())),
              if (widget.v.isNotEmpty)
                IconButton(
                  visualDensity: VisualDensity.compact,
                  tooltip: _shown ? 'Hide the key' : 'Show the key',
                  icon: Icon(_shown ? Icons.visibility_off_outlined : Icons.visibility_outlined, size: 20),
                  onPressed: () => setState(() => _shown = !_shown),
                ),
            ],
          ),
        ),
      ],
    ),
  );
}

/// "isupPort" -> "Isup port"; "enabled" -> "Enabled".
String hikLabel(String key) {
  final s = key
      .replaceAll('_', ' ')
      .replaceAllMapped(RegExp(r'([a-z0-9])([A-Z])'), (m) => '${m[1]} ${m[2]}')
      .trim()
      .toLowerCase();
  return s.isEmpty ? key : s[0].toUpperCase() + s.substring(1);
}

/// Edits a terminal's settings answered as a (possibly nested) map: switches for true / false, text boxes for
/// everything else, nested maps as sub-sections. Only changed values are sent back, in the same nesting.
class HikMapEditor extends StatefulWidget {
  const HikMapEditor({
    super.key,
    required this.data,
    required this.onSave,
    this.skip = const {},
    this.readOnly = const {},
    this.saveLabel = 'Save changes',
    this.confirm,
    this.labels = const {},
    this.choices = const {},
  });

  /// Plain words for the keys ("fp_level" -> "Fingerprint level"); others are spelled out from the key.
  final Map<String, String> labels;

  /// Keys that are a choice, not free text: value -> words. A pick list, so nothing can be mistyped.
  final Map<String, Map<String, String>> choices;
  final Map<String, dynamic> data;
  final Future<void> Function(Map<String, dynamic> changes) onSave;
  final Set<String> skip;
  final Set<String> readOnly;
  final String saveLabel;

  /// Ask before saving (door, network, security): the sentence shown.
  final String? confirm;

  @override
  State<HikMapEditor> createState() => _HikMapEditorState();
}

class _HikMapEditorState extends State<HikMapEditor> {
  final Map<String, dynamic> _changes = {};
  final Map<String, TextEditingController> _ctl = {};
  bool _busy = false;

  @override
  void dispose() {
    for (final c in _ctl.values) {
      c.dispose();
    }
    super.dispose();
  }

  String _label(String k) => widget.labels[k] ?? hikLabel(k);

  void _set(List<String> path, dynamic v) => setState(() {
    var m = _changes;
    for (final p in path.take(path.length - 1)) {
      m = (m[p] ??= <String, dynamic>{}) as Map<String, dynamic>;
    }
    m[path.last] = v;
  });

  List<Widget> _fields(Map<String, dynamic> data, List<String> path) {
    final out = <Widget>[];
    data.forEach((k, v) {
      if (widget.skip.contains(k) || v == null || v is List) return;
      final here = [...path, k];
      final id = here.join('.');
      if (v is Map) {
        out.add(
          Padding(
            padding: const EdgeInsets.only(top: 8, bottom: 4),
            child: Text(_label(k), style: KormiType.captionStrong(color: KormiColors.inkMuted)),
          ),
        );
        out.addAll(_fields(Map<String, dynamic>.from(v), here));
      } else if (v is bool) {
        var cur = v;
        var m = _changes;
        var ok = true;
        for (final p in path) {
          if (m[p] is Map) {
            m = m[p] as Map<String, dynamic>;
          } else {
            ok = false;
          }
        }
        if (ok && m[k] is bool) cur = m[k] as bool;
        out.add(
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            title: Text(_label(k), style: KormiType.body()),
            value: cur,
            onChanged: widget.readOnly.contains(k) ? null : (x) => _set(here, x),
          ),
        );
      } else if (widget.choices.containsKey(k)) {
        final opts = {...widget.choices[k]!};
        if (!opts.containsKey('$v')) opts['$v'] = '$v';
        var m = _changes;
        for (final p in path) {
          m = m[p] is Map ? m[p] as Map<String, dynamic> : <String, dynamic>{};
        }
        final cur = m.containsKey(k) ? '${m[k]}' : '$v';
        out.add(
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: DropdownButtonFormField<String>(
              initialValue: cur,
              isExpanded: true,
              decoration: InputDecoration(labelText: _label(k)),
              items: [
                for (final o in opts.entries)
                  DropdownMenuItem(
                    value: o.key,
                    child: Text(o.value, overflow: TextOverflow.ellipsis),
                  ),
              ],
              onChanged: widget.readOnly.contains(k)
                  ? null
                  : (x) => _set(here, v is int ? (int.tryParse(x ?? '') ?? x) : x),
            ),
          ),
        );
      } else {
        final c = _ctl.putIfAbsent(id, () => TextEditingController(text: '$v'));
        out.add(
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: TextField(
              controller: c,
              readOnly: widget.readOnly.contains(k),
              keyboardType: v is num ? TextInputType.number : null,
              decoration: InputDecoration(labelText: _label(k)),
              onChanged: (t) {
                if (t == '$v') return;
                _set(here, v is int ? (int.tryParse(t) ?? t) : (v is double ? (double.tryParse(t) ?? t) : t));
              },
            ),
          ),
        );
      }
    });
    return out;
  }

  @override
  Widget build(BuildContext context) {
    final fields = _fields(widget.data, const []);
    if (fields.isEmpty) return Text('Nothing to change here.', style: KormiType.caption(color: KormiColors.inkMuted));
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        ...fields,
        const SizedBox(height: 8),
        KormiButton(
          label: widget.saveLabel,
          icon: Icons.save_rounded,
          busy: _busy,
          onPressed: _changes.isEmpty
              ? null
              : () async {
                  if (widget.confirm != null &&
                      !await hikConfirm(context, 'Change the terminal?', widget.confirm!, ok: 'Change'))
                    return;
                  setState(() => _busy = true);
                  try {
                    // A changed sub-section is sent whole (the terminal needs e.g. "screen off" on/off with its seconds).
                    final out = <String, dynamic>{};
                    _changes.forEach((k, v) {
                      final was = widget.data[k];
                      out[k] = v is Map && was is Map ? {...Map<String, dynamic>.from(was), ...v} : v;
                    });
                    await widget.onSave(out);
                    _changes.clear();
                  } finally {
                    if (mounted) setState(() => _busy = false);
                  }
                },
        ),
      ],
    );
  }
}
