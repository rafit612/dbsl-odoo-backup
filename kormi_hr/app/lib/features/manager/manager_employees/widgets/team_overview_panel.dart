import 'package:fl_chart/fl_chart.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_bloc/flutter_bloc.dart';

import '../../../../core/api/kormi_api.dart';
import '../../manager_employee_form/bloc/employee_form_bloc.dart';
import '../../manager_employee_form/page/employee_form_page.dart';

const _palette = [
  Color(0xFF3B82F6),
  Color(0xFF8B5CF6),
  Color(0xFFF59E0B),
  Color(0xFF10B981),
  Color(0xFFEF4444),
  Color(0xFF0EA5B7),
  Color(0xFFEC4899),
  Color(0xFF6366F1),
  Color(0xFF84CC16),
];

Color _nameColor(String name) =>
    _palette[name.codeUnits.fold<int>(0, (a, b) => a + b) % _palette.length];

String _initials(String name) => name
    .trim()
    .split(RegExp(r'\s+'))
    .where((p) => p.isNotEmpty)
    .take(2)
    .map((p) => p[0].toUpperCase())
    .join();

Widget _avatar(String name, {double size = 28}) => CircleAvatar(
  radius: size / 2,
  backgroundColor: _nameColor(name),
  child: Text(
    _initials(name),
    style: TextStyle(
      color: Colors.white,
      fontSize: size * 0.38,
      fontWeight: FontWeight.w700,
    ),
  ),
);

/// The top of the Team tab: people by department, and employment status and
/// gender as donuts — the layout the owner picked.
class TeamOverviewPanel extends StatefulWidget {
  const TeamOverviewPanel({super.key});

  @override
  State<TeamOverviewPanel> createState() => _TeamOverviewPanelState();
}

class _TeamOverviewPanelState extends State<TeamOverviewPanel> {
  // The panel is a list row, so it is rebuilt whenever it scrolls back into
  // view; keep the last answer for a minute rather than asking again.
  static Map<String, Object?>? _cache;
  static DateTime? _cachedAt;

  Map<String, Object?>? _data = _cache;

  @override
  void initState() {
    super.initState();
    final fresh =
        _cachedAt != null &&
        DateTime.now().difference(_cachedAt!) < const Duration(minutes: 1);
    if (!fresh) _load();
  }

  Future<void> _load() async {
    final result = await KormiApi.teamOverview();
    if (!result.ok) return;
    _cache = result.data;
    _cachedAt = DateTime.now();
    if (mounted) setState(() => _data = result.data);
  }

  List<Map<String, Object?>> _list(Object? raw) => (raw as List? ?? const [])
      .whereType<Map>()
      .map((e) => Map<String, Object?>.from(e))
      .toList();

  @override
  Widget build(BuildContext context) {
    final data = _data;
    if (data == null) return const SizedBox.shrink();
    final departments = _list(data['departments']);
    final employment = _list(data['employment']);
    final gender = _list(data['gender']);
    final total = (data['total'] as num?)?.toInt() ?? 0;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        LayoutBuilder(
          builder: (context, box) {
            final columns = box.maxWidth >= 700 ? 3 : 2;
            final width = (box.maxWidth - 10 * (columns - 1)) / columns;
            return Wrap(
              spacing: 10,
              runSpacing: 10,
              children: [
                for (var i = 0; i < departments.length; i++)
                  SizedBox(
                    width: width,
                    child: _DepartmentCard(
                      department: departments[i],
                      people: _list(departments[i]['people']),
                      color: _palette[i % _palette.length],
                    ),
                  ),
              ],
            );
          },
        ),
        if (employment.isNotEmpty)
          _DonutCard(
            title: 'Employment status',
            rows: employment,
            total: total,
          ),
        if (gender.isNotEmpty)
          _DonutCard(title: 'Gender', rows: gender, total: total),
        const SizedBox(height: 8),
      ],
    );
  }
}

class _DepartmentCard extends StatelessWidget {
  const _DepartmentCard({
    required this.department,
    required this.people,
    required this.color,
  });

  final Map<String, Object?> department;
  final List<Map<String, Object?>> people;
  final Color color;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final shown = people.take(5).toList();
    final more = people.length - shown.length;
    return Material(
      color: theme.colorScheme.surface,
      borderRadius: BorderRadius.circular(16),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: () => Navigator.push(
          context,
          MaterialPageRoute(
            builder: (_) => _DepartmentPage(
              title: '${department['name']} (${people.length})',
              people: people,
            ),
          ),
        ),
        child: Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(16),
            border: Border.all(
              color: color.withValues(alpha: 0.75),
              width: 1.5,
            ),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                '${department['name']} (${people.length})',
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: theme.textTheme.labelLarge,
              ),
              const SizedBox(height: 10),
              Wrap(
                spacing: 4,
                runSpacing: 4,
                children: [
                  for (final p in shown) _avatar('${p['name']}'),
                  if (more > 0)
                    CircleAvatar(
                      radius: 14,
                      backgroundColor: color.withValues(alpha: 0.15),
                      child: Text(
                        '+$more',
                        style: TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.w700,
                          color: color,
                        ),
                      ),
                    ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _DonutCard extends StatefulWidget {
  const _DonutCard({
    required this.title,
    required this.rows,
    required this.total,
  });
  final String title;
  final List<Map<String, Object?>> rows;
  final int total;

  @override
  State<_DonutCard> createState() => _DonutCardState();
}

class _DonutCardState extends State<_DonutCard> {
  bool _open = true;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final total = widget.rows.fold<int>(
      0,
      (s, r) => s + ((r['count'] as num?)?.toInt() ?? 0),
    );
    return Container(
      margin: const EdgeInsets.only(top: 12),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: theme.colorScheme.outlineVariant),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          InkWell(
            onTap: () => setState(() => _open = !_open),
            child: Row(
              children: [
                Expanded(
                  child: Text(widget.title, style: theme.textTheme.titleSmall),
                ),
                Icon(
                  _open
                      ? Icons.keyboard_arrow_up_rounded
                      : Icons.keyboard_arrow_down_rounded,
                ),
              ],
            ),
          ),
          if (_open) ...[
            const SizedBox(height: 12),
            Row(
              children: [
                SizedBox(
                  width: 120,
                  height: 120,
                  child: Stack(
                    alignment: Alignment.center,
                    children: [
                      PieChart(
                        PieChartData(
                          sectionsSpace: 2,
                          centerSpaceRadius: 38,
                          startDegreeOffset: -90,
                          sections: [
                            for (var i = 0; i < widget.rows.length; i++)
                              PieChartSectionData(
                                value: ((widget.rows[i]['count'] as num?) ?? 0)
                                    .toDouble(),
                                color: _palette[i % _palette.length],
                                radius: 14,
                                showTitle: false,
                              ),
                          ],
                        ),
                      ),
                      Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Text(
                            '$total',
                            style: theme.textTheme.titleLarge?.copyWith(
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                          Text('People', style: theme.textTheme.labelSmall),
                        ],
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 16),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      for (var i = 0; i < widget.rows.length; i++)
                        Padding(
                          padding: const EdgeInsets.symmetric(vertical: 3),
                          child: Row(
                            children: [
                              Container(
                                width: 10,
                                height: 10,
                                decoration: BoxDecoration(
                                  color: _palette[i % _palette.length],
                                  borderRadius: BorderRadius.circular(3),
                                ),
                              ),
                              const SizedBox(width: 8),
                              Expanded(
                                child: Text(
                                  '${widget.rows[i]['label']}',
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: theme.textTheme.bodySmall,
                                ),
                              ),
                              Text(
                                '${total == 0 ? 0 : ((widget.rows[i]['count'] as num) * 100 / total).round()}%'
                                '  (${widget.rows[i]['count']})',
                                style: theme.textTheme.labelSmall,
                              ),
                            ],
                          ),
                        ),
                    ],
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

class _DepartmentPage extends StatelessWidget {
  const _DepartmentPage({required this.title, required this.people});
  final String title;
  final List<Map<String, Object?>> people;

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(title)),
    body: ListView.separated(
      padding: const EdgeInsets.symmetric(vertical: 8),
      itemCount: people.length,
      separatorBuilder: (_, __) => const Divider(height: 1, indent: 72),
      itemBuilder: (context, i) {
        final p = people[i];
        return ListTile(
          leading: _avatar('${p['name']}', size: 44),
          title: Text(
            '${p['name']}',
            style: const TextStyle(fontWeight: FontWeight.w600),
          ),
          subtitle: '${p['job']}'.isEmpty ? null : Text('${p['job']}'),
          trailing: const Icon(Icons.chevron_right_rounded),
          onTap: () => Navigator.push(
            context,
            MaterialPageRoute(
              builder: (_) => BlocProvider(
                create: (_) => EmployeeFormBloc(),
                child: EmployeeFormPage(
                  employeeId: (p['id'] as num).toInt(),
                  employeeName: '${p['name']}',
                ),
              ),
            ),
          ),
        );
      },
    ),
  );
}
