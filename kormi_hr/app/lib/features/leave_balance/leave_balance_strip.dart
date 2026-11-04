import 'package:material_ui/material_ui.dart';

import '../../core/api/kormi_api.dart';
import '../../core/api/kormi_plane.dart';
import '../../core/design/kormi_tokens.dart';
import '../../core/design/kormi_type.dart';

/// One card per leave type, the way Odoo's own Time Off screen opens:
/// the amount still available in large type, and a tap for how it adds up
/// (allocated, approved, pending, available).
///
/// The figures come from `/kormi/api/v1/leave/balance`, which asks Odoo the
/// same question its web client asks, so they match what HR sees. A type
/// counted in hours reads as hours ("40:00"), one counted in days as days —
/// the old summary assumed days everywhere and only knew two type names.

String leaveAmount(Object? value, String unit) {
  final amount = value is num ? value.toDouble() : 0.0;
  if (unit == 'hour') {
    final negative = amount < 0;
    final abs = amount.abs();
    final hours = abs.truncate();
    final minutes = ((abs - hours) * 60).round();
    final text =
        '${minutes == 60 ? hours + 1 : hours}:'
        '${(minutes == 60 ? 0 : minutes).toString().padLeft(2, '0')}';
    return negative ? '−$text' : text;
  }
  final days = amount == amount.roundToDouble()
      ? amount.toStringAsFixed(0)
      : amount.toStringAsFixed(1);
  return days;
}

String leaveUnitWord(String unit, Object? value) {
  if (unit == 'hour') return 'hours';
  return value is num && value == 1 ? 'day' : 'days';
}

class LeaveBalanceStrip extends StatefulWidget {
  const LeaveBalanceStrip({super.key, this.employeeId, this.onEmpty});

  /// Someone else's balance (a manager looking at their team); null = mine.
  final int? employeeId;

  /// Drawn instead of nothing when the employee has no balances at all.
  final Widget? onEmpty;

  @override
  State<LeaveBalanceStrip> createState() => LeaveBalanceStripState();
}

class LeaveBalanceStripState extends State<LeaveBalanceStrip> {
  late Future<KormiResult> _future = _fetch();

  Future<KormiResult> _fetch() =>
      KormiApi.leaveBalance(employeeId: widget.employeeId);

  /// Called by the screen's pull-to-refresh.
  Future<void> reload() async {
    setState(() {
      _future = _fetch();
    });
    await _future;
  }

  @override
  Widget build(BuildContext context) {
    if (!KormiAccess.hasLeaveBalance) return const SizedBox.shrink();
    return FutureBuilder<KormiResult>(
      future: _future,
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const SizedBox(
            height: 112,
            child: Center(child: CircularProgressIndicator()),
          );
        }
        final result = snapshot.data!;
        final cards = result.ok
            ? [
                for (final card in (result.data['cards'] as List? ?? const []))
                  Map<String, dynamic>.from(card as Map),
              ]
            : const <Map<String, dynamic>>[];
        if (cards.isEmpty) {
          return widget.onEmpty ??
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(KormiSpace.md),
                decoration: BoxDecoration(
                  color: Theme.of(context).colorScheme.surfaceContainerHighest,
                  borderRadius: KormiRadius.allLg,
                ),
                child: Text(
                  result.ok
                      ? 'No time-off balances yet. Allocations made in Odoo '
                            'appear here.'
                      : result.displayMessage,
                  style: KormiType.caption(),
                ),
              );
        }
        return SizedBox(
          height: 118,
          child: ListView.separated(
            scrollDirection: Axis.horizontal,
            itemCount: cards.length,
            separatorBuilder: (_, __) => const SizedBox(width: KormiSpace.sm),
            itemBuilder: (context, i) => LeaveBalanceCard(card: cards[i]),
          ),
        );
      },
    );
  }
}

class LeaveBalanceCard extends StatelessWidget {
  const LeaveBalanceCard({super.key, required this.card});

  final Map<String, dynamic> card;

  @override
  Widget build(BuildContext context) {
    final unit = '${card['unit'] ?? 'day'}';
    final available = card['available'];
    final low = available is num && available <= 0;
    final scheme = Theme.of(context).colorScheme;
    return Material(
      color: low ? KormiColors.surfaceSunk : KormiColors.warningSoft,
      borderRadius: KormiRadius.allLg,
      child: InkWell(
        borderRadius: KormiRadius.allLg,
        onTap: () => showModalBottomSheet<void>(
          context: context,
          showDragHandle: true,
          builder: (_) => _BalanceBreakdown(card: card),
        ),
        child: Container(
          width: 168,
          padding: const EdgeInsets.all(KormiSpace.md),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Text(
                leaveAmount(available, unit),
                style: KormiType.numeric(30, color: scheme.onSurface),
              ),
              const SizedBox(height: 2),
              Text(
                '${card['name']}',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: KormiType.bodyStrong(),
              ),
              Text(
                unit == 'hour' ? 'Hours available' : 'Days available',
                style: KormiType.caption(),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _BalanceBreakdown extends StatelessWidget {
  const _BalanceBreakdown({required this.card});

  final Map<String, dynamic> card;

  @override
  Widget build(BuildContext context) {
    final unit = '${card['unit'] ?? 'day'}';
    Widget row(String label, Object? value, {bool strong = false}) => Padding(
      padding: const EdgeInsets.symmetric(vertical: KormiSpace.xs),
      child: Row(
        children: [
          Expanded(
            child: Text(
              label,
              style: strong ? KormiType.bodyStrong() : KormiType.body(),
            ),
          ),
          Text(
            '${leaveAmount(value, unit)} ${leaveUnitWord(unit, value)}',
            style: KormiType.bodyStrong(),
          ),
        ],
      ),
    );
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text('${card['name']}', style: KormiType.title()),
          const SizedBox(height: KormiSpace.md),
          row('Allocated', card['allocated']),
          row('Approved', card['approved']),
          row('Pending', card['pending']),
          const Divider(),
          row('Available', card['available'], strong: true),
          if (card['expires'] != null) ...[
            const SizedBox(height: KormiSpace.sm),
            Text(
              'Allocation valid until ${card['expires']}',
              style: KormiType.caption(),
            ),
          ],
          if (card['allows_negative'] == true) ...[
            const SizedBox(height: KormiSpace.xs),
            Text('This type may go below zero.', style: KormiType.caption()),
          ],
        ],
      ),
    );
  }
}

/// The team's balances, for managers — portal or internal.
///
/// The server decides who is in the team (the people this manager may see
/// time-off statistics for, plus direct reports) and refuses a plain
/// employee, who only ever sees their own cards.
class TeamBalancesPage extends StatefulWidget {
  const TeamBalancesPage({super.key});

  @override
  State<TeamBalancesPage> createState() => _TeamBalancesPageState();
}

class _TeamBalancesPageState extends State<TeamBalancesPage> {
  final List<Map<String, dynamic>> _rows = [];
  final _search = TextEditingController();
  bool _loading = true;
  String? _error;
  int _total = 0;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  Future<void> _load({bool more = false}) async {
    setState(() {
      _loading = true;
      if (!more) _error = null;
    });
    final result = await KormiApi.leaveBalanceTeam(
      offset: more ? _rows.length : 0,
    );
    if (!mounted) return;
    setState(() {
      _loading = false;
      if (!result.ok) {
        _error = result.displayMessage;
        return;
      }
      if (!more) _rows.clear();
      _rows.addAll(result.records.map((e) => Map<String, dynamic>.from(e)));
      final total = result.data['total'];
      _total = total is int ? total : _rows.length;
    });
  }

  @override
  Widget build(BuildContext context) {
    final query = _search.text.trim().toLowerCase();
    final shown = query.isEmpty
        ? _rows
        : _rows
              .where(
                (r) => '${(r['employee'] as Map?)?['name'] ?? ''}'
                    .toLowerCase()
                    .contains(query),
              )
              .toList();
    return Scaffold(
      appBar: AppBar(title: const Text('Team balances')),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
          physics: const AlwaysScrollableScrollPhysics(),
          children: [
            TextField(
              controller: _search,
              onChanged: (_) => setState(() {}),
              decoration: const InputDecoration(
                prefixIcon: Icon(Icons.search_rounded),
                hintText: 'Search your team',
              ),
            ),
            const SizedBox(height: KormiSpace.md),
            if (_error != null)
              Padding(
                padding: const EdgeInsets.all(KormiSpace.lg),
                child: Text(_error!, style: KormiType.body()),
              )
            else if (_loading && _rows.isEmpty)
              const Padding(
                padding: EdgeInsets.all(32),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (shown.isEmpty)
              Padding(
                padding: const EdgeInsets.all(KormiSpace.lg),
                child: Text(
                  query.isEmpty
                      ? 'Nobody in your team yet.'
                      : 'Nobody matches "$query".',
                  style: KormiType.body(),
                ),
              )
            else ...[
              for (final row in shown) _TeamMemberBalances(row: row),
              if (query.isEmpty && _rows.length < _total)
                TextButton(
                  onPressed: _loading ? null : () => _load(more: true),
                  child: Text(_loading ? 'Loading…' : 'Load more'),
                ),
            ],
          ],
        ),
      ),
    );
  }
}

class _TeamMemberBalances extends StatelessWidget {
  const _TeamMemberBalances({required this.row});

  final Map<String, dynamic> row;

  @override
  Widget build(BuildContext context) {
    final employee = Map<String, dynamic>.from(row['employee'] as Map? ?? {});
    final cards = [
      for (final card in (row['cards'] as List? ?? const []))
        Map<String, dynamic>.from(card as Map),
    ];
    final subtitle = [
      employee['job'],
      employee['department'],
    ].where((e) => e != null && '$e'.isNotEmpty).join(' · ');
    return Padding(
      padding: const EdgeInsets.only(bottom: KormiSpace.lg),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('${employee['name'] ?? ''}', style: KormiType.bodyStrong()),
          if (subtitle.isNotEmpty) Text(subtitle, style: KormiType.caption()),
          const SizedBox(height: KormiSpace.xs),
          if (cards.isEmpty)
            Text('No time-off balances yet.', style: KormiType.caption())
          else
            SizedBox(
              height: 118,
              child: ListView.separated(
                scrollDirection: Axis.horizontal,
                itemCount: cards.length,
                separatorBuilder: (_, __) =>
                    const SizedBox(width: KormiSpace.sm),
                itemBuilder: (_, i) => LeaveBalanceCard(card: cards[i]),
              ),
            ),
        ],
      ),
    );
  }
}
