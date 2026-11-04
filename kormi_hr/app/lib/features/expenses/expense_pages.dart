import 'dart:async';
import 'dart:convert';

import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';
import 'package:image_picker/image_picker.dart';
import 'package:intl/intl.dart';

import '../../core/api/kormi_api.dart';
import '../../core/api/kormi_plane.dart';
import '../../core/design/kormi_odoo_search.dart';
import '../ai/ai_features.dart';
import '../../core/design/kormi_person_avatar.dart';
import '../../core/design/kormi_tokens.dart';
import '../../core/design/kormi_widgets.dart';

/// Expenses for internal users, the Odoo 20 way on every Odoo: write one
/// expense, add the receipt, submit it; approvers approve or refuse each one.
///
/// Everything goes through `/kormi/api/v1/expenses/*`, which runs with the
/// person's own Odoo rights (Team Approver / All Approver / Administrator)
/// and hides the Odoo 18 expense reports. Portal users never get here.

String kormiMoney(Object? amount, [String? symbol]) {
  final value = amount is num ? amount : 0;
  final text = NumberFormat('#,##0.##').format(value);
  return symbol == null || symbol.isEmpty ? text : '$symbol $text';
}

String? _name(Object? ref) => ref is Map ? '${ref['name'] ?? ''}' : null;

(String, KormiTone) expenseStatus(Object? state) => switch (state) {
  'draft' => ('Draft', KormiTone.neutral),
  'submitted' => ('Submitted', KormiTone.info),
  'approved' => ('Approved', KormiTone.success),
  'posted' => ('Posted', KormiTone.success),
  'in_payment' => ('In payment', KormiTone.success),
  'paid' => ('Paid', KormiTone.success),
  'refused' => ('Refused', KormiTone.danger),
  _ => ('$state', KormiTone.neutral),
};

String _symbol(Map<String, Object?> row) {
  final c = row['currency'];
  return c is Map ? '${c['symbol'] ?? c['name'] ?? ''}' : '';
}

void _snack(BuildContext context, String text) =>
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

// ─────────────────────────────────────────────────────────────────────────────
// List
// ─────────────────────────────────────────────────────────────────────────────

class ExpensesPage extends StatefulWidget {
  const ExpensesPage({super.key, this.tab = 'mine', this.state});

  /// Tab to open on: 'mine' | 'to_approve' | 'all' (dashboard tiles).
  final String tab;

  /// Open filtered: 'draft' | 'submitted' | 'to_pay' | 'done'.
  final String? state;

  @override
  State<ExpensesPage> createState() => _ExpensesPageState();
}

class _ExpensesPageState extends State<ExpensesPage> {
  final _mineKey = GlobalKey<_ExpenseListState>();
  final _queueKey = GlobalKey<_ExpenseListState>();

  // Odoo's search view for expenses, from the server (it differs per version).
  late final Future<KormiResult> _meta = KormiApi.expensesMeta();

  Future<void> _new() async {
    final saved = await Navigator.push<bool>(
      context,
      MaterialPageRoute(builder: (_) => const ExpenseFormPage()),
    );
    if (saved == true) _mineKey.currentState?.reload();
  }

  /// A dashboard tile's narrowing, as the Odoo filter it matches — or, where
  /// Odoo has none, a removable chip.
  OdooSearchState _initial(String scope) {
    final state = scope == widget.tab ? widget.state : null;
    return switch (state) {
      'draft' => OdooSearchState(filters: {'draft'}),
      'submitted' => OdooSearchState(filters: {'submitted'}),
      'to_pay' => OdooSearchState(
        preset: 'to_pay',
        presetLabel: 'Approved, unpaid',
      ),
      'done' => OdooSearchState(preset: 'done', presetLabel: 'Paid & refused'),
      _ => OdooSearchState(),
    };
  }

  @override
  Widget build(BuildContext context) {
    // A portal manager only reads: the team's expenses, nothing to file.
    final tabs = KormiAccess.expensesReadOnly
        ? const <(String, String)>[('all', 'Team')]
        : <(String, String)>[
            ('mine', 'Mine'),
            if (KormiAccess.canApproveExpenses) ('to_approve', 'To approve'),
            if (KormiAccess.canSeeAllExpenses) ('all', 'All'),
          ];
    final fab = KormiAccess.canUseExpenses
        ? FloatingActionButton.extended(
            onPressed: _new,
            icon: const Icon(Icons.add_rounded),
            label: const Text('New expense'),
          )
        : null;
    final body = FutureBuilder<KormiResult>(
      future: _meta,
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        final spec = OdooSearchSpec.fromJson(snapshot.data?.data['search']);
        Widget list(String scope) => _ExpenseList(
          key: switch (scope) {
            'mine' => _mineKey,
            'to_approve' => _queueKey,
            _ => null,
          },
          scope: scope,
          spec: spec,
          search: _initial(scope),
        );
        if (tabs.length == 1) return list(tabs.first.$1);
        return TabBarView(children: [for (final t in tabs) list(t.$1)]);
      },
    );
    if (tabs.length == 1) {
      return Scaffold(
        appBar: AppBar(
          title: Text(
            KormiAccess.expensesReadOnly ? 'Team expenses' : 'Expenses',
          ),
        ),
        floatingActionButton: fab,
        body: body,
      );
    }
    final index = tabs.indexWhere((t) => t.$1 == widget.tab);
    return DefaultTabController(
      length: tabs.length,
      initialIndex: index < 0 ? 0 : index,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('Expenses'),
          bottom: TabBar(tabs: [for (final t in tabs) Tab(text: t.$2)]),
        ),
        floatingActionButton: fab,
        body: body,
      ),
    );
  }
}

class _ExpenseList extends StatefulWidget {
  const _ExpenseList({
    super.key,
    required this.scope,
    required this.spec,
    required this.search,
  });

  final String scope;
  final OdooSearchSpec spec;
  final OdooSearchState search;

  @override
  State<_ExpenseList> createState() => _ExpenseListState();
}

class _ExpenseListState extends State<_ExpenseList>
    with AutomaticKeepAliveClientMixin {
  late final OdooSearchState _search = widget.search;
  late Future<KormiResult> _future = _load();
  final List<Map<String, Object?>> _more = [];
  bool _loadingMore = false;

  @override
  bool get wantKeepAlive => true;

  Future<KormiResult> _load({int offset = 0}) => KormiApi.expensesList(
    scope: widget.scope,
    state: _search.preset,
    search: _search.toParams(),
    groupBy: _search.groupBy,
    offset: offset,
  );

  Future<void> reload() async {
    setState(() {
      _more.clear();
      _future = _load();
    });
    await _future;
  }

  Future<void> _loadMore(int loaded) async {
    setState(() => _loadingMore = true);
    final next = await _load(offset: loaded);
    if (!mounted) return;
    setState(() {
      _loadingMore = false;
      if (next.ok) _more.addAll(_rows(next));
    });
  }

  List<Map<String, Object?>> _rows(KormiResult result) =>
      (result.data['expenses'] as List? ?? const [])
          .whereType<Map>()
          .map((e) => Map<String, Object?>.from(e))
          .toList();

  Future<List<Map<String, Object?>>> _groupRows(
    Object? value,
    int offset,
  ) async {
    final result = await KormiApi.expensesList(
      scope: widget.scope,
      state: _search.preset,
      search: _search.toParams(),
      groupBy: _search.groupBy,
      groupValue: value,
      openGroup: true,
      offset: offset,
    );
    return result.ok ? _rows(result) : const [];
  }

  Future<void> _open(Map<String, Object?> row) async {
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => ExpenseDetailPage(expenseId: row['id'] as int),
      ),
    );
    if (mounted) reload();
  }

  Widget _tile(Map<String, Object?> row) => ExpenseTile(
    row: row,
    showEmployee: widget.scope != 'mine',
    onTap: () => _open(row),
  );

  @override
  Widget build(BuildContext context) {
    super.build(context);
    final queue = widget.scope == 'to_approve';
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
          child: OdooSearchBar(
            spec: widget.spec,
            state: _search,
            scope: widget.scope,
            hint: 'Search expenses',
            onChanged: reload,
            aiTarget: 'expenses',
          ),
        ),
        Expanded(
          child: FutureBuilder<KormiResult>(
            future: _future,
            builder: (context, snapshot) {
              if (snapshot.connectionState != ConnectionState.done) {
                return const Center(child: CircularProgressIndicator());
              }
              final result = snapshot.data!;
              if (!result.ok) {
                return KormiEmpty(
                  icon: Icons.receipt_long_outlined,
                  title: 'Expenses unavailable',
                  body: result.displayMessage,
                );
              }
              final groups = (result.data['groups'] as List? ?? const [])
                  .whereType<Map>()
                  .map((e) => Map<String, Object?>.from(e))
                  .toList();
              final rows = [..._rows(result), ..._more];
              final total = result.data['count'] as num? ?? rows.length;
              final symbol = '${result.data['currency'] ?? ''}';
              final empty = result.data.containsKey('groups')
                  ? groups.isEmpty
                  : rows.isEmpty;
              return RefreshIndicator(
                onRefresh: reload,
                child: ListView(
                  padding: const EdgeInsets.fromLTRB(16, 8, 16, 96),
                  physics: const AlwaysScrollableScrollPhysics(),
                  children: [
                    if (empty)
                      Padding(
                        padding: const EdgeInsets.only(top: 48),
                        child: KormiEmpty(
                          icon: queue
                              ? Icons.task_alt_rounded
                              : Icons.receipt_long_outlined,
                          title: _search.active
                              ? 'No matching expenses'
                              : queue
                              ? 'Nothing to approve'
                              : 'No expenses yet',
                          body: _search.active
                              ? 'Change the search or the filters.'
                              : queue
                              ? 'Expenses your team submits appear here.'
                              : 'Tap "New expense" and add the receipt.',
                        ),
                      ),
                    for (final g in groups)
                      OdooGroupTile(
                        key: ValueKey('${_search.groupBy}:${g['value']}'),
                        group: g,
                        trailing: kormiMoney(g['total_amount'], symbol),
                        leading:
                            _search.groupBy == 'employee' && g['value'] is num
                            ? KormiPersonAvatar(
                                name: '${g['label']}',
                                employeeId: (g['value'] as num).toInt(),
                                size: 36,
                              )
                            : null,
                        load: (offset) => _groupRows(g['value'], offset),
                        rowBuilder: _tile,
                      ),
                    for (final row in rows) ...[
                      _tile(row),
                      const SizedBox(height: KormiSpace.xs),
                    ],
                    if (groups.isEmpty && rows.length < total)
                      Center(
                        child: TextButton(
                          onPressed: _loadingMore
                              ? null
                              : () => _loadMore(rows.length),
                          child: Text(
                            _loadingMore
                                ? 'Loading…'
                                : 'Load more (${rows.length} of $total)',
                          ),
                        ),
                      ),
                  ],
                ),
              );
            },
          ),
        ),
      ],
    );
  }
}

class ExpenseTile extends StatelessWidget {
  const ExpenseTile({
    super.key,
    required this.row,
    this.onTap,
    this.showEmployee = false,
  });

  final Map<String, Object?> row;
  final VoidCallback? onTap;
  final bool showEmployee;

  @override
  Widget build(BuildContext context) {
    final (label, tone) = expenseStatus(row['state']);
    final sub = [
      if (showEmployee) _name(row['employee']),
      _name(row['category']),
      row['date'],
    ].whereType<Object>().where((e) => '$e'.isNotEmpty).join(' · ');
    return KormiCard(
      padding: const EdgeInsets.all(KormiSpace.md),
      onTap: onTap,
      child: Row(
        children: [
          if (showEmployee && row['employee'] is Map) ...[
            KormiPersonAvatar(
              name: _name(row['employee']) ?? '',
              employeeId: (row['employee'] as Map)['id'] as int?,
              size: 36,
            ),
            const SizedBox(width: KormiSpace.sm),
          ],
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${row['name'] ?? ''}',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.titleSmall,
                ),
                const SizedBox(height: 2),
                Text(
                  sub,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.bodySmall,
                ),
                if (row['over_limit'] == true ||
                    (row['duplicates'] as num? ?? 0) > 0)
                  Padding(
                    padding: const EdgeInsets.only(top: 4),
                    child: Text(
                      row['over_limit'] == true
                          ? 'Above the job position limit'
                          : 'Possible duplicate',
                      style: const TextStyle(
                        color: KormiColors.warning,
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(width: KormiSpace.sm),
          Column(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Text(
                kormiMoney(row['total'], _symbol(row)),
                style: Theme.of(context).textTheme.titleSmall,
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

// ─────────────────────────────────────────────────────────────────────────────
// Form
// ─────────────────────────────────────────────────────────────────────────────

/// Pick a receipt: camera, gallery or a file (PDF). Returns {name, data,
/// mimetype} ready for the server, or null.
Future<Map<String, Object?>?> pickKormiDocument(BuildContext context) async {
  final source = await showModalBottomSheet<String>(
    context: context,
    builder: (context) => SafeArea(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          ListTile(
            leading: const Icon(Icons.photo_camera_outlined),
            title: const Text('Take a photo'),
            onTap: () => Navigator.pop(context, 'camera'),
          ),
          ListTile(
            leading: const Icon(Icons.photo_library_outlined),
            title: const Text('Choose a photo'),
            onTap: () => Navigator.pop(context, 'gallery'),
          ),
          ListTile(
            leading: const Icon(Icons.picture_as_pdf_outlined),
            title: const Text('Choose a file (PDF)'),
            onTap: () => Navigator.pop(context, 'file'),
          ),
        ],
      ),
    ),
  );
  if (source == null) return null;
  if (source == 'file') {
    final file = await FilePicker.pickFile(
      type: FileType.custom,
      allowedExtensions: const ['pdf', 'jpg', 'jpeg', 'png'],
    );
    if (file == null) return null;
    final bytes = await file.readAsBytes();
    final ext = (file.extension ?? '').toLowerCase();
    return {
      'name': file.name,
      'data': base64Encode(bytes),
      'mimetype': ext == 'pdf'
          ? 'application/pdf'
          : 'image/${ext == 'jpg' ? 'jpeg' : ext}',
    };
  }
  final image = await ImagePicker().pickImage(
    source: source == 'camera' ? ImageSource.camera : ImageSource.gallery,
    maxWidth: 1800,
    imageQuality: 75,
  );
  if (image == null) return null;
  final bytes = await image.readAsBytes();
  return {
    'name': image.name,
    'data': base64Encode(bytes),
    'mimetype': 'image/jpeg',
  };
}

class ExpenseFormPage extends StatefulWidget {
  const ExpenseFormPage({super.key, this.existing});

  /// A draft to edit (a row from the server).
  final Map<String, Object?>? existing;

  @override
  State<ExpenseFormPage> createState() => _ExpenseFormPageState();
}

class _ExpenseFormPageState extends State<ExpenseFormPage> {
  late Future<KormiResult> _meta = KormiApi.expensesMeta();
  final _name = TextEditingController();
  final _amount = TextEditingController();
  final _notes = TextEditingController();
  int? _category;
  int? _currency;
  String? _paidBy;
  DateTime _date = DateTime.now();
  final List<Map<String, Object?>> _receipts = [];
  bool _busy = false;

  // The rest of Odoo's expense form: who it is for, who approves it, the
  // vendor and included taxes. {id, name}; null = leave Odoo's default.
  Map<String, Object?>? _employee;
  Map<String, Object?>? _manager;
  Map<String, Object?>? _vendor;
  final Set<int> _taxes = {};
  bool _managerTouched = false;

  /// An expense administrator adds a category (a product that can be
  /// expensed) without leaving the form; common ones are one tap away.
  Future<void> _addCategory(List<String> suggested) async {
    final name = TextEditingController();
    final picked = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('New expense category'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            TextField(
              controller: name,
              autofocus: true,
              decoration: const InputDecoration(
                labelText: 'Name',
                hintText: 'e.g. Transport',
              ),
            ),
            if (suggested.isNotEmpty) ...[
              const SizedBox(height: 12),
              Wrap(
                spacing: 6,
                runSpacing: 4,
                children: [
                  for (final s in suggested)
                    ActionChip(
                      label: Text(s),
                      onPressed: () => Navigator.pop(context, s),
                    ),
                ],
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
            onPressed: () => Navigator.pop(context, name.text.trim()),
            child: const Text('Add'),
          ),
        ],
      ),
    );
    name.dispose();
    if (picked == null || picked.isEmpty || !mounted) return;
    final r = await KormiApi.call('/expenses/category/create', {
      'name': picked,
    });
    if (!mounted) return;
    if (!r.ok) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(r.displayMessage)));
      return;
    }
    setState(() {
      _category = (r.data['id'] as num?)?.toInt();
      _meta = KormiApi.expensesMeta();
    });
  }

  @override
  void initState() {
    super.initState();
    final e = widget.existing;
    if (e != null) {
      _name.text = '${e['name'] ?? ''}';
      _notes.text = '${e['description'] ?? ''}';
      final category = e['category'];
      _category = category is Map ? category['id'] as int? : null;
      final currency = e['currency'];
      _currency = currency is Map ? currency['id'] as int? : null;
      _paidBy = e['payment_mode'] as String?;
      _date = DateTime.tryParse('${e['date']}') ?? DateTime.now();
      final fixed = e['fixed_cost'] == true;
      final value = fixed ? e['quantity'] : e['total'];
      _amount.text = value is num ? NumberFormat('0.##').format(value) : '';
      Map<String, Object?>? ref(Object? v) =>
          v is Map ? Map<String, Object?>.from(v) : null;
      _employee = ref(e['employee']);
      _manager = ref(e['manager']);
      _vendor = ref(e['vendor']);
      for (final t in (e['taxes'] as List? ?? const []).whereType<Map>()) {
        _taxes.add(t['id'] as int);
      }
    }
  }

  Future<void> _pick(String kind, String title) async {
    final picked = await showModalBottomSheet<Map<String, Object?>>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => _ChoicePicker(kind: kind, title: title),
    );
    if (picked == null || !mounted) return;
    setState(() {
      switch (kind) {
        case 'employee':
          _employee = picked;
        case 'manager':
          _manager = picked['id'] == 0 ? null : picked;
          _managerTouched = true;
        case 'vendor':
          _vendor = picked['id'] == 0 ? null : picked;
      }
    });
  }

  @override
  void dispose() {
    _name.dispose();
    _amount.dispose();
    _notes.dispose();
    super.dispose();
  }

  Future<void> _save(Map<String, Object?> meta, {required bool submit}) async {
    final categories = (meta['categories'] as List).cast<Map>();
    final category = categories.where((c) => c['id'] == _category).firstOrNull;
    if (category == null) {
      _snack(context, 'Choose a category.');
      return;
    }
    final value = double.tryParse(_amount.text.replaceAll(',', '').trim());
    if (value == null || value <= 0) {
      _snack(
        context,
        category['fixed_cost'] == true
            ? 'Enter the quantity.'
            : 'Enter the amount.',
      );
      return;
    }
    final data = <String, Object?>{
      'category_id': _category,
      'name': _name.text.trim().isEmpty ? category['name'] : _name.text.trim(),
      'description': _notes.text.trim(),
      'date': DateFormat('yyyy-MM-dd').format(_date),
      if (_currency != null) 'currency_id': _currency,
      if (_paidBy != null) 'payment_mode': _paidBy,
      if (category['fixed_cost'] == true)
        'quantity': value
      else
        'amount': value,
      if (_employee != null) 'employee_id': _employee!['id'],
      if (_managerTouched) 'manager_id': _manager?['id'] ?? false,
      if (_vendor != null) 'vendor_id': _vendor!['id'],
      if (((meta['form'] as Map?)?['taxes'] as List? ?? const []).isNotEmpty)
        'tax_ids': _taxes.toList(),
    };
    setState(() => _busy = true);
    final result = await KormiApi.expenseSave(
      id: widget.existing?['id'] as int?,
      data: data,
      receipts: _receipts,
      submit: submit,
    );
    if (!mounted) return;
    setState(() => _busy = false);
    if (!result.ok) {
      _snack(context, result.displayMessage);
      return;
    }
    _snack(
      context,
      submit ? 'Expense submitted for approval.' : 'Draft saved.',
    );
    Navigator.pop(context, true);
  }

  bool _reading = false;

  /// AI: read a receipt photo and fill in what is still empty — amount,
  /// date, category, description. The person checks before saving. Hidden
  /// (does nothing) when the AI cannot run.
  Future<void> _readReceipt(
    Map<String, Object?> doc,
    Map<String, Object?> meta,
  ) async {
    final mime = '${doc['mimetype'] ?? ''}';
    if (!mime.startsWith('image/')) return;
    setState(() => _reading = true);
    final data = await aiReadReceipt('${doc['data']}', mime);
    if (!mounted) return;
    setState(() => _reading = false);
    if (data == null) return;
    final categories = (meta['categories'] as List? ?? const [])
        .whereType<Map>();
    final filled = <String>[];
    setState(() {
      final category = data['category_id'];
      if (_category == null &&
          category is num &&
          categories.any((c) => c['id'] == category.toInt())) {
        _category = category.toInt();
        filled.add('category');
      }
      final amount = data['amount'];
      final cat = categories.where((c) => c['id'] == _category).firstOrNull;
      if (_amount.text.trim().isEmpty &&
          amount is num &&
          cat?['fixed_cost'] != true) {
        _amount.text = NumberFormat('0.##').format(amount);
        filled.add('amount');
      }
      final date = DateTime.tryParse('${data['date'] ?? ''}');
      if (date != null && widget.existing == null) {
        _date = date;
        filled.add('date');
      }
      final description = [
        data['vendor'],
        data['description'],
      ].where((v) => v != null && '$v'.isNotEmpty).join(' — ');
      if (_name.text.trim().isEmpty && description.isNotEmpty) {
        _name.text = description;
        filled.add('description');
      }
      final currency = data['currency_id'];
      if (_currency == null && currency is num) {
        _currency = currency.toInt();
      }
    });
    if (filled.isNotEmpty) {
      _snack(
        context,
        'Filled from the receipt: ${filled.join(', ')}. Please check.',
      );
    }
  }

  /// Employee / Manager / Vendor / Taxes — shown as Odoo shows them to
  /// this person (Employee only to those who may file for others, Manager
  /// on Odoo 19 and 20).
  List<Widget> _odooFields(Map<String, Object?> meta) {
    final form = meta['form'] is Map
        ? Map<String, Object?>.from(meta['form'] as Map)
        : const <String, Object?>{};
    final taxes = (form['taxes'] as List? ?? const []).whereType<Map>();
    Widget row(
      String title,
      Map<String, Object?>? value,
      String kind, {
      bool person = false,
      bool user = false,
      String empty = 'Choose',
    }) => ListTile(
      contentPadding: EdgeInsets.zero,
      title: Text(title),
      subtitle: value == null
          ? Text(empty)
          : person
          ? Padding(
              padding: const EdgeInsets.only(top: 4),
              child: KormiPersonLabel(
                name: '${value['name']}',
                employeeId: user ? null : value['id'] as int?,
                userId: user ? value['id'] as int? : null,
              ),
            )
          : Text('${value['name']}'),
      trailing: const Icon(Icons.chevron_right_rounded),
      onTap: () => _pick(kind, title),
    );
    final me = meta['employee'] is Map
        ? Map<String, Object?>.from(meta['employee'] as Map)
        : null;
    return [
      if (form['choose_employee'] == true)
        row('Employee', _employee ?? me, 'employee', person: true),
      if (form['manager'] == true)
        row(
          'Manager',
          _manager,
          'manager',
          person: true,
          user: true,
          empty: 'Odoo picks the approver',
        ),
      if (form['vendor'] == true)
        row('Vendor', _vendor, 'vendor', empty: 'None'),
      if (taxes.isNotEmpty) ...[
        const SizedBox(height: KormiSpace.xs),
        Text('Included taxes', style: Theme.of(context).textTheme.labelLarge),
        const SizedBox(height: KormiSpace.xs),
        Wrap(
          spacing: 6,
          runSpacing: 6,
          children: [
            for (final t in taxes)
              FilterChip(
                label: Text('${t['name']}'),
                selected: _taxes.contains(t['id']),
                onSelected: (on) => setState(
                  () =>
                      on ? _taxes.add(t['id'] as int) : _taxes.remove(t['id']),
                ),
              ),
          ],
        ),
      ],
      const SizedBox(height: KormiSpace.md),
    ];
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: Text(widget.existing == null ? 'New expense' : 'Edit expense'),
    ),
    body: FutureBuilder<KormiResult>(
      future: _meta,
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        final result = snapshot.data!;
        if (!result.ok) {
          return KormiEmpty(
            icon: Icons.receipt_long_outlined,
            title: 'Expenses unavailable',
            body: result.displayMessage,
          );
        }
        final meta = result.data;
        final categories = (meta['categories'] as List? ?? const [])
            .whereType<Map>()
            .toList();
        final currencies = (meta['currencies'] as List? ?? const [])
            .whereType<Map>()
            .toList();
        final modes = (meta['payment_modes'] as List? ?? const [])
            .whereType<Map>()
            .toList();
        _paidBy ??= meta['default_payment_mode'] as String?;
        final category = categories
            .where((c) => c['id'] == _category)
            .firstOrNull;
        final fixed = category?['fixed_cost'] == true;
        final canCreate = meta['can_create_category'] == true;
        final suggested = [
          for (final n in (meta['suggested_categories'] as List? ?? const []))
            '$n',
        ];
        if (categories.isEmpty) {
          return KormiEmpty(
            icon: Icons.category_outlined,
            title: 'No expense categories',
            body: canCreate
                ? 'Expense categories are products marked "Can be expensed". '
                      'Add the ones your company uses.'
                : 'Expense categories are products marked "Can be expensed". '
                      'Ask your Odoo administrator to add some '
                      '(Expenses ‣ Configuration ‣ Expense Categories).',
            action: canCreate
                ? KormiButton(
                    label: 'Add a category',
                    fullWidth: false,
                    onPressed: () => _addCategory(suggested),
                  )
                : null,
          );
        }
        return ListView(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
          children: [
            DropdownButtonFormField<int>(
              initialValue: _category,
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'Category'),
              items: [
                for (final c in categories)
                  DropdownMenuItem(
                    value: c['id'] as int,
                    child: Text(
                      '${c['name']}',
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                if (canCreate)
                  const DropdownMenuItem(
                    value: -1,
                    child: Text(
                      '＋ Add a category…',
                      style: TextStyle(fontWeight: FontWeight.w600),
                    ),
                  ),
              ],
              onChanged: (v) => v == -1
                  ? _addCategory(suggested)
                  : setState(() => _category = v),
            ),
            const SizedBox(height: KormiSpace.md),
            KormiField(
              label: 'Description',
              hint: 'e.g. Taxi to the client',
              controller: _name,
            ),
            const SizedBox(height: KormiSpace.md),
            Row(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Expanded(
                  child: KormiField(
                    label: fixed
                        ? 'Quantity (${category?['uom'] ?? 'units'} × '
                              '${kormiMoney(category?['unit_price'])})'
                        : 'Amount',
                    controller: _amount,
                    keyboardType: const TextInputType.numberWithOptions(
                      decimal: true,
                    ),
                  ),
                ),
                if (!fixed && currencies.length > 1) ...[
                  const SizedBox(width: KormiSpace.sm),
                  SizedBox(
                    width: 110,
                    child: DropdownButtonFormField<int>(
                      initialValue: _currency ?? currencies.first['id'] as int,
                      isExpanded: true,
                      items: [
                        for (final c in currencies)
                          DropdownMenuItem(
                            value: c['id'] as int,
                            child: Text('${c['name']}'),
                          ),
                      ],
                      onChanged: (v) => setState(() => _currency = v),
                    ),
                  ),
                ],
              ],
            ),
            const SizedBox(height: KormiSpace.md),
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.event_outlined),
              title: const Text('Expense date'),
              subtitle: Text(DateFormat.yMMMd().format(_date)),
              trailing: const Icon(Icons.edit_calendar_outlined),
              onTap: () async {
                final picked = await showDatePicker(
                  context: context,
                  initialDate: _date,
                  firstDate: DateTime(DateTime.now().year - 2),
                  lastDate: DateTime.now().add(const Duration(days: 1)),
                );
                if (picked != null) setState(() => _date = picked);
              },
            ),
            if (modes.length > 1) ...[
              const SizedBox(height: KormiSpace.xs),
              Text('Paid by', style: Theme.of(context).textTheme.labelLarge),
              const SizedBox(height: KormiSpace.xs),
              SegmentedButton<String>(
                segments: [
                  for (final m in modes)
                    ButtonSegment(
                      value: '${m['id']}',
                      label: Text(
                        m['id'] == 'own_account' ? 'Me (reimburse)' : 'Company',
                      ),
                    ),
                ],
                selected: {_paidBy ?? 'own_account'},
                onSelectionChanged: (v) => setState(() => _paidBy = v.first),
              ),
            ],
            const SizedBox(height: KormiSpace.md),
            ..._odooFields(meta),
            KormiField(label: 'Notes', controller: _notes, maxLines: 3),
            const SizedBox(height: KormiSpace.md),
            Row(
              children: [
                Expanded(
                  child: Text(
                    'Receipts',
                    style: Theme.of(context).textTheme.titleSmall,
                  ),
                ),
                TextButton.icon(
                  onPressed: () async {
                    final doc = await pickKormiDocument(context);
                    if (doc == null) return;
                    setState(() => _receipts.add(doc));
                    _readReceipt(doc, meta);
                  },
                  icon: const Icon(Icons.add_a_photo_outlined),
                  label: const Text('Add receipt'),
                ),
              ],
            ),
            if (_reading)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 4),
                child: Row(
                  children: [
                    SizedBox(
                      width: 14,
                      height: 14,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    ),
                    SizedBox(width: 8),
                    Text('Reading the receipt…'),
                  ],
                ),
              ),
            if (meta['receipt_scan'] == true)
              Text(
                'Odoo reads the receipt for you once it is saved.',
                style: Theme.of(context).textTheme.bodySmall,
              ),
            for (final (i, r) in _receipts.indexed)
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: Icon(
                  '${r['mimetype']}'.contains('pdf')
                      ? Icons.picture_as_pdf_outlined
                      : Icons.image_outlined,
                ),
                title: Text('${r['name']}', overflow: TextOverflow.ellipsis),
                trailing: IconButton(
                  icon: const Icon(Icons.close_rounded),
                  onPressed: () => setState(() => _receipts.removeAt(i)),
                ),
              ),
            const SizedBox(height: KormiSpace.lg),
            KormiButton(
              label: 'Submit for approval',
              icon: Icons.send_rounded,
              busy: _busy,
              onPressed: _busy ? null : () => _save(meta, submit: true),
            ),
            const SizedBox(height: KormiSpace.sm),
            KormiButton(
              label: 'Save as draft',
              kind: KormiButtonKind.secondary,
              onPressed: _busy ? null : () => _save(meta, submit: false),
            ),
          ],
        );
      },
    ),
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// Detail
// ─────────────────────────────────────────────────────────────────────────────

class ExpenseDetailPage extends StatefulWidget {
  const ExpenseDetailPage({super.key, required this.expenseId});

  final int expenseId;

  @override
  State<ExpenseDetailPage> createState() => _ExpenseDetailPageState();
}

class _ExpenseDetailPageState extends State<ExpenseDetailPage> {
  late Future<KormiResult> _future = KormiApi.expense(widget.expenseId);
  bool _busy = false;

  Future<void> _reload() async {
    setState(() {
      _future = KormiApi.expense(widget.expenseId);
    });
    await _future;
  }

  Future<String?> _askReason() async {
    final controller = TextEditingController();
    final reason = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Refuse expense'),
        content: TextField(
          controller: controller,
          autofocus: true,
          maxLines: 3,
          decoration: const InputDecoration(labelText: 'Reason'),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, controller.text.trim()),
            child: const Text('Refuse'),
          ),
        ],
      ),
    );
    controller.dispose();
    return reason == null || reason.isEmpty ? null : reason;
  }

  Future<bool> _confirm(String title, String body, String action) async =>
      await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(title),
          content: Text(body),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: Text(action),
            ),
          ],
        ),
      ) ==
      true;

  Future<void> _act(String action) async {
    String? reason;
    if (action == 'refuse') {
      reason = await _askReason();
      if (reason == null) return;
    }
    if (action == 'delete' &&
        !await _confirm(
          'Delete this draft?',
          'It cannot be undone.',
          'Delete',
        )) {
      return;
    }
    setState(() => _busy = true);
    var result = await KormiApi.expenseAct(
      widget.expenseId,
      action,
      reason: reason,
    );
    if (!mounted) return;
    if (!result.ok && result.error == 'duplicates') {
      setState(() => _busy = false);
      final names = (result.extra['duplicates'] as List? ?? const [])
          .whereType<Map>()
          .map(
            (d) =>
                '• ${d['name']} — ${d['date']} — '
                '${kormiMoney(d['total'], _symbol(Map<String, Object?>.from(d)))} '
                '(${_name(d['employee'])})',
          )
          .join('\n');
      if (!await _confirm(
        'Possible duplicate',
        '${result.displayMessage}\n\n$names',
        'Approve anyway',
      )) {
        return;
      }
      setState(() => _busy = true);
      result = await KormiApi.expenseAct(
        widget.expenseId,
        'approve',
        confirmDuplicates: true,
      );
      if (!mounted) return;
    }
    setState(() => _busy = false);
    if (!result.ok) {
      _snack(context, result.displayMessage);
      return;
    }
    if (action == 'delete') {
      Navigator.pop(context, true);
      return;
    }
    _snack(context, switch (action) {
      'submit' => 'Submitted for approval.',
      'approve' => 'Approved.',
      'refuse' => 'Refused.',
      'reset' => 'Back to draft.',
      'cap' => 'Capped to the job position limit.',
      _ => 'Done.',
    });
    _reload();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Expense')),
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
            title: 'Cannot open this expense',
            body: result.displayMessage,
          );
        }
        final e = result.data;
        final (label, tone) = expenseStatus(e['state']);
        final files = (e['attachments'] as List? ?? const []).whereType<Map>();
        // A person with their photo, as Odoo's many2one_avatar widgets.
        Widget person(String title, Object? ref, {bool user = false}) =>
            ref is! Map
            ? const SizedBox.shrink()
            : ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                title: Text(title),
                trailing: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 230),
                  child: KormiPersonLabel(
                    name: '${ref['name'] ?? ''}',
                    employeeId: user ? null : ref['id'] as int?,
                    userId: user ? ref['id'] as int? : null,
                  ),
                ),
              );
        Widget line(String title, Object? value) =>
            value == null || '$value'.isEmpty
            ? const SizedBox.shrink()
            : ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                title: Text(title),
                trailing: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 220),
                  child: Text(
                    '$value',
                    textAlign: TextAlign.end,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              );
        return RefreshIndicator(
          onRefresh: _reload,
          child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
            children: [
              KormiCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            '${e['name']}',
                            style: Theme.of(context).textTheme.titleMedium,
                          ),
                        ),
                        KormiStatusPill(label: label, tone: tone),
                      ],
                    ),
                    const SizedBox(height: KormiSpace.sm),
                    Text(
                      kormiMoney(e['total'], _symbol(e)),
                      style: Theme.of(context).textTheme.headlineSmall,
                    ),
                    if (e['company_currency'] != null &&
                        _symbol(e) != '' &&
                        (e['currency'] as Map?)?['name'] !=
                            e['company_currency'])
                      Text(
                        '= ${kormiMoney(e['total_company'], '${e['company_currency']}')}',
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                  ],
                ),
              ),
              if (e['refused_reason'] != null) ...[
                const SizedBox(height: KormiSpace.sm),
                KormiCard(
                  accent: KormiColors.danger,
                  padding: const EdgeInsets.all(KormiSpace.md),
                  child: Text('${e['refused_reason']}'),
                ),
              ],
              if (e['over_limit'] == true) ...[
                const SizedBox(height: KormiSpace.sm),
                KormiCard(
                  accent: KormiColors.warning,
                  padding: const EdgeInsets.all(KormiSpace.md),
                  child: Text(
                    'Above the reimbursement limit for this job position'
                    '${e['limit'] != null ? ' (${kormiMoney(e['limit'], _symbol(e))})' : ''}.',
                  ),
                ),
              ],
              if ((e['duplicates'] as num? ?? 0) > 0) ...[
                const SizedBox(height: KormiSpace.sm),
                KormiCard(
                  accent: KormiColors.warning,
                  padding: const EdgeInsets.all(KormiSpace.md),
                  child: const Text(
                    'Odoo found an expense with the same amount, date and '
                    'category. Check it is not the same one twice.',
                  ),
                ),
              ],
              const SizedBox(height: KormiSpace.sm),
              person('Employee', e['employee']),
              line('Category', _name(e['category'])),
              line('Date', e['date']),
              if (e['fixed_cost'] == true)
                line(
                  'Quantity',
                  '${e['quantity']} × ${kormiMoney(e['unit_price'])}',
                ),
              line(
                'Paid by',
                e['payment_mode'] == 'company_account'
                    ? 'Company'
                    : 'Employee (reimburse)',
              ),
              person('Manager', e['manager'], user: true),
              line('Vendor', _name(e['vendor'])),
              line(
                'Taxes',
                (e['taxes'] as List? ?? const [])
                    .whereType<Map>()
                    .map((t) => '${t['name']}')
                    .join(', '),
              ),
              line('Report', _name(e['report'])),
              line('Notes', e['description']),
              const SizedBox(height: KormiSpace.sm),
              Text('Receipts', style: Theme.of(context).textTheme.titleSmall),
              if (files.isEmpty)
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: 8),
                  child: Text('No receipt attached.'),
                ),
              for (final f in files)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: Icon(
                    '${f['mimetype']}'.contains('pdf')
                        ? Icons.picture_as_pdf_outlined
                        : Icons.image_outlined,
                  ),
                  title: Text('${f['name']}', overflow: TextOverflow.ellipsis),
                ),
              if (e['can_edit'] == true)
                TextButton.icon(
                  onPressed: () async {
                    final doc = await pickKormiDocument(context);
                    if (doc == null) return;
                    final saved = await KormiApi.expenseSave(
                      id: widget.expenseId,
                      data: const {},
                      receipts: [doc],
                    );
                    if (!context.mounted) return;
                    if (!saved.ok) _snack(context, saved.displayMessage);
                    _reload();
                  },
                  icon: const Icon(Icons.add_a_photo_outlined),
                  label: const Text('Add receipt'),
                ),
              const SizedBox(height: KormiSpace.lg),
              // AI: overlaps, duplicates, limits — the manager decides.
              if (e['can_approve'] == true)
                AiCheckPanel(model: 'hr.expense', resId: widget.expenseId),
              const SizedBox(height: KormiSpace.sm),
              if (e['can_approve'] == true) ...[
                KormiButton(
                  label: 'Approve',
                  icon: Icons.check_rounded,
                  busy: _busy,
                  onPressed: _busy ? null : () => _act('approve'),
                ),
                const SizedBox(height: KormiSpace.sm),
              ],
              if (e['can_cap'] == true) ...[
                KormiButton(
                  label: 'Cap to the limit',
                  kind: KormiButtonKind.secondary,
                  onPressed: _busy ? null : () => _act('cap'),
                ),
                const SizedBox(height: KormiSpace.sm),
              ],
              if (e['can_refuse'] == true) ...[
                KormiButton(
                  label: 'Refuse',
                  kind: KormiButtonKind.danger,
                  onPressed: _busy ? null : () => _act('refuse'),
                ),
                const SizedBox(height: KormiSpace.sm),
              ],
              if (e['can_submit'] == true) ...[
                KormiButton(
                  label: 'Submit for approval',
                  icon: Icons.send_rounded,
                  busy: _busy,
                  onPressed: _busy ? null : () => _act('submit'),
                ),
                const SizedBox(height: KormiSpace.sm),
              ],
              if (e['can_edit'] == true) ...[
                KormiButton(
                  label: 'Edit',
                  kind: KormiButtonKind.secondary,
                  onPressed: () async {
                    final saved = await Navigator.push<bool>(
                      context,
                      MaterialPageRoute(
                        builder: (_) => ExpenseFormPage(existing: e),
                      ),
                    );
                    if (saved == true) _reload();
                  },
                ),
                const SizedBox(height: KormiSpace.sm),
              ],
              if (e['can_reset'] == true) ...[
                KormiButton(
                  label: 'Reset to draft',
                  kind: KormiButtonKind.quiet,
                  onPressed: _busy ? null : () => _act('reset'),
                ),
              ],
              if (e['can_delete'] == true)
                KormiButton(
                  label: 'Delete draft',
                  kind: KormiButtonKind.quiet,
                  onPressed: _busy ? null : () => _act('delete'),
                ),
            ],
          ),
        );
      },
    ),
  );
}

/// Search-and-pick sheet for the form's Employee / Manager / Vendor, offering
/// only what Odoo's own form would (`/expenses/choices`).
class _ChoicePicker extends StatefulWidget {
  const _ChoicePicker({required this.kind, required this.title});

  final String kind;
  final String title;

  @override
  State<_ChoicePicker> createState() => _ChoicePickerState();
}

class _ChoicePickerState extends State<_ChoicePicker> {
  late Future<KormiResult> _future = _load('');
  Timer? _debounce;

  Future<KormiResult> _load(String text) =>
      KormiApi.call('/expenses/choices', {'kind': widget.kind, 'search': text});

  @override
  void dispose() {
    _debounce?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => DraggableScrollableSheet(
    expand: false,
    initialChildSize: 0.75,
    maxChildSize: 0.95,
    builder: (context, controller) => Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
          child: TextField(
            autofocus: true,
            decoration: InputDecoration(
              hintText: 'Search ${widget.title.toLowerCase()}',
              prefixIcon: const Icon(Icons.search_rounded),
            ),
            onChanged: (v) {
              _debounce?.cancel();
              _debounce = Timer(const Duration(milliseconds: 350), () {
                if (mounted) {
                  setState(() {
                    _future = _load(v.trim());
                  });
                }
              });
            },
          ),
        ),
        Expanded(
          child: FutureBuilder<KormiResult>(
            future: _future,
            builder: (context, snapshot) {
              if (snapshot.connectionState != ConnectionState.done) {
                return const Center(child: CircularProgressIndicator());
              }
              final choices =
                  (snapshot.data!.data['choices'] as List? ?? const [])
                      .whereType<Map>()
                      .map((e) => Map<String, Object?>.from(e))
                      .toList();
              final person = widget.kind != 'vendor';
              return ListView(
                controller: controller,
                children: [
                  if (widget.kind != 'employee')
                    ListTile(
                      leading: const Icon(Icons.clear_rounded),
                      title: Text(
                        widget.kind == 'manager'
                            ? 'Let Odoo pick the approver'
                            : 'None',
                      ),
                      onTap: () =>
                          Navigator.pop(context, {'id': 0, 'name': ''}),
                    ),
                  if (choices.isEmpty)
                    const Padding(
                      padding: EdgeInsets.all(24),
                      child: Center(child: Text('Nobody found.')),
                    ),
                  for (final c in choices)
                    ListTile(
                      leading: person
                          ? KormiPersonAvatar(
                              name: '${c['name']}',
                              employeeId: widget.kind == 'employee'
                                  ? c['id'] as int?
                                  : null,
                              userId: widget.kind == 'manager'
                                  ? c['id'] as int?
                                  : null,
                              size: 36,
                            )
                          : const Icon(Icons.storefront_outlined),
                      title: Text('${c['name']}'),
                      onTap: () => Navigator.pop(context, c),
                    ),
                ],
              );
            },
          ),
        ),
      ],
    ),
  );
}
