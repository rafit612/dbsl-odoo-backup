import 'dart:async';

import 'package:material_ui/material_ui.dart';

import 'kormi_tokens.dart';
import '../../features/ai/ai_features.dart';

/// Odoo's search view on a phone: a search box ("Search Expense for: …"),
/// filters in sections and one group-by — the same choices Odoo web offers,
/// sent by the server with each list (`search` in the meta reply). Active
/// choices show as removable chips, like Odoo's facets.

class OdooSearchSpec {
  const OdooSearchSpec({
    this.fields = const [],
    this.filters = const [],
    this.groupBys = const [],
  });

  factory OdooSearchSpec.fromJson(Object? raw) {
    if (raw is! Map) return const OdooSearchSpec();
    List<Map<String, Object?>> list(Object? v) => v is List
        ? v.whereType<Map>().map((e) => Map<String, Object?>.from(e)).toList()
        : const [];
    return OdooSearchSpec(
      fields: list(raw['search_fields']),
      filters: list(raw['filters']),
      groupBys: list(raw['group_bys']),
    );
  }

  final List<Map<String, Object?>> fields;
  final List<Map<String, Object?>> filters;
  final List<Map<String, Object?>> groupBys;

  bool get isEmpty => fields.isEmpty && filters.isEmpty && groupBys.isEmpty;

  /// Filters shown on one tab (a filter lists its tabs, or null for all).
  List<Map<String, Object?>> filtersFor(String scope) => [
    for (final f in filters)
      if (f['scopes'] is! List || (f['scopes'] as List).contains(scope)) f,
  ];

  String label(List<Map<String, Object?>> from, String? key) =>
      '${from.where((e) => e['key'] == key).firstOrNull?['label'] ?? key}';
}

class OdooSearchState {
  OdooSearchState({
    this.text = '',
    this.searchIn,
    Set<String>? filters,
    this.groupBy,
    this.preset,
    this.presetLabel,
  }) : filters = filters ?? <String>{};

  String text;
  String? searchIn;
  final Set<String> filters;
  String? groupBy;

  /// A fixed narrowing a dashboard tile opened the list with ("Approved,
  /// unpaid"); shown as a chip the person can remove.
  String? preset;
  String? presetLabel;

  bool get active =>
      text.isNotEmpty ||
      filters.isNotEmpty ||
      groupBy != null ||
      preset != null;

  Map<String, Object?> toParams() => {
    if (text.trim().isNotEmpty) 'search': text.trim(),
    if (text.trim().isNotEmpty && searchIn != null) 'search_in': searchIn,
    if (filters.isNotEmpty) 'filters': filters.toList(),
  };
}

class OdooSearchBar extends StatefulWidget {
  const OdooSearchBar({
    super.key,
    required this.spec,
    required this.state,
    required this.scope,
    required this.onChanged,
    this.hint = 'Search',
    this.aiTarget,
  });

  final OdooSearchSpec spec;
  final OdooSearchState state;
  final String scope;
  final VoidCallback onChanged;
  final String hint;

  /// 'expenses' | 'approvals': offers "search in plain words" (AI) — the
  /// sentence becomes this list's own filters. Hidden when AI cannot run.
  final String? aiTarget;

  @override
  State<OdooSearchBar> createState() => _OdooSearchBarState();
}

class _OdooSearchBarState extends State<OdooSearchBar> {
  late final _controller = TextEditingController(text: widget.state.text);
  Timer? _debounce;
  bool _aiReady = false;
  bool _aiBusy = false;

  @override
  void initState() {
    super.initState();
    if (widget.aiTarget != null) {
      AiFeatures.instance.has('search').then((ok) {
        if (mounted) setState(() => _aiReady = ok);
      });
    }
  }

  /// The sentence in the box → filters, group by and search words.
  Future<void> _aiSearch() async {
    final text = _controller.text.trim();
    if (text.isEmpty || _aiBusy) return;
    _debounce?.cancel();
    setState(() => _aiBusy = true);
    final data = await aiParseSearch(text, widget.aiTarget!, widget.scope);
    if (!mounted) return;
    setState(() => _aiBusy = false);
    if (data == null) {
      setState(() => _aiReady = false); // hide it: AI cannot run now
      return;
    }
    final s = widget.state;
    s.filters
      ..clear()
      ..addAll([for (final f in (data['filters'] as List? ?? const [])) '$f']);
    s.groupBy = data['group_by'] as String?;
    s.text = '${data['search'] ?? ''}';
    s.searchIn = data['search_in'] as String?;
    _controller.text = s.text;
    setState(() {});
    widget.onChanged();
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _controller.dispose();
    super.dispose();
  }

  void _typed(String value) {
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 450), () {
      widget.state.text = value;
      widget.onChanged();
    });
  }

  Future<void> _openSheet() async {
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => _SearchSheet(
        spec: widget.spec,
        state: widget.state,
        scope: widget.scope,
      ),
    );
    if (mounted) {
      setState(() {});
      widget.onChanged();
    }
  }

  @override
  Widget build(BuildContext context) {
    final spec = widget.spec;
    final s = widget.state;
    final searchLabel = spec.fields.length > 1 && s.searchIn != null
        ? 'Search ${spec.label(spec.fields, s.searchIn)}'
        : widget.hint;
    final count = s.filters.length + (s.groupBy != null ? 1 : 0);
    final facets = <Widget>[
      if (s.preset != null)
        InputChip(
          label: Text(s.presetLabel ?? s.preset!),
          onDeleted: () {
            s.preset = null;
            setState(() {});
            widget.onChanged();
          },
        ),
      for (final key in s.filters)
        InputChip(
          avatar: const Icon(Icons.filter_alt_outlined, size: 18),
          label: Text(spec.label(spec.filters, key)),
          onDeleted: () {
            s.filters.remove(key);
            setState(() {});
            widget.onChanged();
          },
        ),
      if (s.groupBy != null)
        InputChip(
          avatar: const Icon(Icons.segment_rounded, size: 18),
          label: Text('Group: ${spec.label(spec.groupBys, s.groupBy)}'),
          onDeleted: () {
            s.groupBy = null;
            setState(() {});
            widget.onChanged();
          },
        ),
    ];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        TextField(
          controller: _controller,
          onChanged: _typed,
          textInputAction: TextInputAction.search,
          onSubmitted: (v) {
            _debounce?.cancel();
            s.text = v;
            widget.onChanged();
          },
          decoration: InputDecoration(
            hintText: _aiReady ? 'Type, or describe it and tap ✦' : searchLabel,
            prefixIcon: _aiReady
                ? IconButton(
                    tooltip: 'Search in plain words (AI)',
                    onPressed: _aiSearch,
                    icon: _aiBusy
                        ? const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Icon(
                            Icons.auto_awesome_rounded,
                            color: Color(0xFF7C3AED),
                          ),
                  )
                : const Icon(Icons.search_rounded),
            suffixIcon: spec.isEmpty
                ? null
                : IconButton(
                    tooltip: 'Filters and group by',
                    onPressed: _openSheet,
                    icon: Badge(
                      isLabelVisible: count > 0,
                      label: Text('$count'),
                      child: const Icon(Icons.tune_rounded),
                    ),
                  ),
          ),
        ),
        if (facets.isNotEmpty) ...[
          const SizedBox(height: KormiSpace.xs),
          Wrap(spacing: 6, runSpacing: 6, children: facets),
        ],
      ],
    );
  }
}

class _SearchSheet extends StatefulWidget {
  const _SearchSheet({
    required this.spec,
    required this.state,
    required this.scope,
  });

  final OdooSearchSpec spec;
  final OdooSearchState state;
  final String scope;

  @override
  State<_SearchSheet> createState() => _SearchSheetState();
}

class _SearchSheetState extends State<_SearchSheet> {
  @override
  Widget build(BuildContext context) {
    final spec = widget.spec;
    final s = widget.state;
    final filters = spec.filtersFor(widget.scope);
    final sections = <String, List<Map<String, Object?>>>{};
    for (final f in filters) {
      sections.putIfAbsent('${f['section']}', () => []).add(f);
    }
    final theme = Theme.of(context).textTheme;
    Widget header(String text) => Padding(
      padding: const EdgeInsets.only(top: KormiSpace.md, bottom: KormiSpace.xs),
      child: Text(text, style: theme.titleSmall),
    );
    return DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.7,
      maxChildSize: 0.95,
      builder: (context, controller) => ListView(
        controller: controller,
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 32),
        children: [
          Row(
            children: [
              Expanded(child: Text('Filters', style: theme.titleLarge)),
              TextButton(
                onPressed: () => setState(() {
                  s.filters.clear();
                  s.groupBy = null;
                  s.preset = null;
                }),
                child: const Text('Clear all'),
              ),
            ],
          ),
          if (spec.fields.length > 1) ...[
            header('Search in'),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                for (final f in spec.fields)
                  ChoiceChip(
                    label: Text('${f['label']}'),
                    selected:
                        (s.searchIn ?? spec.fields.first['key']) == f['key'],
                    onSelected: (_) =>
                        setState(() => s.searchIn = f['key'] as String?),
                  ),
              ],
            ),
          ],
          // Odoo's separators: choices in one section widen (OR), sections
          // narrow each other (AND).
          for (final (i, entry) in sections.entries.indexed) ...[
            if (i == 0) header('Filter'),
            if (i > 0) const Divider(height: KormiSpace.lg),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                for (final f in entry.value)
                  FilterChip(
                    label: Text('${f['label']}'),
                    selected: s.filters.contains(f['key']),
                    onSelected: (on) => setState(() {
                      final key = f['key'] as String;
                      on ? s.filters.add(key) : s.filters.remove(key);
                    }),
                  ),
              ],
            ),
          ],
          if (spec.groupBys.isNotEmpty) ...[
            header('Group by'),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                ChoiceChip(
                  label: const Text('None'),
                  selected: s.groupBy == null,
                  onSelected: (_) => setState(() => s.groupBy = null),
                ),
                for (final g in spec.groupBys)
                  ChoiceChip(
                    label: Text('${g['label']}'),
                    selected: s.groupBy == g['key'],
                    onSelected: (_) =>
                        setState(() => s.groupBy = g['key'] as String?),
                  ),
              ],
            ),
          ],
          const SizedBox(height: KormiSpace.lg),
          FilledButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Show results'),
          ),
        ],
      ),
    );
  }
}

/// One group of a grouped list: a header with the count (and total), opening
/// to its rows on tap — Odoo's collapsed groups.
class OdooGroupTile extends StatefulWidget {
  const OdooGroupTile({
    super.key,
    required this.group,
    required this.load,
    required this.rowBuilder,
    this.trailing,
    this.leading,
  });

  final Map<String, Object?> group;

  /// A photo for person groups (employee, request owner).
  final Widget? leading;

  /// The group's rows from [offset] (one page).
  final Future<List<Map<String, Object?>>> Function(int offset) load;
  final Widget Function(Map<String, Object?> row) rowBuilder;
  final String? trailing;

  @override
  State<OdooGroupTile> createState() => _OdooGroupTileState();
}

class _OdooGroupTileState extends State<OdooGroupTile> {
  final List<Map<String, Object?>> _rows = [];
  bool _loading = false;
  bool _opened = false;

  Future<void> _fetch() async {
    setState(() => _loading = true);
    final page = await widget.load(_rows.length);
    if (!mounted) return;
    setState(() {
      _rows.addAll(page);
      _loading = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    final g = widget.group;
    final count = g['count'] is num ? (g['count'] as num).toInt() : 0;
    return Card(
      margin: const EdgeInsets.only(bottom: KormiSpace.xs),
      clipBehavior: Clip.antiAlias,
      child: ExpansionTile(
        onExpansionChanged: (open) {
          if (open && !_opened) {
            _opened = true;
            _fetch();
          }
        },
        leading: widget.leading,
        title: Text(
          '${g['label']}',
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
        ),
        subtitle: Text(
          ['$count', if (widget.trailing != null) widget.trailing!].join(' · '),
        ),
        childrenPadding: const EdgeInsets.fromLTRB(8, 0, 8, 8),
        children: [
          for (final r in _rows) ...[
            widget.rowBuilder(r),
            const SizedBox(height: KormiSpace.xs),
          ],
          if (_loading)
            const Padding(
              padding: EdgeInsets.all(16),
              child: Center(child: CircularProgressIndicator()),
            )
          else if (_opened && _rows.isEmpty)
            const Padding(
              padding: EdgeInsets.all(16),
              child: Text('Nothing here.'),
            )
          else if (_rows.length < count)
            TextButton(
              onPressed: _fetch,
              child: Text('Load more (${_rows.length} of $count)'),
            ),
        ],
      ),
    );
  }
}
