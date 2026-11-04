import 'package:material_ui/material_ui.dart';
import '../../core/design/kormi_person_avatar.dart';
import '../ai/ai_features.dart';

import '../../core/api/kormi_api.dart';
import '../../core/api/kormi_plane.dart';
import '../../core/design/kormi_tokens.dart';
import '../../core/design/kormi_type.dart';
import '../../core/design/kormi_ui.dart';
import '../../core/design/kormi_widgets.dart';

/// Payslips from whichever payroll this Odoo has.
///
/// Odoo's own payroll is Enterprise only; on Community the ZKTeco / Hikvision
/// suites bring Dot BD payroll. The server picks one (see the Kormi settings)
/// and `/kormi/api/v1/payroll/*` answers in a single shape, so this screen
/// never branches on which one it is — only the heading names it.

String payrollBackendLabel(String? backend) => switch (backend) {
  'native' => 'Odoo Payroll',
  'dotbd' => 'Dot BD Payroll',
  _ => 'Payroll',
};

/// Whole units only — for the three stat slots in a hero panel, where
/// "৳34,600.00" wrapped onto two lines on a phone.
String kormiMoneyShort(Object? value, [Object? currency]) {
  final full = kormiMoney(
    value is num ? value.roundToDouble() : value,
    currency,
  );
  return full.substring(0, full.length - 3);
}

String kormiMoney(Object? value, [Object? currency]) {
  final amount = value is num ? value.toDouble() : 0.0;
  final negative = amount < 0;
  final whole = amount.abs().toStringAsFixed(2).split('.');
  final digits = whole.first;
  final grouped = StringBuffer();
  for (var i = 0; i < digits.length; i++) {
    if (i > 0 && (digits.length - i) % 3 == 0) grouped.write(',');
    grouped.write(digits[i]);
  }
  final symbol = switch (currency) {
    'BDT' => '৳',
    'USD' => r'$',
    'EUR' => '€',
    'GBP' => '£',
    'INR' => '₹',
    null => '',
    _ => '$currency ',
  };
  return '${negative ? '−' : ''}$symbol$grouped.${whole.last}';
}

(String, KormiTone) payslipState(Object? state, [Object? label]) {
  final text = label is String && label.isNotEmpty ? label : '$state';
  return switch (state) {
    'paid' || 'done' => (text, KormiTone.success),
    'partial' || 'partially_paid' => (text, KormiTone.warning),
    'confirmed' || 'verify' => (text, KormiTone.info),
    'cancel' || 'cancelled' => (text, KormiTone.danger),
    _ => (text, KormiTone.neutral),
  };
}

String _period(Map period) {
  final label = period['label'];
  if (label is String && label.isNotEmpty) return label;
  final from = period['from'];
  final to = period['to'];
  if (from == null) return '';
  return to == null || to == from ? '$from' : '$from – $to';
}

class PayrollPage extends StatefulWidget {
  const PayrollPage({super.key});

  @override
  State<PayrollPage> createState() => _PayrollPageState();
}

class _PayrollPageState extends State<PayrollPage> {
  final List<Map<String, dynamic>> _rows = [];
  Map<String, dynamic>? _overview;
  String? _error;
  bool _loading = true;
  int _total = 0;
  String? _state;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load({bool more = false}) async {
    setState(() {
      _loading = true;
      if (!more) _error = null;
    });
    final overview = more ? null : await KormiApi.payrollOverview();
    final page = await KormiApi.payrollPayslips(
      offset: more ? _rows.length : 0,
      state: _state,
    );
    if (!mounted) return;
    setState(() {
      _loading = false;
      if (overview != null && overview.ok) {
        _overview = Map<String, dynamic>.from(overview.data);
      }
      if (!page.ok) {
        _error = page.displayMessage;
        return;
      }
      if (!more) _rows.clear();
      _rows.addAll(page.records.map((e) => Map<String, dynamic>.from(e)));
      final total = page.data['total'];
      _total = total is int ? total : _rows.length;
    });
  }

  @override
  Widget build(BuildContext context) {
    final backend =
        (_overview?['backend'] as String?) ?? KormiAccess.payrollBackend;
    final counts = Map<String, dynamic>.from(
      _overview?['counts'] as Map? ?? {},
    );
    final currency = _overview?['currency'];
    return Scaffold(
      appBar: AppBar(title: Text(payrollBackendLabel(backend))),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
          physics: const AlwaysScrollableScrollPhysics(),
          children: [
            if (_overview != null)
              KormiHeroPanel(
                label: backend == 'native' ? 'ODOO PAYROLL' : 'DOT BD PAYROLL',
                title: kormiMoney(_overview!['net_total'], currency),
                subtitle: 'Net payable across the payslips you can see',
                stats: [
                  KormiHeroStat(
                    value: '${_overview!['total'] ?? 0}',
                    label: 'Payslips',
                  ),
                  KormiHeroStat(
                    value: '${counts['draft'] ?? 0}',
                    label: 'Draft',
                  ),
                  KormiHeroStat(
                    value: '${counts['paid'] ?? counts['done'] ?? 0}',
                    label: 'Paid',
                  ),
                ],
              ),
            const SizedBox(height: KormiSpace.lg),
            _StateFilter(
              value: _state,
              counts: counts,
              onChanged: (value) {
                _state = value;
                _load();
              },
            ),
            const SizedBox(height: KormiSpace.md),
            if (_error != null)
              KormiEmpty(
                icon: Icons.payments_outlined,
                title: 'Payroll unavailable',
                body: _error!,
                action: KormiButton(
                  label: 'Try again',
                  fullWidth: false,
                  onPressed: _load,
                ),
              )
            else if (_loading && _rows.isEmpty)
              const Padding(
                padding: EdgeInsets.all(32),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (_rows.isEmpty)
              const KormiEmpty(
                icon: Icons.receipt_long_outlined,
                title: 'No payslips yet',
                body: 'Payslips you are allowed to see will appear here.',
              )
            else ...[
              for (final row in _rows)
                Padding(
                  padding: const EdgeInsets.only(bottom: KormiSpace.sm),
                  child: PayslipTile(
                    row: row,
                    onTap: () => Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (_) => PayslipPage(
                          payslipId: row['id'] as int,
                          title: '${row['reference'] ?? 'Payslip'}',
                        ),
                      ),
                    ),
                  ),
                ),
              if (_rows.length < _total)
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

class _StateFilter extends StatelessWidget {
  const _StateFilter({
    required this.value,
    required this.counts,
    required this.onChanged,
  });

  final String? value;
  final Map<String, dynamic> counts;
  final ValueChanged<String?> onChanged;

  @override
  Widget build(BuildContext context) {
    final states = <String?>[null, ...counts.keys];
    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      child: Row(
        children: [
          for (final state in states)
            Padding(
              padding: const EdgeInsets.only(right: KormiSpace.xs),
              child: ChoiceChip(
                label: Text(
                  state == null
                      ? 'All'
                      : '${state[0].toUpperCase()}${state.substring(1)}'
                            ' · ${counts[state]}',
                ),
                selected: value == state,
                onSelected: (_) => onChanged(state),
              ),
            ),
        ],
      ),
    );
  }
}

class PayslipTile extends StatelessWidget {
  const PayslipTile({super.key, required this.row, this.onTap});

  final Map<String, dynamic> row;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final employee = row['employee'] is Map ? row['employee']['name'] : null;
    final period = row['period'] is Map ? _period(row['period'] as Map) : '';
    final (label, tone) = payslipState(row['state'], row['state_label']);
    return KormiCard(
      onTap: onTap,
      padding: const EdgeInsets.all(KormiSpace.md),
      child: Row(
        children: [
          if (employee != null) ...[
            KormiPersonAvatar(
              name: '$employee',
              employeeId: (row['employee']['id'] as num?)?.toInt(),
              size: 36,
            ),
            const SizedBox(width: KormiSpace.sm),
          ],
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${employee ?? row['reference'] ?? 'Payslip'}',
                  style: KormiType.bodyStrong(),
                ),
                const SizedBox(height: 2),
                Text(
                  [
                    row['reference'],
                    period,
                  ].where((e) => e != null && '$e'.isNotEmpty).join(' · '),
                  style: KormiType.caption(),
                ),
              ],
            ),
          ),
          Column(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Text(
                kormiMoney(row['net'], row['currency']),
                style: KormiType.bodyStrong(),
              ),
              const SizedBox(height: 4),
              KormiStatusPill(label: label, tone: tone),
            ],
          ),
        ],
      ),
    );
  }
}

enum _LineView { earnings, deductions, all }

class PayslipPage extends StatefulWidget {
  const PayslipPage({super.key, required this.payslipId, required this.title});

  final int payslipId;
  final String title;

  @override
  State<PayslipPage> createState() => _PayslipPageState();
}

class _PayslipPageState extends State<PayslipPage> {
  late Future<KormiResult> _future = KormiApi.payrollPayslip(widget.payslipId);
  _LineView _view = _LineView.earnings;

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(widget.title)),
    body: FutureBuilder<KormiResult>(
      future: _future,
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        final result = snapshot.data!;
        if (!result.ok) {
          return KormiEmpty(
            icon: Icons.receipt_long_outlined,
            title: 'Cannot open this payslip',
            body: result.displayMessage,
            action: KormiButton(
              label: 'Try again',
              fullWidth: false,
              onPressed: () => setState(
                () => _future = KormiApi.payrollPayslip(widget.payslipId),
              ),
            ),
          );
        }
        final slip = Map<String, dynamic>.from(result.data);
        final currency = slip['currency'];
        final lines = [
          for (final line in (slip['lines'] as List? ?? const []))
            Map<String, dynamic>.from(line as Map),
        ];
        final shown = switch (_view) {
          _LineView.earnings =>
            lines.where((l) => l['type'] != 'deduction').toList(),
          _LineView.deductions =>
            lines.where((l) => l['type'] == 'deduction').toList(),
          _LineView.all => lines,
        };
        final attendance = slip['attendance'] is Map
            ? Map<String, dynamic>.from(slip['attendance'] as Map)
            : null;
        final (stateLabel, tone) = payslipState(
          slip['state'],
          slip['state_label'],
        );
        final employee = slip['employee'] is Map
            ? slip['employee']['name']
            : null;
        return ListView(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
          children: [
            KormiHeroPanel(
              label: slip['period'] is Map
                  ? _period(slip['period'] as Map).toUpperCase()
                  : null,
              title: kormiMoney(slip['net'], currency),
              subtitle: employee == null ? 'Net salary' : '$employee · net',
              stats: [
                KormiHeroStat(
                  value: kormiMoneyShort(slip['gross'], currency),
                  label: 'Gross',
                ),
                KormiHeroStat(
                  value: kormiMoneyShort(slip['deductions'], currency),
                  label: 'Deductions',
                ),
                KormiHeroStat(
                  value: kormiMoneyShort(slip['remaining'], currency),
                  label: 'Remaining',
                ),
              ],
              trailing: KormiStatusPill(label: stateLabel, tone: tone),
            ),
            // AI: what the pay is made of and what changed since last time.
            AiPayslipExplain(payslipId: widget.payslipId),
            const SizedBox(height: KormiSpace.lg),
            const KormiGroupLabel('Salary'),
            KormiGroup(
              children: [
                _Line('Basic wage', kormiMoney(slip['basic'], currency)),
                _Line('Gross', kormiMoney(slip['gross'], currency)),
                _Line(
                  'Total deductions',
                  kormiMoney(slip['deductions'], currency),
                ),
                _Line('Net salary', kormiMoney(slip['net'], currency)),
                _Line('Paid', kormiMoney(slip['paid'], currency)),
                if (slip['template'] != null)
                  _Line('Salary template', '${slip['template']}'),
                if (slip['batch'] is Map)
                  _Line('Batch', '${slip['batch']['name']}'),
              ],
            ),
            if (attendance != null && attendance.isNotEmpty) ...[
              const SizedBox(height: KormiSpace.lg),
              const KormiGroupLabel('Attendance behind this payslip'),
              KormiGroup(
                children: [
                  for (final entry in const [
                    ('working_days', 'Working days'),
                    ('present_days', 'Present days'),
                    ('absent_days', 'Absent days'),
                    ('late_count', 'Late count'),
                    ('late_minutes', 'Total late (min)'),
                    ('leave_days', 'Leave days'),
                    ('time_off_days', 'Time off days'),
                    ('public_holidays', 'Public holidays'),
                    ('worked_hours', 'Worked hours'),
                  ])
                    if (attendance.containsKey(entry.$1))
                      _Line(entry.$2, _number(attendance[entry.$1])),
                ],
              ),
            ],
            const SizedBox(height: KormiSpace.lg),
            SegmentedButton<_LineView>(
              segments: const [
                ButtonSegment(
                  value: _LineView.earnings,
                  label: Text('Earnings'),
                ),
                ButtonSegment(
                  value: _LineView.deductions,
                  label: Text('Deductions'),
                ),
                ButtonSegment(value: _LineView.all, label: Text('All lines')),
              ],
              selected: {_view},
              onSelectionChanged: (value) =>
                  setState(() => _view = value.first),
            ),
            const SizedBox(height: KormiSpace.md),
            if (shown.isEmpty)
              const Padding(
                padding: EdgeInsets.all(KormiSpace.lg),
                child: Text('No lines here.'),
              )
            else
              for (final line in shown)
                Padding(
                  padding: const EdgeInsets.only(bottom: KormiSpace.sm),
                  child: KormiCard(
                    padding: const EdgeInsets.all(KormiSpace.md),
                    accent: line['type'] == 'deduction'
                        ? KormiColors.danger
                        : KormiColors.success,
                    child: Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                '${line['name']}',
                                style: KormiType.bodyStrong(),
                              ),
                              if ('${line['note'] ?? ''}'.isNotEmpty ||
                                  '${line['code'] ?? ''}'.isNotEmpty)
                                Text(
                                  [line['code'], line['note']]
                                      .where(
                                        (e) => e != null && '$e'.isNotEmpty,
                                      )
                                      .join(' · '),
                                  style: KormiType.caption(),
                                ),
                            ],
                          ),
                        ),
                        Text(
                          kormiMoney(line['amount'], currency),
                          style: KormiType.bodyStrong(
                            color: line['type'] == 'deduction'
                                ? KormiColors.danger
                                : null,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
          ],
        );
      },
    ),
  );
}

String _number(Object? value) {
  if (value is double) {
    return value == value.roundToDouble()
        ? value.toStringAsFixed(0)
        : value.toStringAsFixed(1);
  }
  return '${value ?? 0}';
}

class _Line extends StatelessWidget {
  const _Line(this.label, this.value);

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(
      horizontal: KormiSpace.md,
      vertical: KormiSpace.sm,
    ),
    child: Row(
      children: [
        Expanded(child: Text(label, style: KormiType.body())),
        Text(value, style: KormiType.bodyStrong()),
      ],
    ),
  );
}
