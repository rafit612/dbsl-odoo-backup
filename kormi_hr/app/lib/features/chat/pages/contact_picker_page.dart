import 'package:material_ui/material_ui.dart';

import '../../call/call_manager.dart';
import '../data/chat_api.dart';
import '../data/chat_models.dart';
import '../data/chat_store.dart';
import '../widgets/chat_widgets.dart';
import 'conversation_page.dart';

/// Colleagues grouped by department, with "New group" on top. With
/// [forCall] a tap asks voice or video and rings them instead of opening
/// the chat.
class ContactPickerPage extends StatefulWidget {
  const ContactPickerPage({super.key, this.forCall = false});
  final bool forCall;

  @override
  State<ContactPickerPage> createState() => _ContactPickerPageState();
}

class _ContactPickerPageState extends State<ContactPickerPage> {
  List<ChatPerson> _people = [];
  bool _loading = true;
  String? _error;
  String _search = '';
  bool _searching = false;
  bool _opening = false;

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
            .toList();
      } else {
        _error = denialText(r.error, r.message);
      }
    });
  }

  Future<void> _pick(ChatPerson person) async {
    if (_opening) return;
    setState(() => _opening = true);
    final r = await ChatApi.open(person.partnerId);
    if (!mounted) return;
    setState(() => _opening = false);
    if (!r.ok) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(denialText(r.error, r.message))));
      return;
    }
    final conversation = ChatConversation.fromJson(r.data);
    ChatStore.instance.upsert(conversation);
    if (widget.forCall) {
      final video = await showModalBottomSheet<bool>(
        context: context,
        showDragHandle: true,
        builder: (_) => SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              ListTile(
                leading: const Icon(Icons.call_outlined),
                title: Text('Voice call ${person.name}'),
                onTap: () => Navigator.pop(context, false),
              ),
              ListTile(
                leading: const Icon(Icons.videocam_outlined),
                title: Text('Video call ${person.name}'),
                onTap: () => Navigator.pop(context, true),
              ),
            ],
          ),
        ),
      );
      if (video == null || !mounted) return;
      await CallManager.instance.start(
        context,
        channelId: conversation.id,
        name: person.name,
        avatar: person.avatar,
        video: video,
      );
      if (mounted) Navigator.pop(context);
      return;
    }
    Navigator.pushReplacement(
      context,
      MaterialPageRoute(
        builder: (_) => ConversationPage(conversation: conversation),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final canGroup = ChatStore.instance.capabilities?.createGroup ?? false;
    final visible = _people
        .where(
          (p) =>
              _search.isEmpty ||
              p.name.toLowerCase().contains(_search) ||
              p.job.toLowerCase().contains(_search) ||
              p.department.toLowerCase().contains(_search),
        )
        .toList();
    final byDept = <String, List<ChatPerson>>{};
    for (final p in visible) {
      byDept
          .putIfAbsent(p.department.isEmpty ? 'Other' : p.department, () => [])
          .add(p);
    }
    final depts = byDept.keys.toList()
      ..sort(
        (a, b) => a == 'Other'
            ? 1
            : b == 'Other'
            ? -1
            : a.compareTo(b),
      );

    return Scaffold(
      appBar: AppBar(
        title: _searching
            ? TextField(
                autofocus: true,
                decoration: const InputDecoration(
                  hintText: 'Search people',
                  border: InputBorder.none,
                ),
                onChanged: (v) =>
                    setState(() => _search = v.trim().toLowerCase()),
              )
            : Text(widget.forCall ? 'New call' : 'Select contact'),
        actions: [
          IconButton(
            icon: Icon(_searching ? Icons.close_rounded : Icons.search_rounded),
            onPressed: () => setState(() {
              _searching = !_searching;
              _search = '';
            }),
          ),
        ],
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
          : Stack(
              children: [
                ListView(
                  padding: const EdgeInsets.only(bottom: 24),
                  children: [
                    if (canGroup && widget.forCall)
                      ListTile(
                        leading: CircleAvatar(
                          radius: 24,
                          backgroundColor: theme.colorScheme.primary,
                          child: Icon(
                            Icons.video_call_rounded,
                            color: theme.colorScheme.onPrimary,
                          ),
                        ),
                        title: const Text(
                          'New meeting',
                          style: TextStyle(fontWeight: FontWeight.w600),
                        ),
                        subtitle: const Text(
                          'Pick people and call them all together',
                        ),
                        trailing: const Icon(Icons.chevron_right_rounded),
                        onTap: () => Navigator.pushReplacement(
                          context,
                          MaterialPageRoute(
                            builder: (_) =>
                                NewGroupPage(people: _people, meeting: true),
                          ),
                        ),
                      ),
                    if (canGroup && !widget.forCall)
                      ListTile(
                        leading: CircleAvatar(
                          radius: 24,
                          backgroundColor: theme.colorScheme.primary,
                          child: Icon(
                            Icons.group_add_rounded,
                            color: theme.colorScheme.onPrimary,
                          ),
                        ),
                        title: const Text(
                          'New group',
                          style: TextStyle(fontWeight: FontWeight.w600),
                        ),
                        trailing: const Icon(Icons.chevron_right_rounded),
                        onTap: () => Navigator.pushReplacement(
                          context,
                          MaterialPageRoute(
                            builder: (_) => NewGroupPage(people: _people),
                          ),
                        ),
                      ),
                    for (final dept in depts) ...[
                      _DeptHeader(dept),
                      for (final p in byDept[dept]!)
                        ListTile(
                          leading: ChatAvatar(
                            name: p.name,
                            path: p.avatar,
                            status: p.imStatus,
                          ),
                          title: Text(
                            p.name,
                            style: const TextStyle(fontWeight: FontWeight.w600),
                          ),
                          subtitle: Text(
                            [
                              p.job,
                              if (p.isPortal) 'External',
                            ].where((s) => s.isNotEmpty).join(' · '),
                          ),
                          trailing: const Icon(Icons.chevron_right_rounded),
                          onTap: () => _pick(p),
                        ),
                    ],
                    if (visible.isEmpty)
                      const Padding(
                        padding: EdgeInsets.all(40),
                        child: Center(child: Text('Nobody matches.')),
                      ),
                  ],
                ),
                if (_opening) const LinearProgressIndicator(),
              ],
            ),
    );
  }
}

class _DeptHeader extends StatelessWidget {
  const _DeptHeader(this.label);
  final String label;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 4),
      child: Row(
        children: [
          Text(
            label,
            style: theme.textTheme.labelMedium?.copyWith(
              color: theme.colorScheme.onSurfaceVariant,
            ),
          ),
          const SizedBox(width: 10),
          Expanded(child: Divider(color: theme.colorScheme.outlineVariant)),
        ],
      ),
    );
  }
}

/// Pick members and a name; the group opens straight away. With [meeting]
/// it also starts a video call, which rings everyone picked.
class NewGroupPage extends StatefulWidget {
  const NewGroupPage({super.key, required this.people, this.meeting = false});
  final List<ChatPerson> people;
  final bool meeting;

  @override
  State<NewGroupPage> createState() => _NewGroupPageState();
}

class _NewGroupPageState extends State<NewGroupPage> {
  final _name = TextEditingController();
  final Set<int> _picked = {};
  bool _saving = false;

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  Future<void> _create() async {
    if (_picked.isEmpty) return;
    setState(() => _saving = true);
    final r = await ChatApi.createGroup(_name.text.trim(), _picked.toList());
    if (!mounted) return;
    setState(() => _saving = false);
    if (!r.ok) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(denialText(r.error, r.message))));
      return;
    }
    final conversation = ChatConversation.fromJson(r.data);
    ChatStore.instance.upsert(conversation);
    Navigator.pushReplacement(
      context,
      MaterialPageRoute(
        builder: (_) => ConversationPage(conversation: conversation),
      ),
    );
    if (widget.meeting) {
      final nav = Navigator.of(context, rootNavigator: true);
      await CallManager.instance.start(
        nav.context,
        channelId: conversation.id,
        name: conversation.name,
        avatar: conversation.avatar,
        video: true,
        group: true,
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(
          '${widget.meeting ? 'New meeting' : 'New group'}${_picked.isEmpty ? '' : ' · ${_picked.length}'}',
        ),
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.all(16),
            child: TextField(
              controller: _name,
              maxLength: 80,
              decoration: InputDecoration(
                labelText: widget.meeting ? 'Meeting name' : 'Group name',
                prefixIcon: const Icon(Icons.groups_rounded),
              ),
            ),
          ),
          Expanded(
            child: ListView(
              children: [
                for (final p in widget.people)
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
                    ),
                    title: Text(p.name),
                    subtitle: Text(
                      [
                        p.job,
                        p.department,
                      ].where((s) => s.isNotEmpty).join(' · '),
                    ),
                  ),
              ],
            ),
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _picked.isEmpty || _saving ? null : _create,
        icon: _saving
            ? const SizedBox(
                width: 18,
                height: 18,
                child: CircularProgressIndicator(strokeWidth: 2),
              )
            : const Icon(Icons.check_rounded),
        label: Text(widget.meeting ? 'Start video call' : 'Create group'),
      ),
    );
  }
}
