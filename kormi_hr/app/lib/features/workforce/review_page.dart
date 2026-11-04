import 'package:material_ui/material_ui.dart';

import '../../core/api/kormi_api.dart';
import '../../core/utils/kormi_time.dart';
import '../../core/design/kormi_tokens.dart';
import '../../core/design/kormi_widgets.dart';

/// Punches the attendance suite flagged for HR (auto-closed, duplicates,
/// off-schedule…). The server decides what is listed and whether this person
/// may approve or correct; the page only shows what it is given.
class ReviewPage extends StatefulWidget {
  const ReviewPage({super.key});

  @override
  State<ReviewPage> createState() => _ReviewPageState();
}

class _ReviewPageState extends State<ReviewPage> {
  String _state = 'pending';
  bool _loading = true;
  KormiResult? _result;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    final result = await KormiApi.reviewList(state: _state);
    if (!mounted) return;
    setState(() {
      _result = result;
      _loading = false;
    });
  }

  Future<void> _act(
    Map row,
    String action, {
    String? checkIn,
    String? checkOut,
  }) async {
    final result = await KormiApi.reviewAct(
      row['id'] as int,
      action,
      checkIn: checkIn,
      checkOut: checkOut,
    );
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          result.ok
              ? (action == 'approve'
                    ? 'Approved as recorded'
                    : 'Attendance corrected')
              : result.message ?? 'Could not update this attendance.',
        ),
      ),
    );
    if (result.ok) _load();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Attendance review'),
        actions: [
          IconButton(
            tooltip: 'Refresh',
            icon: const Icon(Icons.refresh_rounded),
            onPressed: _loading ? null : _load,
          ),
        ],
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
            child: Wrap(
              spacing: 8,
              children: [
                for (final option in const [
                  ('pending', 'Pending'),
                  ('approved', 'Approved'),
                  ('corrected', 'Corrected'),
                ])
                  ChoiceChip(
                    label: Text(option.$2),
                    selected: _state == option.$1,
                    onSelected: (_) {
                      _state = option.$1;
                      _load();
                    },
                  ),
              ],
            ),
          ),
          if (_loading) const LinearProgressIndicator(minHeight: 2),
          Expanded(child: _body()),
        ],
      ),
    );
  }

  Widget _body() {
    final result = _result;
    if (result == null) return const SizedBox();
    if (!result.ok) {
      return KormiEmpty(
        icon: Icons.fact_check_outlined,
        title: 'Review unavailable',
        body: result.message ?? 'Unable to load attendance review.',
      );
    }
    final rows = (result.data['records'] as List? ?? []).cast<Map>();
    final canAct = result.data['can_act'] == true;
    if (rows.isEmpty) {
      return KormiEmpty(
        icon: Icons.task_alt_rounded,
        title: _state == 'pending' ? 'Nothing to review' : 'No records',
        body: _state == 'pending'
            ? 'Flagged punches appear here for HR to check.'
            : 'Reviewed punches will be listed here.',
      );
    }
    return ListView.separated(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
      itemCount: rows.length,
      separatorBuilder: (_, _) => const SizedBox(height: 10),
      itemBuilder: (context, i) => _ReviewCard(
        row: rows[i],
        canAct: canAct && _state == 'pending',
        onApprove: () => _act(rows[i], 'approve'),
        onCorrect: () => _correct(rows[i]),
      ),
    );
  }

  Future<void> _correct(Map row) async {
    final checkIn = _local(row['check_in']);
    final checkOut = _local(row['check_out']) ?? checkIn;
    if (checkIn == null) return;
    final newIn = await _pick(context, 'Check-in time', checkIn);
    if (newIn == null || !mounted) return;
    final newOut = await _pick(context, 'Check-out time', checkOut ?? newIn);
    if (newOut == null || !mounted) return;
    if (!newOut.isAfter(newIn)) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Check-out must be after check-in.')),
      );
      return;
    }
    await _act(row, 'correct', checkIn: _utc(newIn), checkOut: _utc(newOut));
  }
}

DateTime? _local(Object? server) {
  if (server is! String || server.isEmpty) return null;
  return DateTime.tryParse('${server.replaceFirst(' ', 'T')}Z')?.toLocal();
}

String _utc(DateTime local) {
  final u = local.toUtc();
  String two(int v) => v.toString().padLeft(2, '0');
  return '${u.year}-${two(u.month)}-${two(u.day)} ${two(u.hour)}:${two(u.minute)}:00';
}

String _show(Object? server) {
  final local = _local(server);
  return local == null ? '—' : kormiShortDateTime(local);
}

Future<DateTime?> _pick(
  BuildContext context,
  String title,
  DateTime initial,
) async {
  final day = await showDatePicker(
    context: context,
    helpText: title,
    initialDate: initial,
    firstDate: initial.subtract(const Duration(days: 60)),
    lastDate: DateTime.now().add(const Duration(days: 1)),
  );
  if (day == null || !context.mounted) return null;
  final time = await showTimePicker(
    context: context,
    helpText: title,
    initialTime: TimeOfDay.fromDateTime(initial),
  );
  if (time == null) return null;
  return DateTime(day.year, day.month, day.day, time.hour, time.minute);
}

class _ReviewCard extends StatelessWidget {
  const _ReviewCard({
    required this.row,
    required this.canAct,
    required this.onApprove,
    required this.onCorrect,
  });

  final Map row;
  final bool canAct;
  final VoidCallback onApprove;
  final VoidCallback onCorrect;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final reason = '${row['reason_label'] ?? ''}';
    final note = '${row['note'] ?? ''}';
    final reviewedBy = '${row['reviewed_by'] ?? ''}';
    return KormiCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  '${row['employee_name']}',
                  style: theme.textTheme.titleSmall,
                ),
              ),
              if (reason.isNotEmpty)
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 8,
                    vertical: 3,
                  ),
                  decoration: BoxDecoration(
                    color: KormiColors.danger.withValues(alpha: 0.08),
                    borderRadius: BorderRadius.circular(20),
                  ),
                  child: Text(
                    reason,
                    style: theme.textTheme.labelSmall?.copyWith(
                      color: KormiColors.danger,
                    ),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            'In ${_show(row['check_in'])}  ·  Out ${_show(row['check_out'])}',
            style: theme.textTheme.bodyMedium,
          ),
          if (note.isNotEmpty) ...[
            const SizedBox(height: 4),
            Text(note, style: theme.textTheme.bodySmall),
          ],
          if (reviewedBy.isNotEmpty) ...[
            const SizedBox(height: 4),
            Text(
              'Reviewed by $reviewedBy · ${_show(row['reviewed_on'])}',
              style: theme.textTheme.bodySmall,
            ),
          ],
          if (canAct) ...[
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    icon: const Icon(Icons.edit_calendar_outlined),
                    label: const Text('Correct'),
                    onPressed: onCorrect,
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: FilledButton.icon(
                    icon: const Icon(Icons.check_rounded),
                    label: const Text('Approve'),
                    onPressed: onApprove,
                  ),
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}
