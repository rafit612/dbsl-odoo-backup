import 'meetings_page.dart';
import '../../about/module_locked_view.dart';
import 'package:material_ui/material_ui.dart';

import '../../call/call_manager.dart';
import '../data/chat_api.dart';
import '../data/chat_models.dart';
import '../data/chat_store.dart';
import '../widgets/chat_widgets.dart';
import 'contact_picker_page.dart';
import 'conversation_page.dart';

/// The Chat tab: conversations and the call log, like a messenger.
class ChatHomePage extends StatefulWidget {
  const ChatHomePage({super.key});

  @override
  State<ChatHomePage> createState() => _ChatHomePageState();
}

class _ChatHomePageState extends State<ChatHomePage>
    with SingleTickerProviderStateMixin {
  late final TabController _tabs = TabController(length: 3, vsync: this)
    ..addListener(() => setState(() {}));
  final _store = ChatStore.instance;
  final _meetingsKey = GlobalKey<MeetingsTabState>();

  List<CallLogEntry> _calls = [];
  bool _callsLoading = false;
  bool _callsLoaded = false;
  String _search = '';
  bool _searching = false;

  @override
  void initState() {
    super.initState();
    _store.addListener(_changed);
    if (_store.capabilities == null) _store.start();
  }

  @override
  void dispose() {
    _store.removeListener(_changed);
    _tabs.dispose();
    super.dispose();
  }

  void _changed() {
    if (mounted) setState(() {});
  }

  Future<void> _loadCalls() async {
    setState(() => _callsLoading = true);
    final r = await ChatApi.calls(limit: 100);
    if (!mounted) return;
    setState(() {
      _callsLoading = false;
      _callsLoaded = true;
      if (r.ok) {
        _calls = (r.data['calls'] as List? ?? const [])
            .whereType<Map>()
            .map((e) => CallLogEntry.fromJson(Map<String, Object?>.from(e)))
            .toList();
      }
    });
  }

  void _open(ChatConversation c) {
    Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => ConversationPage(conversation: c)),
    ).then((_) => _store.refreshConversations());
  }

  void _newChat({bool forCall = false}) {
    Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => ContactPickerPage(forCall: forCall)),
    ).then((_) {
      _store.refreshConversations();
      if (forCall) _loadCalls();
    });
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final caps = _store.capabilities;
    if (_tabs.index == 1 && !_callsLoaded && !_callsLoading) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _loadCalls());
    }
    if (caps != null && !caps.chat) {
      return _Blocked(denial: caps.chatDenied);
    }
    final unreadChats = _store.conversations.where((c) => c.unread > 0).length;
    return Scaffold(
      backgroundColor: theme.scaffoldBackgroundColor,
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 12, 20, 16),
            child: Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Your team, connected',
                        style: theme.textTheme.titleLarge,
                      ),
                      const SizedBox(height: 4),
                      Text(
                        'Conversations that keep work moving.',
                        style: theme.textTheme.bodySmall,
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
            child: Row(
              children: [
                Expanded(
                  child: _searching
                      ? TextField(
                          autofocus: true,
                          decoration: const InputDecoration(
                            hintText: 'Search chats',
                            prefixIcon: Icon(Icons.search_rounded),
                            isDense: true,
                          ),
                          onChanged: (v) =>
                              setState(() => _search = v.trim().toLowerCase()),
                        )
                      : _SegmentTabs(
                          controller: _tabs,
                          labels: [
                            unreadChats > 0 ? 'Chats ($unreadChats)' : 'Chats',
                            'Calls',
                            'Meetings',
                          ],
                        ),
                ),
                IconButton(
                  tooltip: _searching ? 'Close search' : 'Search',
                  icon: Icon(
                    _searching ? Icons.close_rounded : Icons.search_rounded,
                  ),
                  onPressed: () => setState(() {
                    _searching = !_searching;
                    _search = '';
                  }),
                ),
              ],
            ),
          ),
          Expanded(
            child: TabBarView(
              controller: _tabs,
              children: [
                _chatList(theme),
                _callList(theme),
                MeetingsTab(key: _meetingsKey),
              ],
            ),
          ),
        ],
      ),
      floatingActionButton: caps == null || _tabs.index == 2
          ? null
          : FloatingActionButton(
              tooltip: _tabs.index == 0 ? 'New chat' : 'New call',
              onPressed: () => _newChat(forCall: _tabs.index == 1),
              child: Icon(
                _tabs.index == 0 ? Icons.chat_rounded : Icons.add_call,
              ),
            ),
    );
  }

  Widget _chatList(ThemeData theme) {
    if (_store.notInstalled) {
      return ModuleLockedView(
        moduleId: 'dotbd_kormi_chat',
        onRetry: _store.start,
      );
    }
    if (_store.loadError != null && _store.conversations.isEmpty) {
      return _Empty(
        icon: Icons.cloud_off_rounded,
        title: 'Chat is not available',
        body: _store.loadError!,
        action: 'Try again',
        onAction: _store.start,
      );
    }
    if (_store.capabilities == null ||
        (_store.loadingConversations && _store.conversations.isEmpty)) {
      return const Center(child: CircularProgressIndicator());
    }
    final rows = _store.conversations
        .where((c) => _search.isEmpty || c.name.toLowerCase().contains(_search))
        .toList();
    // Starred chats first, each part in its usual order.
    final favorites = rows.where((c) => c.favorite).toList();
    rows
      ..removeWhere((c) => c.favorite)
      ..insertAll(0, favorites);
    if (rows.isEmpty) {
      return _Empty(
        icon: Icons.forum_outlined,
        title: _search.isEmpty ? 'No chats yet' : 'No chat matches',
        body: _search.isEmpty
            ? 'You don’t have a chat history yet.'
            : 'Try another name.',
        action: _search.isEmpty ? 'Start chat' : null,
        onAction: _newChat,
      );
    }
    return RefreshIndicator(
      onRefresh: _store.refreshConversations,
      child: ListView.builder(
        padding: const EdgeInsets.only(bottom: 96),
        itemCount: rows.length,
        itemBuilder: (_, i) => _ConversationTile(
          conversation: rows[i],
          typing: _store.typingLabel(rows[i].id, group: rows[i].isGroup),
          onTap: () => _open(rows[i]),
          onLongPress: (_store.capabilities?.favorites ?? false)
              ? () => _toggleFavorite(rows[i])
              : null,
        ),
      ),
    );
  }

  /// Star or unstar (Odoo 20's favorite channels; the web sees it too).
  Future<void> _toggleFavorite(ChatConversation c) async {
    final on = !c.favorite;
    setState(() => c.favorite = on);
    final r = await ChatApi.favorite(c.id, on);
    if (!mounted) return;
    if (!r.ok) setState(() => c.favorite = !on);
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          r.ok
              ? (on ? 'Added to favorites' : 'Removed from favorites')
              : denialText(r.error, r.message),
        ),
        duration: const Duration(seconds: 2),
      ),
    );
  }

  Widget _callList(ThemeData theme) {
    if (_callsLoading && _calls.isEmpty) {
      return const Center(child: CircularProgressIndicator());
    }
    final rows = _calls
        .where((c) => _search.isEmpty || c.name.toLowerCase().contains(_search))
        .toList();
    if (rows.isEmpty) {
      return _Empty(
        icon: Icons.call_outlined,
        title: 'No calls yet',
        body: 'Voice and video calls with colleagues appear here.',
        action: 'Start a call',
        onAction: () => _newChat(forCall: true),
      );
    }
    return RefreshIndicator(
      onRefresh: _loadCalls,
      child: ListView.builder(
        padding: const EdgeInsets.only(bottom: 96),
        itemCount: rows.length,
        itemBuilder: (_, i) => _CallTile(entry: rows[i], onChanged: _loadCalls),
      ),
    );
  }
}

class _SegmentTabs extends StatelessWidget {
  const _SegmentTabs({required this.controller, required this.labels});
  final TabController controller;
  final List<String> labels;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      height: 42,
      padding: const EdgeInsets.all(4),
      decoration: BoxDecoration(
        color: scheme.surfaceContainerHighest,
        borderRadius: BorderRadius.circular(12),
      ),
      child: TabBar(
        controller: controller,
        dividerColor: Colors.transparent,
        indicatorSize: TabBarIndicatorSize.tab,
        indicator: BoxDecoration(
          color: scheme.primary,
          borderRadius: BorderRadius.circular(9),
        ),
        labelColor: scheme.onPrimary,
        unselectedLabelColor: scheme.onSurfaceVariant,
        labelStyle: const TextStyle(fontWeight: FontWeight.w600),
        tabs: [for (final l in labels) Tab(text: l, height: 34)],
      ),
    );
  }
}

class _ConversationTile extends StatelessWidget {
  const _ConversationTile({
    required this.conversation,
    required this.onTap,
    this.onLongPress,
    this.typing,
  });
  final ChatConversation conversation;
  final VoidCallback onTap;
  final VoidCallback? onLongPress;
  final String? typing;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final c = conversation;
    final last = c.lastMessage;
    final unread = c.unread > 0;
    final muted = theme.colorScheme.onSurfaceVariant;
    String preview =
        last?.preview ?? (c.isGroup ? '${c.memberCount} members' : '');
    if (last != null && c.isGroup && !last.mine && last.authorName.isNotEmpty) {
      preview = '${last.authorName.split(' ').first}: $preview';
    }
    return InkWell(
      onTap: onTap,
      onLongPress: onLongPress,
      child: Container(
        margin: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
        decoration: BoxDecoration(
          color: theme.colorScheme.surface,
          borderRadius: BorderRadius.circular(20),
          border: Border.all(
            color: unread
                ? theme.colorScheme.primary.withValues(alpha: 0.22)
                : theme.colorScheme.outlineVariant,
          ),
        ),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
        child: Row(
          children: [
            ChatAvatar(
              name: c.name,
              path: c.avatar,
              status: c.peer?.imStatus,
              group: c.isGroup,
            ),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          c.isChannel ? '# ${c.name}' : c.name,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: theme.textTheme.titleSmall?.copyWith(
                            fontWeight: unread
                                ? FontWeight.w700
                                : FontWeight.w600,
                          ),
                        ),
                      ),
                      if (c.favorite)
                        const Padding(
                          padding: EdgeInsets.only(left: 4),
                          child: Icon(
                            Icons.star_rounded,
                            size: 16,
                            color: Color(0xFFF59E0B),
                          ),
                        ),
                      if (c.muted)
                        Padding(
                          padding: const EdgeInsets.only(left: 4),
                          child: Icon(
                            Icons.notifications_off_outlined,
                            size: 15,
                            color: muted,
                          ),
                        ),
                      const SizedBox(width: 6),
                      Text(
                        listTime(c.lastActivity),
                        style: theme.textTheme.labelSmall?.copyWith(
                          color: unread ? theme.colorScheme.primary : muted,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 3),
                  Row(
                    children: [
                      if (typing == null && last != null && last.mine) ...[
                        MessageTicks(state: last.state, size: 15),
                        const SizedBox(width: 3),
                      ],
                      Expanded(
                        child: Text(
                          typing ?? preview,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: theme.textTheme.bodySmall?.copyWith(
                            color: typing != null
                                ? theme.colorScheme.primary
                                : muted,
                            fontStyle: typing != null ? FontStyle.italic : null,
                            fontWeight: unread ? FontWeight.w600 : null,
                          ),
                        ),
                      ),
                      if (c.callActive)
                        Padding(
                          padding: const EdgeInsets.only(left: 6),
                          child: Icon(
                            Icons.call_rounded,
                            size: 16,
                            color: Colors.green.shade600,
                          ),
                        ),
                      if (unread)
                        Container(
                          margin: const EdgeInsets.only(left: 6),
                          padding: const EdgeInsets.symmetric(
                            horizontal: 7,
                            vertical: 2,
                          ),
                          decoration: BoxDecoration(
                            color: c.muted ? muted : theme.colorScheme.primary,
                            borderRadius: BorderRadius.circular(10),
                          ),
                          child: Text(
                            c.unread > 99 ? '99+' : '${c.unread}',
                            style: TextStyle(
                              color: theme.colorScheme.onPrimary,
                              fontSize: 11,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ),
                    ],
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _CallTile extends StatelessWidget {
  const _CallTile({required this.entry, required this.onChanged});
  final CallLogEntry entry;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final e = entry;
    final red = Colors.red.shade400;
    final arrowColor = e.missed ? red : Colors.green.shade600;
    final label = [
      listTime(e.start),
      if (e.duration > 0) durationText(e.duration),
      if (e.state == 'declined' && e.outgoing) 'declined',
      if (e.state == 'missed' && e.outgoing) 'no answer',
    ].join(' · ');
    return ListTile(
      leading: ChatAvatar(name: e.name, path: e.avatar, group: e.isGroup),
      title: Text(
        e.name,
        style: TextStyle(
          fontWeight: FontWeight.w600,
          color: e.missed ? red : null,
        ),
      ),
      subtitle: Row(
        children: [
          Icon(
            e.outgoing ? Icons.call_made_rounded : Icons.call_received_rounded,
            size: 15,
            color: arrowColor,
          ),
          const SizedBox(width: 4),
          Expanded(child: Text(label, style: theme.textTheme.bodySmall)),
        ],
      ),
      trailing: IconButton(
        tooltip: e.video ? 'Video call' : 'Voice call',
        icon: Icon(
          e.video ? Icons.videocam_outlined : Icons.call_outlined,
          color: theme.colorScheme.primary,
        ),
        onPressed: () async {
          await CallManager.instance.start(
            context,
            channelId: e.channelId,
            name: e.name,
            avatar: e.avatar,
            video: e.video,
            group: e.isGroup,
          );
          onChanged();
        },
      ),
      onTap: () => showModalBottomSheet(
        context: context,
        showDragHandle: true,
        builder: (_) => _CallInfo(entry: e),
      ),
    );
  }
}

class _CallInfo extends StatelessWidget {
  const _CallInfo({required this.entry});
  final CallLogEntry entry;

  @override
  Widget build(BuildContext context) {
    final e = entry;
    final theme = Theme.of(context);
    final outcome = switch (e.state) {
      'ended' => e.outgoing ? 'Outgoing' : 'Incoming',
      'missed' => e.outgoing ? 'No answer' : 'Missed',
      'declined' => 'Declined',
      _ => 'In progress',
    };
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 0, 20, 28),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              ChatAvatar(name: e.name, path: e.avatar, group: e.isGroup),
              const SizedBox(width: 14),
              Expanded(child: Text(e.name, style: theme.textTheme.titleMedium)),
            ],
          ),
          const SizedBox(height: 16),
          Text('Details', style: theme.textTheme.labelMedium),
          const Divider(),
          ListTile(
            contentPadding: EdgeInsets.zero,
            leading: Icon(
              e.outgoing
                  ? Icons.call_made_rounded
                  : Icons.call_received_rounded,
            ),
            title: Text(outcome),
            subtitle: Text(
              '${e.video ? 'Video' : 'Voice'} · ${listTime(e.start)}',
            ),
            trailing: Text(e.duration > 0 ? durationText(e.duration) : ''),
          ),
        ],
      ),
    );
  }
}

class _Empty extends StatelessWidget {
  const _Empty({
    required this.icon,
    required this.title,
    required this.body,
    this.action,
    this.onAction,
  });
  final IconData icon;
  final String title;
  final String body;
  final String? action;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return ListView(
      padding: const EdgeInsets.all(32),
      children: [
        const SizedBox(height: 60),
        Icon(
          icon,
          size: 72,
          color: theme.colorScheme.primary.withValues(alpha: 0.5),
        ),
        const SizedBox(height: 16),
        Text(
          title,
          textAlign: TextAlign.center,
          style: theme.textTheme.titleLarge,
        ),
        const SizedBox(height: 6),
        Text(
          body,
          textAlign: TextAlign.center,
          style: theme.textTheme.bodyMedium,
        ),
        if (action != null) ...[
          const SizedBox(height: 20),
          Center(
            child: FilledButton.icon(
              onPressed: onAction,
              icon: const Icon(Icons.chat_bubble_outline_rounded),
              label: Text(action!),
            ),
          ),
        ],
      ],
    );
  }
}

class _Blocked extends StatelessWidget {
  const _Blocked({this.denial});
  final ChatDenial? denial;

  @override
  Widget build(BuildContext context) {
    return _Empty(
      icon: Icons.block_rounded,
      title: 'Chat is not available',
      body: denialText(denial?.code, denial?.message),
    );
  }
}
