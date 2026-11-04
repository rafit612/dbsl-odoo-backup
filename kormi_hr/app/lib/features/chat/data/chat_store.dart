import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../../core/const/keys/global_keys.dart';
import '../../../core/notifications/kormi_notification_service.dart';
import '../pages/conversation_page.dart';

import 'chat_api.dart';
import 'chat_models.dart';
import 'odoo_bus.dart';
import '../../about/about_data.dart';

/// Someone typing in a conversation, and until when to believe it.
class TypingState {
  const TypingState(this.name, this.until);
  final String name;
  final DateTime until;
}

/// Chat state for the whole app: what this person may do, their
/// conversations, the unread total for the Chat tab, and who is typing.
///
/// It listens to the bus once and fans events out; an open conversation
/// listens to [channelEvents] for its own channel only.
class ChatStore extends ChangeNotifier {
  ChatStore._();
  static final ChatStore instance = ChatStore._();

  ChatCapabilities? capabilities;
  String? loadError;
  List<ChatConversation> conversations = [];
  bool loadingConversations = false;

  /// Unread messages across all chats, for the bottom bar badge.
  final ValueNotifier<int> unreadTotal = ValueNotifier(0);

  /// channel id → partner id → typing.
  final Map<int, Map<int, TypingState>> typing = {};

  /// The conversation on screen right now, so its messages are marked seen
  /// rather than counted as unread.
  int? openChannelId;

  final _channelEvents = StreamController<BusEvent>.broadcast();
  Stream<BusEvent> get channelEvents => _channelEvents.stream;

  /// Call events (incoming, ended, signalling) for the call manager.
  final _callEvents = StreamController<BusEvent>.broadcast();
  Stream<BusEvent> get callEvents => _callEvents.stream;

  StreamSubscription<BusEvent>? _busSub;
  Timer? _refreshDebounce;
  Timer? _typingSweep;
  bool _started = false;

  int get myPartnerId => capabilities?.partnerId ?? 0;

  /// Kormi Chat is not installed on this Odoo: the Chat tab shows what it
  /// would add and how to get it.
  bool notInstalled = false;

  /// Load settings, open the bus and the conversation list. Called once the
  /// home screen is up; safe to call again (it refreshes).
  Future<void> start() async {
    final result = await ChatApi.settings();
    notInstalled =
        !result.ok &&
        (result.error == 'endpoint_missing' ||
            await kormiModuleMissing('dotbd_kormi_chat') == true);
    if (!result.ok) {
      loadError = result.error == 'endpoint_missing'
          ? 'Chat is not installed on this Odoo server.'
          : result.displayMessage;
      notifyListeners();
      return;
    }
    capabilities = ChatCapabilities.fromJson(result.data);
    loadError = null;
    notifyListeners();
    if (!capabilities!.chat) return;
    if (!_started) {
      _started = true;
      _busSub = OdooBus.instance.events.listen(_onBus);
      _typingSweep = Timer.periodic(
        const Duration(seconds: 2),
        (_) => _sweepTyping(),
      );
    }
    await OdooBus.instance.start(
      version: capabilities!.busVersion,
      odooMajor: capabilities!.odooMajor,
      lastId: capabilities!.busLastId,
    );
    await refreshConversations();
  }

  Future<void> stop() async {
    await OdooBus.instance.stop();
    await _busSub?.cancel();
    _busSub = null;
    _typingSweep?.cancel();
    _started = false;
    conversations = [];
    capabilities = null;
    unreadTotal.value = 0;
  }

  Future<void> refreshConversations() async {
    loadingConversations = true;
    notifyListeners();
    final result = await ChatApi.conversations(limit: 200);
    loadingConversations = false;
    if (result.ok) {
      final rows = (result.data['conversations'] as List? ?? const [])
          .whereType<Map>()
          .map((e) => ChatConversation.fromJson(Map<String, Object?>.from(e)))
          .toList();
      // The open conversation is being read right now: a refresh that left
      // before its "seen" reached the server must not bring its count back.
      for (final c in rows) {
        if (c.id == openChannelId) c.unread = 0;
      }
      conversations = rows;
      loadError = null;
      _recount();
    } else {
      loadError = result.displayMessage;
    }
    notifyListeners();
  }

  void _recount() {
    unreadTotal.value = conversations
        .where((c) => !c.muted && c.id != openChannelId)
        .fold<int>(0, (sum, c) => sum + c.unread);
  }

  /// The conversation was opened: its unread count goes to zero here and the
  /// server is told everything is seen.
  void markOpened(int channelId) {
    openChannelId = channelId;
    for (final c in conversations) {
      if (c.id == channelId) c.unread = 0;
    }
    _recount();
    notifyListeners();
    // Refresh once the server has it, so every list agrees (a refresh that
    // raced ahead of this used to bring the old count back until the next
    // message was sent).
    ChatApi.seen(channelId).then((_) => _scheduleRefresh());
    KormiNotificationService.instance.clearChat(channelId);
  }

  /// Open a conversation by id (from a notification tap).
  Future<void> openChannel(int channelId) async {
    if (capabilities == null) await start();
    var match = conversations.where((c) => c.id == channelId);
    if (match.isEmpty) {
      await refreshConversations();
      match = conversations.where((c) => c.id == channelId);
    }
    final nav = navigatorKey.currentState;
    if (nav == null || match.isEmpty) return;
    nav.push(
      MaterialPageRoute(
        builder: (_) => ConversationPage(conversation: match.first),
      ),
    );
  }

  void markClosed(int channelId) {
    if (openChannelId == channelId) openChannelId = null;
    // Just read: keep it at zero here, then let the server confirm.
    for (final c in conversations) {
      if (c.id == channelId) c.unread = 0;
    }
    _recount();
    notifyListeners();
    ChatApi.seen(channelId).then((_) => _scheduleRefresh());
  }

  void upsert(ChatConversation conversation) {
    final i = conversations.indexWhere((c) => c.id == conversation.id);
    if (i >= 0) {
      conversations[i] = conversation;
    } else {
      conversations.insert(0, conversation);
    }
    _recount();
    notifyListeners();
  }

  void _scheduleRefresh() {
    _refreshDebounce?.cancel();
    _refreshDebounce = Timer(
      const Duration(milliseconds: 600),
      refreshConversations,
    );
  }

  void _onBus(BusEvent event) {
    switch (event.type) {
      case 'kormi.chat/message':
        final channelId = event.channelId;
        final messageId = event.payload['message_id'];
        final author = event.payload['author_id'];
        final isNew = event.payload['updated'] != true;
        if (channelId != null &&
            isNew &&
            messageId is num &&
            author != myPartnerId) {
          // The phone has it: tell the sender (the second grey tick).
          if (channelId == openChannelId) {
            ChatApi.seen(channelId, messageId: messageId.toInt());
          } else {
            ChatApi.delivered(channelId, messageId.toInt());
          }
          typing[channelId]?.remove(author);
        }
        _channelEvents.add(event);
        _scheduleRefresh();
      case 'kormi.chat/joined':
        // Someone added us to a group: it belongs in the list now.
        _scheduleRefresh();
      case 'kormi.chat/receipt':
      case 'kormi.chat/poll':
        _channelEvents.add(event);
      case 'kormi.chat/typing':
        final channelId = event.channelId;
        final partner = event.payload['partner_id'];
        if (channelId == null || partner is! num) break;
        final map = typing.putIfAbsent(channelId, () => {});
        if (event.payload['is_typing'] == true) {
          map[partner.toInt()] = TypingState(
            '${event.payload['name'] ?? ''}',
            DateTime.now().add(const Duration(seconds: 6)),
          );
        } else {
          map.remove(partner.toInt());
        }
        notifyListeners();
        _channelEvents.add(event);
      case 'kormi.call/state':
        final channelId = event.channelId;
        final count = event.payload['count'];
        if (channelId == null || count is! num) break;
        for (final c in conversations) {
          if (c.id == channelId) {
            c.callCount = count.toInt();
            c.callActive = c.callCount > 0;
          }
        }
        notifyListeners();
      case 'kormi.call/recording':
        final channelId = event.channelId;
        if (channelId == null) break;
        final on = event.payload['on'] == true;
        for (final c in conversations) {
          if (c.id == channelId)
            c.recordingBy = on ? '${event.payload['by'] ?? ''}' : null;
        }
        notifyListeners();
        _callEvents.add(event);
      case 'kormi.call/incoming':
      case 'kormi.call/ringing':
      case 'kormi.call/moved':
      case 'kormi.call/ended':
      case 'discuss.channel.rtc.session/peer_notification':
      case 'discuss.channel.rtc.session/ended':
        _callEvents.add(event);
        if (event.type == 'kormi.call/ended') _scheduleRefresh();
    }
  }

  void _sweepTyping() {
    final now = DateTime.now();
    var changed = false;
    for (final map in typing.values) {
      final before = map.length;
      map.removeWhere((_, t) => t.until.isBefore(now));
      changed |= map.length != before;
    }
    if (changed) notifyListeners();
  }

  /// "Rafi is typing…", or null.
  String? typingLabel(int channelId, {bool group = false}) {
    final map = typing[channelId];
    if (map == null || map.isEmpty) return null;
    if (!group) return 'typing…';
    final names = map.values.map((t) => t.name.split(' ').first).toList();
    return names.length == 1
        ? '${names.first} is typing…'
        : '${names.length} people are typing…';
  }
}
