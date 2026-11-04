import 'package:material_ui/material_ui.dart';

import '../data/chat_api.dart';
import '../data/chat_models.dart';
import '../widgets/chat_widgets.dart';

/// Pick several colleagues: adding people to a call or group, inviting to a
/// meeting, sharing a recording. Returns their contact (partner) ids, or null
/// when closed without choosing.
class PeoplePickerPage extends StatefulWidget {
  const PeoplePickerPage({
    super.key,
    required this.title,
    required this.action,
    this.exclude = const {},
    this.initial = const {},
    this.allowEmpty = false,
  });

  final String title;

  /// The button works with nobody picked (a meeting you start alone and
  /// share the link to).
  final bool allowEmpty;

  /// The button label, e.g. "Add and ring".
  final String action;

  /// Contact ids not to offer (already in the group, yourself).
  final Set<int> exclude;
  final Set<int> initial;

  static Future<List<int>?> pick(
    BuildContext context, {
    required String title,
    required String action,
    Set<int> exclude = const {},
    Set<int> initial = const {},
    bool allowEmpty = false,
  }) => Navigator.push<List<int>>(
    context,
    MaterialPageRoute(
      builder: (_) => PeoplePickerPage(
        title: title,
        action: action,
        exclude: exclude,
        initial: initial,
        allowEmpty: allowEmpty,
      ),
    ),
  );

  @override
  State<PeoplePickerPage> createState() => _PeoplePickerPageState();
}

class _PeoplePickerPageState extends State<PeoplePickerPage> {
  List<ChatPerson> _people = [];
  late final Set<int> _picked = {...widget.initial};
  bool _loading = true;
  String? _error;
  String _search = '';

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final r = await ChatApi.contacts(limit: 500);
    if (!mounted) return;
    setState(() {
      _loading = false;
      if (r.ok) {
        _people = (r.data['contacts'] as List? ?? const [])
            .whereType<Map>()
            .map((e) => ChatPerson.fromJson(Map<String, Object?>.from(e)))
            .where((p) => !widget.exclude.contains(p.partnerId))
            .toList();
      } else {
        _error = denialText(r.error, r.message);
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final needle = _search.trim().toLowerCase();
    final visible = needle.isEmpty
        ? _people
        : _people
              .where(
                (p) =>
                    p.name.toLowerCase().contains(needle) ||
                    p.department.toLowerCase().contains(needle),
              )
              .toList();
    return Scaffold(
      appBar: AppBar(
        title: Text(
          _picked.isEmpty
              ? widget.title
              : '${widget.title} · ${_picked.length}',
        ),
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
          ? Center(
              child: Padding(
                padding: const EdgeInsets.all(32),
                child: Text(_error!, textAlign: TextAlign.center),
              ),
            )
          : Column(
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 8, 16, 4),
                  child: TextField(
                    decoration: const InputDecoration(
                      prefixIcon: Icon(Icons.search_rounded),
                      hintText: 'Search people',
                    ),
                    onChanged: (v) => setState(() => _search = v),
                  ),
                ),
                Expanded(
                  child: visible.isEmpty
                      ? const Center(child: Text('Nobody to add.'))
                      : ListView(
                          children: [
                            for (final p in visible)
                              CheckboxListTile(
                                value: _picked.contains(p.partnerId),
                                onChanged: (v) => setState(
                                  () => v == true
                                      ? _picked.add(p.partnerId)
                                      : _picked.remove(p.partnerId),
                                ),
                                secondary: ChatAvatar(
                                  name: p.name,
                                  path: p.avatar,
                                  size: 40,
                                  status: p.imStatus,
                                ),
                                title: Text(p.name),
                                subtitle: Text(
                                  [
                                    p.job,
                                    p.department,
                                    if (p.isPortal) 'External',
                                  ].where((s) => s.isNotEmpty).join(' · '),
                                ),
                              ),
                          ],
                        ),
                ),
              ],
            ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _picked.isEmpty && !widget.allowEmpty
            ? null
            : () => Navigator.pop(context, _picked.toList()),
        icon: const Icon(Icons.check_rounded),
        label: Text(widget.action),
      ),
    );
  }
}
