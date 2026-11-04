import 'package:material_ui/material_ui.dart';
import 'package:kormi_hr/core/design/kormi_person_avatar.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:intl/intl.dart';

import '../../../../core/const/pagination.dart';
import '../../manager_attendance_form/bloc/attendance_form_bloc.dart';
import '../../manager_attendance_form/page/attendance_form_page.dart';
import 'attendance_browser.dart';
import 'attendance_query.dart';
import '../../../../core/utils/late_text.dart';
import 'package:kormi_hr/core/api/kormi_plane.dart';

/// The attendance list: a summary line with the filter button, the active
/// filters as removable chips, and the grouped (or flat) list below.
class AttendanceBrowserView extends StatelessWidget {
  const AttendanceBrowserView({super.key, required this.browser});

  final AttendanceBrowser browser;

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: browser,
      builder: (context, _) {
        final theme = Theme.of(context);
        final q = browser.query;
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    browser.loading
                        ? q.periodLabel
                        : '${browser.total} records · ${q.periodLabel}',
                    style: theme.textTheme.titleSmall,
                  ),
                ),
                Badge(
                  isLabelVisible: q.activeCount > 0,
                  label: Text('${q.activeCount}'),
                  child: OutlinedButton.icon(
                    onPressed: () => _openSheet(context),
                    icon: const Icon(Icons.tune_rounded, size: 18),
                    label: const Text('Filter & group'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            _ActiveChips(browser: browser),
            const SizedBox(height: 8),
            Expanded(child: _body(context)),
          ],
        );
      },
    );
  }

  Future<void> _openSheet(BuildContext context) async {
    final next = await showModalBottomSheet<AttendanceQuery>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (_) => AttendanceFilterSheet(browser: browser),
    );
    if (next != null) await browser.apply(next);
  }

  Widget _body(BuildContext context) {
    if (browser.loading) {
      return const Center(child: CircularProgressIndicator());
    }
    if (browser.error != null) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(browser.error!),
            const SizedBox(height: 8),
            FilledButton(
              onPressed: browser.reload,
              child: const Text('Try again'),
            ),
          ],
        ),
      );
    }
    final items = _flatten();
    if (items.isEmpty) {
      return RefreshIndicator(
        onRefresh: browser.reload,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          children: const [
            SizedBox(height: 80),
            Center(child: Text('No attendance for these filters')),
          ],
        ),
      );
    }
    return RefreshIndicator(
      onRefresh: browser.reload,
      child: ListView.builder(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.only(bottom: 88),
        itemCount: items.length,
        itemBuilder: (context, i) => items[i].build(context, browser),
      ),
    );
  }

  /// The tree as one scrolling list: a group's header, then — if open — its
  /// children or rows, then a loader that fetches more as it comes on screen.
  List<_Item> _flatten() {
    final out = <_Item>[];
    final groups = browser.groups;
    if (groups == null) {
      for (var i = 0; i < browser.rows.length; i++) {
        out.add(
          _RowItem(
            browser.rows[i],
            0,
            prefetch:
                browser.hasMoreRows &&
                KormiPaging.shouldLoadMore(i, browser.rows.length),
            node: null,
          ),
        );
      }
      if (browser.hasMoreRows) out.add(_MoreItem(null, 0));
      return out;
    }
    void walk(List<AttendanceGroupNode> nodes) {
      for (final n in nodes) {
        out.add(_GroupItem(n));
        if (!n.expanded) continue;
        if (n.loading) {
          out.add(_LoadingItem(n.level + 1));
          continue;
        }
        if (n.children != null) {
          walk(n.children!);
          continue;
        }
        for (var i = 0; i < n.rows.length; i++) {
          out.add(
            _RowItem(
              n.rows[i],
              n.level + 1,
              prefetch:
                  n.hasMoreRows && KormiPaging.shouldLoadMore(i, n.rows.length),
              node: n,
            ),
          );
        }
        if (n.hasMoreRows) out.add(_MoreItem(n, n.level + 1));
      }
    }

    walk(groups);
    return out;
  }
}

abstract class _Item {
  Widget build(BuildContext context, AttendanceBrowser browser);
}

class _GroupItem extends _Item {
  _GroupItem(this.node);
  final AttendanceGroupNode node;

  @override
  Widget build(BuildContext context, AttendanceBrowser browser) {
    final theme = Theme.of(context);
    return Padding(
      padding: EdgeInsets.only(left: 12.0 * node.level, bottom: 6),
      child: Material(
        color: theme.colorScheme.surfaceContainerLow,
        borderRadius: BorderRadius.circular(14),
        child: InkWell(
          borderRadius: BorderRadius.circular(14),
          onTap: () => browser.toggle(node),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
            child: Row(
              children: [
                Icon(
                  node.expanded
                      ? Icons.expand_more_rounded
                      : Icons.chevron_right_rounded,
                ),
                const SizedBox(width: 6),
                if (node.employeeId != null) ...[
                  KormiPersonAvatar(
                    name: node.label,
                    employeeId: node.employeeId,
                    size: 28,
                  ),
                  const SizedBox(width: 8),
                ],
                Expanded(
                  child: Text(
                    node.label,
                    style: theme.textTheme.titleSmall,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 10,
                    vertical: 3,
                  ),
                  decoration: BoxDecoration(
                    color: theme.colorScheme.primary.withValues(alpha: 0.1),
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Text(
                    '${node.count}',
                    style: theme.textTheme.labelMedium?.copyWith(
                      color: theme.colorScheme.primary,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _RowItem extends _Item {
  _RowItem(this.row, this.depth, {required this.prefetch, required this.node});
  final AttendanceRow row;
  final int depth;
  final bool prefetch;
  final AttendanceGroupNode? node;

  @override
  Widget build(BuildContext context, AttendanceBrowser browser) {
    if (prefetch) Future.microtask(() => browser.loadMoreRows(node));
    final theme = Theme.of(context);
    final time = DateFormat('h:mm a');
    final day = DateFormat('EEE d MMM');
    final late = row.lateMinutes ?? 0;
    return Padding(
      padding: EdgeInsets.only(left: 12.0 * depth, bottom: 6),
      child: Material(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(14),
        child: InkWell(
          borderRadius: BorderRadius.circular(14),
          onTap: KormiAccess.usesPortalPlane
              ? null
              : () async {
                  await Navigator.push(
                    context,
                    MaterialPageRoute(
                      builder: (_) => BlocProvider(
                        create: (_) => AttendanceFormBloc(),
                        child: AttendanceFormPage(
                          attendanceId: row.id,
                          workingHours:
                              '${row.workedHours.toStringAsFixed(2)} h',
                        ),
                      ),
                    ),
                  );
                  await browser.reload();
                },
          child: Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: theme.colorScheme.outlineVariant),
            ),
            child: Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        row.employeeName,
                        style: theme.textTheme.bodyLarge?.copyWith(
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        '${row.checkIn == null ? '' : day.format(row.checkIn!)}'
                        ' · ${row.checkIn == null ? '—' : time.format(row.checkIn!)}'
                        ' → ${row.checkOut == null ? 'working' : time.format(row.checkOut!)}',
                        style: theme.textTheme.bodySmall,
                      ),
                    ],
                  ),
                ),
                Column(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    Text(
                      '${row.workedHours.toStringAsFixed(1)} h',
                      style: theme.textTheme.titleSmall,
                    ),
                    if (late > 0)
                      Text(
                        kormiLateText(row.lateActualMinutes ?? 0, late),
                        style: theme.textTheme.labelSmall?.copyWith(
                          color: Colors.orange.shade800,
                        ),
                      ),
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _MoreItem extends _Item {
  _MoreItem(this.node, this.depth);
  final AttendanceGroupNode? node;
  final int depth;

  @override
  Widget build(BuildContext context, AttendanceBrowser browser) {
    final busy = node == null ? browser.loadingMoreRows : node!.loadingMoreRows;
    if (!busy) Future.microtask(() => browser.loadMoreRows(node));
    return const Padding(
      padding: EdgeInsets.symmetric(vertical: 12),
      child: Center(
        child: SizedBox(
          height: 20,
          width: 20,
          child: CircularProgressIndicator(strokeWidth: 2),
        ),
      ),
    );
  }
}

class _LoadingItem extends _Item {
  _LoadingItem(this.depth);
  final int depth;

  @override
  Widget build(BuildContext context, AttendanceBrowser browser) => Padding(
    padding: EdgeInsets.only(left: 12.0 * depth, top: 8, bottom: 12),
    child: const Center(
      child: SizedBox(
        height: 20,
        width: 20,
        child: CircularProgressIndicator(strokeWidth: 2),
      ),
    ),
  );
}

/// What the list is filtered and grouped by, each removable in one tap.
class _ActiveChips extends StatelessWidget {
  const _ActiveChips({required this.browser});
  final AttendanceBrowser browser;

  @override
  Widget build(BuildContext context) {
    final q = browser.query;
    final chips = <Widget>[];

    void add(String label, IconData icon, AttendanceQuery Function() without) {
      chips.add(
        Padding(
          padding: const EdgeInsets.only(right: 6),
          child: InputChip(
            avatar: Icon(icon, size: 16),
            label: Text(label),
            onDeleted: () => browser.apply(without()),
          ),
        ),
      );
    }

    if (q.period != AttendancePeriod.all) {
      add(
        q.periodLabel,
        Icons.date_range_rounded,
        () => q.copy()..period = AttendancePeriod.all,
      );
    }
    for (final f in browser.availableFilters.where(
      (f) => q.filters.contains(f.key),
    )) {
      add(
        f.label,
        Icons.filter_alt_outlined,
        () => q.copy()..filters.remove(f.key),
      );
    }
    for (var i = 0; i < q.custom.length; i++) {
      final c = q.custom[i];
      add(c.label, Icons.rule_rounded, () => q.copy()..custom.removeAt(i));
    }
    for (final key in q.groups) {
      final label = key.startsWith('field:')
          ? browser.fieldLabel(key.substring(6).split(':').first)
          : q.groupLabel(key);
      add(
        'Group: $label',
        Icons.account_tree_outlined,
        () => q.copy()..groups.remove(key),
      );
    }
    if (chips.isEmpty) return const SizedBox.shrink();
    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      child: Row(children: chips),
    );
  }
}

/// Period, ready-made filters, groupings, and custom filters and groups —
/// Odoo's search panel, on a phone.
class AttendanceFilterSheet extends StatefulWidget {
  const AttendanceFilterSheet({super.key, required this.browser});
  final AttendanceBrowser browser;

  @override
  State<AttendanceFilterSheet> createState() => _AttendanceFilterSheetState();
}

class _AttendanceFilterSheetState extends State<AttendanceFilterSheet> {
  late AttendanceQuery draft = widget.browser.query.copy();

  AttendanceBrowser get b => widget.browser;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.85,
      maxChildSize: 0.95,
      builder: (context, controller) => Column(
        children: [
          const SizedBox(height: 8),
          Container(
            width: 40,
            height: 4,
            decoration: BoxDecoration(
              color: theme.colorScheme.outlineVariant,
              borderRadius: BorderRadius.circular(2),
            ),
          ),
          Expanded(
            child: ListView(
              controller: controller,
              padding: const EdgeInsets.fromLTRB(20, 16, 20, 16),
              children: [
                Text('Filter & group', style: theme.textTheme.titleLarge),
                const SizedBox(height: 16),
                _section('PERIOD'),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    for (final p in AttendancePeriod.values)
                      ChoiceChip(
                        label: Text(
                          p == AttendancePeriod.custom &&
                                  draft.period == AttendancePeriod.custom
                              ? draft.periodLabel
                              : p.label,
                        ),
                        selected: draft.period == p,
                        onSelected: (_) => p == AttendancePeriod.custom
                            ? _pickRange()
                            : setState(() => draft.period = p),
                      ),
                  ],
                ),
                const SizedBox(height: 20),
                _section('FILTERS'),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    for (final f in b.availableFilters)
                      FilterChip(
                        label: Text(f.label),
                        selected: draft.filters.contains(f.key),
                        onSelected: (on) => setState(
                          () => on
                              ? draft.filters.add(f.key)
                              : draft.filters.remove(f.key),
                        ),
                      ),
                  ],
                ),
                if (!b.portal) ...[
                  const SizedBox(height: 8),
                  for (var i = 0; i < draft.custom.length; i++)
                    ListTile(
                      dense: true,
                      contentPadding: EdgeInsets.zero,
                      leading: const Icon(Icons.rule_rounded),
                      title: Text(draft.custom[i].label),
                      trailing: IconButton(
                        icon: const Icon(Icons.close_rounded),
                        onPressed: () =>
                            setState(() => draft.custom.removeAt(i)),
                      ),
                    ),
                  Align(
                    alignment: Alignment.centerLeft,
                    child: TextButton.icon(
                      onPressed: _addCustomFilter,
                      icon: const Icon(Icons.add_rounded),
                      label: const Text('Add custom filter'),
                    ),
                  ),
                ],
                const SizedBox(height: 12),
                _section('GROUP BY'),
                Text(
                  'Groups nest in the order you pick them.',
                  style: theme.textTheme.bodySmall,
                ),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    for (final g in b.availableGroups)
                      FilterChip(
                        avatar: draft.groups.contains(g.key)
                            ? CircleAvatar(
                                radius: 10,
                                child: Text(
                                  '${draft.groups.indexOf(g.key) + 1}',
                                  style: const TextStyle(fontSize: 11),
                                ),
                              )
                            : null,
                        showCheckmark: false,
                        label: Text(g.label),
                        selected: draft.groups.contains(g.key),
                        onSelected: (on) => setState(
                          () => on
                              ? draft.groups.add(g.key)
                              : draft.groups.remove(g.key),
                        ),
                      ),
                    for (final key in draft.groups.where(
                      (k) => k.startsWith('field:'),
                    ))
                      InputChip(
                        avatar: CircleAvatar(
                          radius: 10,
                          child: Text(
                            '${draft.groups.indexOf(key) + 1}',
                            style: const TextStyle(fontSize: 11),
                          ),
                        ),
                        label: Text(_customGroupLabel(key)),
                        onDeleted: () =>
                            setState(() => draft.groups.remove(key)),
                      ),
                  ],
                ),
                if (!b.portal)
                  Align(
                    alignment: Alignment.centerLeft,
                    child: TextButton.icon(
                      onPressed: _addCustomGroup,
                      icon: const Icon(Icons.add_rounded),
                      label: const Text('Add custom group'),
                    ),
                  ),
              ],
            ),
          ),
          SafeArea(
            top: false,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 12),
              child: Row(
                children: [
                  TextButton(
                    onPressed: () => setState(() => draft = AttendanceQuery()),
                    child: const Text('Reset'),
                  ),
                  const Spacer(),
                  FilledButton(
                    onPressed: () => Navigator.pop(context, draft),
                    child: const Text('Show results'),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _section(String title) => Padding(
    padding: const EdgeInsets.only(bottom: 8),
    child: Text(
      title,
      style: Theme.of(context).textTheme.labelMedium?.copyWith(
        letterSpacing: 1,
        fontWeight: FontWeight.w700,
      ),
    ),
  );

  String _customGroupLabel(String key) {
    final spec = key.substring(6);
    final parts = spec.split(':');
    final label = b.fieldLabel(parts.first);
    return parts.length > 1 ? '$label (${parts[1]})' : label;
  }

  Future<void> _pickRange() async {
    final now = DateTime.now();
    final picked = await showDateRangePicker(
      context: context,
      firstDate: DateTime(now.year - 10),
      lastDate: DateTime(now.year + 1),
      initialDateRange: draft.customFrom == null
          ? null
          : DateTimeRange(
              start: draft.customFrom!,
              end: draft.customTo ?? draft.customFrom!,
            ),
    );
    if (picked == null) return;
    setState(() {
      draft.period = AttendancePeriod.custom;
      draft.customFrom = picked.start;
      draft.customTo = picked.end;
    });
  }

  Future<void> _addCustomGroup() async {
    final fields = b.groupableFields;
    String? field;
    String granularity = 'month';
    final key = await showDialog<String>(
      context: context,
      builder: (context) => StatefulBuilder(
        builder: (context, set) {
          final type = field == null ? null : b.fields[field]?['type'];
          final dated = type == 'date' || type == 'datetime';
          return AlertDialog(
            title: const Text('Add custom group'),
            content: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                DropdownButtonFormField<String>(
                  isExpanded: true,
                  decoration: const InputDecoration(labelText: 'Field'),
                  items: [
                    for (final f in fields)
                      DropdownMenuItem(
                        value: f.key,
                        child: Text('${f.value['string']}'),
                      ),
                  ],
                  onChanged: (v) => set(() => field = v),
                ),
                if (dated) ...[
                  const SizedBox(height: 12),
                  DropdownButtonFormField<String>(
                    initialValue: granularity,
                    decoration: const InputDecoration(labelText: 'By'),
                    items: const [
                      DropdownMenuItem(value: 'day', child: Text('Day')),
                      DropdownMenuItem(value: 'week', child: Text('Week')),
                      DropdownMenuItem(value: 'month', child: Text('Month')),
                      DropdownMenuItem(
                        value: 'quarter',
                        child: Text('Quarter'),
                      ),
                      DropdownMenuItem(value: 'year', child: Text('Year')),
                    ],
                    onChanged: (v) => set(() => granularity = v ?? 'month'),
                  ),
                ],
              ],
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(context),
                child: const Text('Cancel'),
              ),
              FilledButton(
                onPressed: field == null
                    ? null
                    : () => Navigator.pop(
                        context,
                        'field:$field${dated ? ':$granularity' : ''}',
                      ),
                child: const Text('Add'),
              ),
            ],
          );
        },
      ),
    );
    if (key != null && !draft.groups.contains(key)) {
      setState(() => draft.groups.add(key));
    }
  }

  Future<void> _addCustomFilter() async {
    final condition = await showDialog<CustomCondition>(
      context: context,
      builder: (_) => _CustomFilterDialog(browser: b),
    );
    if (condition != null) setState(() => draft.custom.add(condition));
  }
}

/// Odoo's "Add Custom Filter": a field, an operator that suits its type,
/// and a value.
class _CustomFilterDialog extends StatefulWidget {
  const _CustomFilterDialog({required this.browser});
  final AttendanceBrowser browser;

  @override
  State<_CustomFilterDialog> createState() => _CustomFilterDialogState();
}

class _CustomFilterDialogState extends State<_CustomFilterDialog> {
  String? field;
  String? op;
  final text = TextEditingController();
  DateTime? date;
  Object? choice;

  Map<String, dynamic>? get meta =>
      field == null ? null : widget.browser.fields[field];
  String get type => '${meta?['type'] ?? ''}';

  List<(String, String)> get operators => switch (type) {
    'char' || 'many2one' => [
      ('ilike', 'contains'),
      ('not ilike', 'does not contain'),
      ('=', 'is'),
      ('!=', 'is not'),
    ],
    'selection' => [('=', 'is'), ('!=', 'is not')],
    'boolean' => [('=', 'is')],
    'date' || 'datetime' => [('>=', 'on or after'), ('<', 'before')],
    _ => [
      ('=', 'equals'),
      ('!=', 'not equal'),
      ('>', 'greater than'),
      ('<', 'less than'),
      ('>=', 'at least'),
      ('<=', 'at most'),
    ],
  };

  @override
  void dispose() {
    text.dispose();
    super.dispose();
  }

  (Object?, String)? _value() {
    switch (type) {
      case 'boolean':
        return choice == null
            ? null
            : (choice, choice == true ? 'set' : 'not set');
      case 'selection':
        final options = meta?['selection'];
        if (choice == null || options is! List) return null;
        final hit = options.whereType<List>().firstWhere(
          (o) => o.first == choice,
          orElse: () => [choice, '$choice'],
        );
        return (choice, '${hit[1]}');
      case 'date':
      case 'datetime':
        if (date == null) return null;
        final value = type == 'date'
            ? DateFormat('yyyy-MM-dd').format(date!)
            : DateFormat('yyyy-MM-dd HH:mm:ss').format(date!.toUtc());
        return (value, DateFormat('d MMM yyyy').format(date!));
      case 'integer':
        final n = int.tryParse(text.text.trim());
        return n == null ? null : (n, '$n');
      case 'float':
      case 'monetary':
        final n = double.tryParse(text.text.trim());
        return n == null ? null : (n, text.text.trim());
      default:
        final t = text.text.trim();
        return t.isEmpty ? null : (t, '"$t"');
    }
  }

  @override
  Widget build(BuildContext context) {
    final fields = widget.browser.filterableFields;
    return AlertDialog(
      title: const Text('Add custom filter'),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            DropdownButtonFormField<String>(
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'Field'),
              items: [
                for (final f in fields)
                  DropdownMenuItem(
                    value: f.key,
                    child: Text('${f.value['string']}'),
                  ),
              ],
              onChanged: (v) => setState(() {
                field = v;
                op = operators.first.$1;
                choice = null;
                date = null;
                text.clear();
              }),
            ),
            if (field != null) ...[
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                key: ValueKey('op-$field'),
                initialValue: op,
                decoration: const InputDecoration(labelText: 'Condition'),
                items: [
                  for (final (value, label) in operators)
                    DropdownMenuItem(value: value, child: Text(label)),
                ],
                onChanged: (v) => setState(() => op = v),
              ),
              const SizedBox(height: 12),
              _valueInput(),
            ],
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Cancel'),
        ),
        FilledButton(
          onPressed: () {
            final v = _value();
            if (field == null || op == null || v == null) return;
            Navigator.pop(
              context,
              CustomCondition(
                field: field!,
                fieldLabel: '${meta?['string'] ?? field}',
                operator: op!,
                value: v.$1,
                valueLabel: v.$2,
              ),
            );
          },
          child: const Text('Add'),
        ),
      ],
    );
  }

  Widget _valueInput() {
    switch (type) {
      case 'boolean':
        return DropdownButtonFormField<bool>(
          decoration: const InputDecoration(labelText: 'Value'),
          items: const [
            DropdownMenuItem(value: true, child: Text('Set')),
            DropdownMenuItem(value: false, child: Text('Not set')),
          ],
          onChanged: (v) => setState(() => choice = v),
        );
      case 'selection':
        final options = meta?['selection'];
        return DropdownButtonFormField<Object>(
          isExpanded: true,
          decoration: const InputDecoration(labelText: 'Value'),
          items: [
            if (options is List)
              for (final o in options.whereType<List>())
                DropdownMenuItem(value: o.first, child: Text('${o[1]}')),
          ],
          onChanged: (v) => setState(() => choice = v),
        );
      case 'date':
      case 'datetime':
        return OutlinedButton.icon(
          icon: const Icon(Icons.event_rounded),
          label: Text(
            date == null
                ? 'Pick a date'
                : DateFormat('d MMM yyyy').format(date!),
          ),
          onPressed: () async {
            final now = DateTime.now();
            final picked = await showDatePicker(
              context: context,
              firstDate: DateTime(now.year - 10),
              lastDate: DateTime(now.year + 2),
              initialDate: date ?? now,
            );
            if (picked != null) setState(() => date = picked);
          },
        );
      case 'integer':
      case 'float':
      case 'monetary':
        return TextField(
          controller: text,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: const InputDecoration(labelText: 'Value'),
        );
      default:
        return TextField(
          controller: text,
          decoration: const InputDecoration(labelText: 'Value'),
        );
    }
  }
}
