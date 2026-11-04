import 'package:material_ui/material_ui.dart';

import '../../core/api/kormi_api.dart';
import '../call/call_manager.dart';
import '../chat/data/chat_api.dart';
import '../chat/data/chat_models.dart';
import '../chat/data/chat_store.dart';

/// Something the assistant proposes to do in Odoo (add an employee, a time
/// off, a public holiday, payslips…). Nothing is written until the person
/// presses Confirm; the server then does it with their own rights.
class AiActionCard extends StatefulWidget {
  const AiActionCard({super.key, required this.card, this.onChoose});

  /// The server's card: id, kind, title, state, preview, missing, choices,
  /// warnings, result.
  final Map<String, Object?> card;

  /// A choice tapped ("Department: Kormi Dev Mobile"): sent as the reply.
  final ValueChanged<String>? onChoose;

  @override
  State<AiActionCard> createState() => _AiActionCardState();
}

class _AiActionCardState extends State<AiActionCard> {
  late Map<String, Object?> _card = widget.card;
  bool _busy = false;
  String? _message;

  @override
  void didUpdateWidget(AiActionCard old) {
    super.didUpdateWidget(old);
    if (old.card != widget.card) _card = widget.card;
  }

  String get _state => '${_card['state'] ?? 'draft'}';

  List<Object?> _list(String key) => (_card[key] as List?) ?? const [];

  Future<void> _confirm() async {
    setState(() => _busy = true);
    final r = await KormiApi.call('/ai/action/confirm', {
      'action_id': _card['id'],
    });
    if (!mounted) return;
    final data = r.ok ? r.data : const <String, Object?>{};
    final card = data['card'];
    setState(() {
      _busy = false;
      if (card is Map) _card = Map<String, Object?>.from(card);
      _message = r.ok
          ? '${data['message'] ?? (data['ok'] == true ? 'Done.' : '')}'
          : r.displayMessage;
    });
    final open = data['open'];
    if (open is Map && open['kind'] == 'call' && mounted) {
      await _startCall(context, Map<String, Object?>.from(open));
    }
  }

  Future<void> _cancel() async {
    setState(() => _busy = true);
    await KormiApi.call('/ai/action/cancel', {'action_id': _card['id']});
    if (!mounted) return;
    setState(() {
      _busy = false;
      _card = {..._card, 'state': 'cancelled'};
    });
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final preview = [
      for (final row in _list('preview'))
        if (row is List && row.length >= 2) [('${row[0]}'), '${row[1]}'],
    ];
    final missing = [for (final m in _list('missing')) '$m'];
    final warnings = [for (final w in _list('warnings')) '$w'];
    final choices = [
      for (final c in _list('choices'))
        if (c is Map) Map<String, Object?>.from(c),
    ];
    final (label, color, icon) = switch (_state) {
      'ready' => ('Ready to confirm', scheme.primary, Icons.task_alt_rounded),
      'done' => ('Done', Colors.green.shade700, Icons.check_circle_rounded),
      'cancelled' => ('Cancelled', scheme.outline, Icons.block_rounded),
      'failed' => ('Failed', scheme.error, Icons.error_outline_rounded),
      _ => ('Needs details', Colors.orange.shade800, Icons.edit_note_rounded),
    };
    final open = _state == 'draft' || _state == 'ready';

    return Card(
      margin: const EdgeInsets.only(top: 8),
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: BorderSide(color: color.withValues(alpha: 0.5)),
      ),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(12, 10, 12, 8),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(icon, size: 18, color: color),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    '${_card['title'] ?? 'Action'}',
                    style: theme.textTheme.titleSmall,
                  ),
                ),
                Text(
                  label,
                  style: theme.textTheme.labelSmall?.copyWith(color: color),
                ),
              ],
            ),
            if (preview.isNotEmpty) ...[
              const SizedBox(height: 8),
              for (final row in preview)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 2),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      SizedBox(
                        width: 110,
                        child: Text(
                          row[0],
                          style: theme.textTheme.bodySmall?.copyWith(
                            color: scheme.onSurfaceVariant,
                          ),
                        ),
                      ),
                      Expanded(
                        child: Text(row[1], style: theme.textTheme.bodyMedium),
                      ),
                    ],
                  ),
                ),
            ],
            if (open && missing.isNotEmpty) ...[
              const SizedBox(height: 8),
              for (final m in missing)
                _note(theme, Icons.help_outline_rounded, m, scheme.primary),
            ],
            if (open)
              for (final c in choices) ...[
                const SizedBox(height: 6),
                Text('${c['field']}:', style: theme.textTheme.labelMedium),
                const SizedBox(height: 4),
                Wrap(
                  spacing: 6,
                  runSpacing: 4,
                  children: [
                    for (final o in (c['options'] as List? ?? const []))
                      ActionChip(
                        visualDensity: VisualDensity.compact,
                        label: Text('$o'),
                        onPressed: widget.onChoose == null || _busy
                            ? null
                            : () => widget.onChoose!('${c['field']}: $o'),
                      ),
                  ],
                ),
              ],
            if (warnings.isNotEmpty) ...[
              const SizedBox(height: 8),
              for (final w in warnings)
                _note(
                  theme,
                  Icons.warning_amber_rounded,
                  w,
                  Colors.orange.shade800,
                ),
            ],
            if (_message != null && _message!.isNotEmpty) ...[
              const SizedBox(height: 8),
              Text(_message!, style: theme.textTheme.bodyMedium),
            ],
            if (open) ...[
              const SizedBox(height: 6),
              Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  TextButton(
                    onPressed: _busy ? null : _cancel,
                    child: const Text('Cancel'),
                  ),
                  if (_state == 'ready') ...[
                    const SizedBox(width: 6),
                    FilledButton.icon(
                      onPressed: _busy ? null : _confirm,
                      icon: _busy
                          ? const SizedBox(
                              width: 14,
                              height: 14,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Icon(Icons.check_rounded, size: 18),
                      label: const Text('Confirm'),
                    ),
                  ],
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _note(ThemeData theme, IconData icon, String text, Color color) =>
      Padding(
        padding: const EdgeInsets.symmetric(vertical: 2),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(icon, size: 16, color: color),
            const SizedBox(width: 6),
            Expanded(child: Text(text, style: theme.textTheme.bodySmall)),
          ],
        ),
      );
}

/// A confirmed call or meeting: the phone owns the microphone, so it places
/// the call itself — one person in a direct chat, several in a meeting.
Future<void> _startCall(BuildContext context, Map<String, Object?> open) async {
  final video = open['video'] != false;
  final ids = [
    for (final p in (open['partner_ids'] as List? ?? const []))
      if (p is num) p.toInt(),
  ];
  final channelId = open['channel_id'];
  void fail(String text) =>
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

  if (channelId is num) {
    await CallManager.instance.start(
      context,
      channelId: channelId.toInt(),
      name: '${open['name'] ?? 'Meeting'}',
      video: video,
      group: true,
    );
    return;
  }
  if (ids.isEmpty) return fail('Nobody to call.');
  final single = ids.length == 1;
  final r = single
      ? await ChatApi.open(ids.first)
      : await ChatApi.meetingStart(
          name: '${open['name'] ?? ''}',
          partnerIds: ids,
        );
  if (!context.mounted) return;
  if (!r.ok) return fail(r.displayMessage);
  final conversation = ChatConversation.fromJson(r.data);
  ChatStore.instance.upsert(conversation);
  await CallManager.instance.start(
    context,
    channelId: conversation.id,
    name: conversation.name,
    avatar: conversation.avatar,
    video: video,
    group: !single,
  );
}
