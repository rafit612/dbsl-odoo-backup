import 'dart:async';
import 'dart:io';

import 'package:emoji_picker_flutter/emoji_picker_flutter.dart';
import 'package:file_picker/file_picker.dart';
import '../../../core/utils/picked_file.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:image_picker/image_picker.dart';
import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';
import 'package:share_plus/share_plus.dart';

import '../../call/call_manager.dart';
import '../data/chat_api.dart';
import '../data/chat_models.dart';
import '../data/chat_store.dart';
import '../widgets/chat_widgets.dart';
import '../widgets/poll_card.dart';
import '../widgets/message_bubble.dart';
import 'people_picker_page.dart';

const _quickReactions = ['👍', '❤️', '😂', '😮', '😢', '🙏'];

class ConversationPage extends StatefulWidget {
  const ConversationPage({super.key, required this.conversation});
  final ChatConversation conversation;

  @override
  State<ConversationPage> createState() => _ConversationPageState();
}

class _ConversationPageState extends State<ConversationPage>
    with WidgetsBindingObserver {
  final _store = ChatStore.instance;
  final _text = TextEditingController();

  // "@" mentions: the group's people (loaded on the first "@"), who has
  // been picked ("@Name" → contact id), and what is typed after the "@".
  List<ChatPerson>? _people;
  final Map<String, int> _picked = {};
  String? _mentionQuery;
  final _scroll = ScrollController();
  final _focus = FocusNode();
  final _recorder = AudioRecorder();

  late ChatConversation _conv = widget.conversation;
  final List<ChatMessage> _messages = [];
  bool _loading = true;
  bool _loadingOlder = false;
  bool _hasMore = true;
  int _pinnedCount = 0;
  String? _error;

  ChatMessage? _replyTo;
  ChatMessage? _editing;
  bool _showEmoji = false;
  bool _uploading = false;

  bool _recording = false;
  DateTime? _recordStart;
  Timer? _recordTick;

  Timer? _typingIdle;
  DateTime _lastTypingSent = DateTime.fromMillisecondsSinceEpoch(0);

  StreamSubscription? _events;

  int get _channelId => _conv.id;
  ChatCapabilities? get _caps => _store.capabilities;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _store.addListener(_storeChanged);
    _store.markOpened(_channelId);
    _events = _store.channelEvents
        .where((e) => e.channelId == _channelId)
        .listen(_onEvent);
    _scroll.addListener(() {
      if (_scroll.position.pixels > _scroll.position.maxScrollExtent - 300) {
        _loadOlder();
      }
    });
    _text.addListener(_onTyping);
    _load();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _store.removeListener(_storeChanged);
    _store.markClosed(_channelId);
    _events?.cancel();
    _typingIdle?.cancel();
    _recordTick?.cancel();
    if (_recording) _recorder.stop();
    _recorder.dispose();
    ChatApi.typing(_channelId, false);
    _text.dispose();
    _scroll.dispose();
    _focus.dispose();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _store.markOpened(_channelId);
      _refreshLatest();
    } else if (state == AppLifecycleState.paused) {
      _store.markClosed(_channelId);
    }
  }

  void _storeChanged() {
    final fresh = _store.conversations.where((c) => c.id == _channelId);
    if (fresh.isNotEmpty) _conv = fresh.first;
    if (mounted) setState(() {});
  }

  // ── Loading ──────────────────────────────────────────────────────────────

  List<ChatMessage> _parse(Map<String, Object?> data) =>
      (data['messages'] as List? ?? const [])
          .whereType<Map>()
          .map((e) => ChatMessage.fromJson(Map<String, Object?>.from(e)))
          .toList();

  Future<void> _load() async {
    final r = await ChatApi.messages(_channelId);
    if (!mounted) return;
    setState(() {
      _loading = false;
      if (r.ok) {
        _messages
          ..clear()
          ..addAll(_parse(r.data));
        _hasMore = r.data['has_more'] == true;
        _pinnedCount = (r.data['pinned_count'] as num?)?.toInt() ?? 0;
      } else {
        _error = denialText(r.error, r.message);
      }
    });
  }

  Future<void> _loadOlder() async {
    if (_loadingOlder || !_hasMore || _messages.isEmpty) return;
    _loadingOlder = true;
    final r = await ChatApi.messages(_channelId, beforeId: _messages.last.id);
    _loadingOlder = false;
    if (!mounted || !r.ok) return;
    setState(() {
      _messages.addAll(_parse(r.data));
      _hasMore = r.data['has_more'] == true;
    });
  }

  /// Newest page again, merged by id: picks up new messages, edits,
  /// deletions, reactions and tick changes in one go.
  Future<void> _refreshLatest() async {
    final r = await ChatApi.messages(_channelId);
    if (!mounted || !r.ok) return;
    final fresh = _parse(r.data);
    setState(() {
      _messages.removeWhere(
        (m) => m.localKey == null && fresh.any((f) => f.id == m.id),
      );
      final pending = _messages.where((m) => m.localKey != null).toList();
      _messages.removeWhere((m) => m.localKey != null);
      _messages.addAll(fresh);
      _messages.sort((a, b) => b.id.compareTo(a.id));
      _messages.insertAll(0, pending);
      _pinnedCount = (r.data['pinned_count'] as num?)?.toInt() ?? _pinnedCount;
    });
  }

  void _onEvent(dynamic event) {
    switch (event.type as String) {
      case 'kormi.chat/message':
      case 'kormi.chat/receipt':
        _refreshLatest();
      case 'kormi.chat/poll':
        final id = event.payload['message_id'];
        if (id is num) _reloadMessage(id.toInt());
    }
  }

  /// Someone voted, or the poll ended: this one message, as it is now.
  Future<void> _reloadMessage(int id) async {
    if (!_messages.any((m) => m.id == id)) return;
    final r = await ChatApi.message(_channelId, id);
    if (!mounted || !r.ok) return;
    setState(() {
      final j = _messages.indexWhere((m) => m.id == id);
      if (j >= 0) _messages[j] = ChatMessage.fromJson(r.data);
    });
  }

  Future<void> _createPoll() async {
    final poll = await askNewPoll(context);
    if (poll == null || !mounted) return;
    final r = await ChatApi.pollCreate(
      _channelId,
      question: poll['question']! as String,
      options: (poll['options']! as List).cast<String>(),
      minutes: poll['minutes']! as int,
      multiple: poll['multiple']! as bool,
    );
    if (!mounted) return;
    if (!r.ok) {
      _snack(denialText(r.error, r.message));
      return;
    }
    setState(() => _messages.insert(0, ChatMessage.fromJson(r.data)));
  }

  // ── Typing ───────────────────────────────────────────────────────────────

  /// A "@word" right before the cursor, in a group: show who it could be.
  void _updateMention() {
    if (!_conv.isGroup) {
      _mentionQuery = null;
      return;
    }
    final at = _text.selection.isValid && _text.selection.baseOffset >= 0
        ? _text.selection.baseOffset
        : _text.text.length;
    final m = RegExp(
      r'(?:^|\s)@([^\s@]{0,30})$',
    ).firstMatch(_text.text.substring(0, at));
    _mentionQuery = m?.group(1);
    if (_mentionQuery != null && _people == null) _loadPeople();
  }

  Future<void> _loadPeople() async {
    _people = const [];
    final r = await ChatApi.groupMembers(_channelId);
    if (!mounted || !r.ok) return;
    final me = _store.capabilities?.partnerId ?? 0;
    setState(
      () => _people = (r.data['members'] as List? ?? const [])
          .whereType<Map>()
          .map((e) => ChatPerson.fromJson(Map<String, Object?>.from(e)))
          .where((p) => p.partnerId != me)
          .toList(),
    );
  }

  void _pickMention(String name, int? partnerId) {
    final at = _text.selection.isValid && _text.selection.baseOffset >= 0
        ? _text.selection.baseOffset
        : _text.text.length;
    final before = _text.text.substring(0, at);
    final start = before.lastIndexOf('@');
    if (start < 0) return;
    final insert = '@$name ';
    _text.value = TextEditingValue(
      text: before.substring(0, start) + insert + _text.text.substring(at),
      selection: TextSelection.collapsed(offset: start + insert.length),
    );
    if (partnerId != null) _picked['@$name'] = partnerId;
    setState(() => _mentionQuery = null);
  }

  Widget _mentionList(ThemeData theme) {
    final q = (_mentionQuery ?? '').toLowerCase();
    final people = (_people ?? const <ChatPerson>[])
        .where((p) => p.name.toLowerCase().contains(q))
        .take(5)
        .toList();
    final everyone = 'everyone'.startsWith(q);
    if (people.isEmpty && !everyone) return const SizedBox.shrink();
    return Container(
      constraints: const BoxConstraints(maxHeight: 240),
      margin: const EdgeInsets.only(bottom: 6),
      decoration: BoxDecoration(
        color: theme.colorScheme.surfaceContainerHighest,
        borderRadius: BorderRadius.circular(12),
      ),
      child: ListView(
        shrinkWrap: true,
        padding: EdgeInsets.zero,
        children: [
          if (everyone)
            ListTile(
              dense: true,
              leading: const CircleAvatar(
                radius: 16,
                child: Icon(Icons.groups_rounded, size: 18),
              ),
              title: const Text('everyone'),
              subtitle: const Text('Notify everyone in this group'),
              onTap: () => _pickMention('everyone', null),
            ),
          for (final p in people)
            ListTile(
              dense: true,
              leading: ChatAvatar(name: p.name, path: p.avatar, size: 32),
              title: Text(p.name),
              onTap: () => _pickMention(p.name, p.partnerId),
            ),
        ],
      ),
    );
  }

  void _onTyping() {
    _updateMention();
    setState(() {});
    if (_text.text.trim().isEmpty) return;
    final now = DateTime.now();
    if (now.difference(_lastTypingSent).inSeconds >= 3) {
      _lastTypingSent = now;
      ChatApi.typing(_channelId, true);
    }
    _typingIdle?.cancel();
    _typingIdle = Timer(const Duration(seconds: 4), () {
      _lastTypingSent = DateTime.fromMillisecondsSinceEpoch(0);
      ChatApi.typing(_channelId, false);
    });
  }

  // ── Sending ──────────────────────────────────────────────────────────────

  void _snack(String text) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
  }

  Future<void> _send() async {
    final text = _text.text.trim();
    if (text.isEmpty) return;
    if (_editing != null) {
      final target = _editing!;
      setState(() => _editing = null);
      _text.clear();
      final r = await ChatApi.edit(_channelId, target.id, text);
      if (!r.ok) _snack(denialText(r.error, r.message));
      await _refreshLatest();
      return;
    }
    final reply = _replyTo;
    final key = 'local-${DateTime.now().microsecondsSinceEpoch}';
    final pending = ChatMessage(
      id: 1 << 62,
      authorId: _store.myPartnerId,
      authorName: '',
      mine: true,
      text: text,
      date: DateTime.now(),
      replyToId: reply?.id,
      replyToAuthor: reply?.authorName,
      replyToText: reply?.preview,
      state: MessageState.sending,
      localKey: key,
    );
    setState(() {
      _messages.insert(0, pending);
      _replyTo = null;
    });
    _text.clear();
    _typingIdle?.cancel();
    ChatApi.typing(_channelId, false);
    // Only the picks still in the text (one may have been deleted since).
    final mentionIds = {
      for (final e in _picked.entries)
        if (text.contains(e.key)) e.value,
    }.toList();
    final mentionAll = _conv.isGroup && text.contains('@everyone');
    _picked.clear();
    final r = await ChatApi.send(
      _channelId,
      text: text,
      replyTo: reply?.id,
      mentionIds: mentionIds,
      mentionAll: mentionAll,
    );
    if (!mounted) return;
    setState(() {
      final i = _messages.indexWhere((m) => m.localKey == key);
      if (i < 0) return;
      if (r.ok) {
        _messages[i] = ChatMessage.fromJson(r.data);
      } else {
        _messages[i].state = MessageState.failed;
      }
    });
    if (!r.ok) _snack(denialText(r.error, r.message));
  }

  Future<void> _sendFile(File file, String kind, {String? name}) async {
    setState(() => _uploading = true);
    final up = await ChatApi.upload(_channelId, file, kind, filename: name);
    if (!up.ok) {
      if (mounted) setState(() => _uploading = false);
      _snack(denialText(up.error, up.message));
      return;
    }
    final id = (up.data['id'] as num).toInt();
    final r = await ChatApi.send(
      _channelId,
      attachmentIds: [id],
      replyTo: _replyTo?.id,
    );
    if (!mounted) return;
    setState(() {
      _uploading = false;
      _replyTo = null;
      if (r.ok) _messages.insert(0, ChatMessage.fromJson(r.data));
    });
    if (!r.ok) _snack(denialText(r.error, r.message));
  }

  void _attach() {
    final caps = _caps;
    if (caps == null) return;
    final options =
        <(IconData, String, Color, String, Future<void> Function())>[
          if (caps.allows('camera'))
            (
              Icons.photo_camera_rounded,
              'Camera',
              const Color(0xFF9C27B0),
              'camera',
              () async {
                final x = await ImagePicker().pickImage(
                  source: ImageSource.camera,
                  imageQuality: 80,
                );
                if (x != null) {
                  await _sendFile(File(x.path), 'camera', name: x.name);
                }
              },
            ),
          if (caps.allows('documents'))
            (
              Icons.description_rounded,
              'Document',
              const Color(0xFFE53935),
              'document',
              () async {
                final picked = await FilePicker.pickFile();
                final file = await pickedToFile(picked);
                if (file != null) {
                  await _sendFile(file, 'document', name: picked!.name);
                }
              },
            ),
          if (caps.allows('images') || caps.allows('gif'))
            (
              Icons.photo_library_rounded,
              'Gallery',
              const Color(0xFF1E88E5),
              'images',
              () async {
                final picked = await ImagePicker().pickMultiImage(
                  imageQuality: 85,
                );
                for (final x in picked) {
                  final gif = x.name.toLowerCase().endsWith('.gif');
                  if (gif && !caps.allows('gif')) {
                    _snack(denialText('file_type_not_allowed', null));
                    continue;
                  }
                  await _sendFile(
                    File(x.path),
                    gif ? 'gif' : 'image',
                    name: x.name,
                  );
                }
              },
            ),
          if (caps.allows('voice'))
            (
              Icons.mic_rounded,
              'Audio',
              const Color(0xFFFB8C00),
              'voice',
              _startRecording,
            ),
          if (caps.pollCreate)
            (
              Icons.poll_rounded,
              'Poll',
              const Color(0xFF16A34A),
              'poll',
              _createPoll,
            ),
        ];
    if (options.isEmpty) {
      _snack('Your company does not allow sending files.');
      return;
    }
    showModalBottomSheet(
      context: context,
      showDragHandle: true,
      builder: (sheet) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 20),
          child: Wrap(
            spacing: 22,
            runSpacing: 16,
            alignment: WrapAlignment.center,
            children: [
              for (final o in options)
                InkWell(
                  borderRadius: BorderRadius.circular(12),
                  onTap: () {
                    Navigator.pop(sheet);
                    o.$5();
                  },
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      CircleAvatar(
                        radius: 28,
                        backgroundColor: o.$3,
                        child: Icon(o.$1, color: Colors.white),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        o.$2,
                        style: Theme.of(context).textTheme.labelMedium,
                      ),
                    ],
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }

  // ── Voice notes ─────────────────────────────────────────────────────────

  Future<void> _startRecording() async {
    if (!(_caps?.allows('voice') ?? false)) return;
    if (!await _recorder.hasPermission()) {
      _snack('Allow the microphone to record a voice message.');
      return;
    }
    final dir = await getTemporaryDirectory();
    final path =
        '${dir.path}/voice_${DateTime.now().millisecondsSinceEpoch}.m4a';
    await _recorder.start(
      const RecordConfig(
        encoder: AudioEncoder.aacLc,
        bitRate: 64000,
        sampleRate: 44100,
        echoCancel: true,
        noiseSuppress: true,
        autoGain: true,
      ),
      path: path,
    );
    HapticFeedback.mediumImpact();
    setState(() {
      _recording = true;
      _recordStart = DateTime.now();
    });
    _recordTick = Timer.periodic(
      const Duration(seconds: 1),
      (_) => setState(() {}),
    );
  }

  Future<void> _stopRecording({required bool send}) async {
    _recordTick?.cancel();
    final path = await _recorder.stop();
    final length = DateTime.now().difference(_recordStart ?? DateTime.now());
    setState(() => _recording = false);
    if (!send || path == null) return;
    if (length.inMilliseconds < 700) {
      _snack('Hold on a little longer to record.');
      return;
    }
    await _sendFile(File(path), 'voice', name: 'Voice message.m4a');
  }

  // ── Message actions ─────────────────────────────────────────────────────

  Future<void> _react(ChatMessage m, String emoji, {bool? add}) async {
    final already = m.reactions.any((r) => r.emoji == emoji && r.mine);
    final r = await ChatApi.react(
      _channelId,
      m.id,
      emoji,
      add: add ?? !already,
    );
    if (!r.ok) _snack(denialText(r.error, r.message));
    await _refreshLatest();
  }

  void _actions(ChatMessage m) {
    if (m.localKey != null || m.deleted) return;
    final theme = Theme.of(context);
    showModalBottomSheet(
      context: context,
      showDragHandle: true,
      builder: (sheet) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 12),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                children: [
                  for (final e in _quickReactions)
                    InkWell(
                      borderRadius: BorderRadius.circular(24),
                      onTap: () {
                        Navigator.pop(sheet);
                        _react(m, e);
                      },
                      child: Padding(
                        padding: const EdgeInsets.all(8),
                        child: Text(e, style: const TextStyle(fontSize: 28)),
                      ),
                    ),
                ],
              ),
            ),
            const Divider(),
            ListTile(
              leading: const Icon(Icons.reply_rounded),
              title: const Text('Reply'),
              onTap: () {
                Navigator.pop(sheet);
                setState(() {
                  _replyTo = m;
                  _editing = null;
                });
                _focus.requestFocus();
              },
            ),
            if (m.text.isNotEmpty)
              ListTile(
                leading: const Icon(Icons.copy_rounded),
                title: const Text('Copy'),
                onTap: () {
                  Navigator.pop(sheet);
                  Clipboard.setData(ClipboardData(text: m.text));
                  _snack('Copied');
                },
              ),
            if (m.mine && m.text.isNotEmpty)
              ListTile(
                leading: const Icon(Icons.edit_rounded),
                title: const Text('Edit'),
                onTap: () {
                  Navigator.pop(sheet);
                  setState(() {
                    _editing = m;
                    _replyTo = null;
                    _text.text = m.text;
                  });
                  _focus.requestFocus();
                },
              ),
            ListTile(
              leading: Icon(
                m.pinned ? Icons.push_pin_outlined : Icons.push_pin_rounded,
              ),
              title: Text(m.pinned ? 'Unpin' : 'Pin'),
              onTap: () async {
                Navigator.pop(sheet);
                final r = await ChatApi.pin(_channelId, m.id, !m.pinned);
                if (!r.ok) _snack(denialText(r.error, r.message));
                await _refreshLatest();
              },
            ),
            if (m.mine)
              ListTile(
                leading: Icon(
                  Icons.delete_outline_rounded,
                  color: theme.colorScheme.error,
                ),
                title: Text(
                  'Delete',
                  style: TextStyle(color: theme.colorScheme.error),
                ),
                onTap: () async {
                  Navigator.pop(sheet);
                  final ok = await showDialog<bool>(
                    context: context,
                    builder: (d) => AlertDialog(
                      title: const Text('Delete this message?'),
                      content: const Text(
                        'It will be removed for everyone in this chat.',
                      ),
                      actions: [
                        TextButton(
                          onPressed: () => Navigator.pop(d, false),
                          child: const Text('Cancel'),
                        ),
                        FilledButton(
                          onPressed: () => Navigator.pop(d, true),
                          child: const Text('Delete'),
                        ),
                      ],
                    ),
                  );
                  if (ok != true) return;
                  final r = await ChatApi.delete(_channelId, m.id);
                  if (!r.ok) _snack(denialText(r.error, r.message));
                  await _refreshLatest();
                },
              ),
          ],
        ),
      ),
    );
  }

  Future<void> _showPinned() async {
    final r = await ChatApi.pinned(_channelId);
    if (!mounted || !r.ok) return;
    final pinned = _parse(r.data);
    showModalBottomSheet(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (_) => DraggableScrollableSheet(
        expand: false,
        initialChildSize: 0.5,
        builder: (_, controller) => ListView(
          controller: controller,
          padding: const EdgeInsets.all(12),
          children: [
            Text(
              'Pinned messages',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 8),
            for (final m in pinned)
              MessageBubble(
                message: m,
                showAuthor: true,
                allowDownload: _caps?.allows('download') ?? false,
              ),
          ],
        ),
      ),
    );
  }

  Future<void> _mute() async {
    final minutes = await showModalBottomSheet<int>(
      context: context,
      showDragHandle: true,
      builder: (sheet) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const ListTile(
              title: Text(
                'Mute notifications',
                style: TextStyle(fontWeight: FontWeight.w600),
              ),
            ),
            // Odoo's own choices (Discuss › Mute Conversation).
            for (final o in const [
              (15, 'For 15 minutes'),
              (60, 'For 1 hour'),
              (180, 'For 3 hours'),
              (480, 'For 8 hours'),
              (1440, 'For 24 hours'),
              (-1, 'Until I turn it back on'),
            ])
              ListTile(
                title: Text(o.$2),
                onTap: () => Navigator.pop(sheet, o.$1),
              ),
            if (_conv.muted)
              ListTile(
                leading: const Icon(Icons.notifications_active_outlined),
                title: const Text('Unmute'),
                onTap: () => Navigator.pop(sheet, 0),
              ),
          ],
        ),
      ),
    );
    if (minutes == null) return;
    final r = await ChatApi.mute(_channelId, minutes);
    if (!r.ok) {
      _snack(denialText(r.error, r.message));
      return;
    }
    await _store.refreshConversations();
    _snack(minutes == 0 ? 'Notifications on' : 'Muted');
  }

  Future<void> _members() async {
    final r = await ChatApi.groupMembers(_channelId);
    if (!mounted || !r.ok) return;
    final people = (r.data['members'] as List? ?? const [])
        .whereType<Map>()
        .map((e) => ChatPerson.fromJson(Map<String, Object?>.from(e)))
        .toList();
    showModalBottomSheet(
      context: context,
      showDragHandle: true,
      builder: (_) => ListView(
        shrinkWrap: true,
        children: [
          for (final p in people)
            ListTile(
              leading: ChatAvatar(
                name: p.name,
                path: p.avatar,
                status: p.imStatus,
                size: 40,
              ),
              title: Text(p.name),
              subtitle: Text(presenceText(p)),
            ),
        ],
      ),
    );
  }

  Future<void> _invitePeople() async {
    final r = await ChatApi.groupMembers(_channelId);
    if (!mounted) return;
    final exclude = <int>{
      if (r.ok)
        for (final m
            in (r.data['members'] as List? ?? const []).whereType<Map>())
          (m['partner_id'] as num).toInt(),
    };
    final ids = await PeoplePickerPage.pick(
      context,
      title: 'Invite people',
      action: _conv.callActive ? 'Add and ring' : 'Add',
      exclude: exclude,
    );
    if (ids == null || ids.isEmpty) return;
    final added = await ChatApi.groupAdd(
      _channelId,
      ids,
      ring: _conv.callActive,
    );
    if (!added.ok) {
      _snack(denialText(added.error, added.message));
      return;
    }
    _store.upsert(ChatConversation.fromJson(added.data));
    _snack(ids.length == 1 ? 'Added' : 'Added ${ids.length} people');
  }

  Future<void> _shareLink() async {
    final link = _conv.inviteUrl;
    if (link == null) return;
    await Clipboard.setData(ClipboardData(text: link));
    await SharePlus.instance.share(
      ShareParams(text: 'Join "${_conv.name}": $link'),
    );
  }

  Future<void> _leave() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (d) => AlertDialog(
        title: const Text('Leave conversation?'),
        content: const Text(
          'You are about to leave this group conversation and will no longer have access to it '
          'unless you are invited again.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(d, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(d, true),
            child: const Text('Leave'),
          ),
        ],
      ),
    );
    if (ok != true) return;
    final r = await ChatApi.leave(_channelId);
    if (!mounted) return;
    if (!r.ok) {
      _snack(denialText(r.error, r.message));
      return;
    }
    await _store.refreshConversations();
    if (mounted) Navigator.pop(context);
  }

  Future<void> _call({required bool video}) async {
    final caps = _caps;
    final denial = video ? caps?.videoDenied : caps?.voiceDenied;
    if (caps != null && !(video ? caps.video : caps.voice)) {
      _snack(denialText(denial?.code, denial?.message));
      return;
    }
    await CallManager.instance.start(
      context,
      channelId: _channelId,
      name: _conv.name,
      avatar: _conv.avatar,
      video: video,
      group: _conv.isGroup,
    );
  }

  // ── Build ────────────────────────────────────────────────────────────────

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final typing = _store.typingLabel(_channelId, group: _conv.isGroup);
    final subtitle =
        typing ??
        (_conv.isGroup
            ? '${_conv.memberCount} members'
            : presenceText(_conv.peer));
    return Scaffold(
      appBar: AppBar(
        backgroundColor: theme.colorScheme.surface,
        titleSpacing: 0,
        title: InkWell(
          onTap: _conv.isGroup ? _members : null,
          child: Row(
            children: [
              ChatAvatar(
                name: _conv.name,
                path: _conv.avatar,
                size: 38,
                status: _conv.peer?.imStatus,
                group: _conv.isGroup,
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      _conv.name,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: theme.textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    if (subtitle.isNotEmpty)
                      Text(
                        subtitle,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: typing != null
                              ? theme.colorScheme.primary
                              : null,
                        ),
                      ),
                  ],
                ),
              ),
            ],
          ),
        ),
        actions: [
          IconButton(
            tooltip: 'Voice call',
            icon: const Icon(Icons.call_outlined),
            onPressed: () => _call(video: false),
          ),
          IconButton(
            tooltip: 'Video call',
            icon: const Icon(Icons.videocam_outlined),
            onPressed: () => _call(video: true),
          ),
          PopupMenuButton<String>(
            onSelected: (v) => switch (v) {
              'join_video' => _call(video: true),
              'join' => _call(video: false),
              'invite' => _invitePeople(),
              'link' => _shareLink(),
              'mute' => _mute(),
              'pinned' => _showPinned(),
              'members' => _members(),
              'leave' => _leave(),
              _ => null,
            },
            itemBuilder: (_) => [
              if (_conv.isGroup && _conv.callActive) ...[
                const PopupMenuItem(
                  value: 'join_video',
                  child: _MenuRow(
                    Icons.videocam_rounded,
                    'Join the call with camera',
                  ),
                ),
                const PopupMenuItem(
                  value: 'join',
                  child: _MenuRow(Icons.call_rounded, 'Join the call'),
                ),
                const PopupMenuDivider(),
              ],
              if (_conv.isGroup)
                const PopupMenuItem(
                  value: 'invite',
                  child: _MenuRow(
                    Icons.person_add_alt_1_rounded,
                    'Invite people',
                  ),
                ),
              if (_conv.inviteUrl != null)
                const PopupMenuItem(
                  value: 'link',
                  child: _MenuRow(Icons.link_rounded, 'Share invite link'),
                ),
              PopupMenuItem(
                value: 'mute',
                child: _MenuRow(
                  _conv.muted
                      ? Icons.notifications_off_rounded
                      : Icons.notifications_none_rounded,
                  _conv.muted ? 'Notifications…' : 'Mute conversation',
                ),
              ),
              const PopupMenuItem(
                value: 'pinned',
                child: _MenuRow(Icons.push_pin_outlined, 'Pinned messages'),
              ),
              if (_conv.isGroup)
                const PopupMenuItem(
                  value: 'members',
                  child: _MenuRow(Icons.people_outline_rounded, 'Members'),
                ),
              if (_conv.isGroup) ...[
                const PopupMenuDivider(),
                const PopupMenuItem(
                  value: 'leave',
                  child: _MenuRow(
                    Icons.logout_rounded,
                    'Leave conversation',
                    danger: true,
                  ),
                ),
              ],
            ],
          ),
        ],
      ),
      body: Column(
        children: [
          // A group or channel call going on without us: we may never have
          // answered, or dropped off (bad network) — either way, join it.
          if (_conv.isGroup || CallManager.instance.channelId == _channelId)
            ListenableBuilder(
              listenable: CallManager.instance,
              builder: (context, _) {
                final call = CallManager.instance;
                final inIt = call.busy && call.channelId == _channelId;
                if (inIt) {
                  return Material(
                    color: const Color(0xFF16A34A),
                    child: ListTile(
                      dense: true,
                      iconColor: Colors.white,
                      textColor: Colors.white,
                      leading: const Icon(Icons.phone_in_talk_rounded),
                      title: const Text('You are in this call'),
                      trailing: FilledButton.tonal(
                        onPressed: call.openScreen,
                        child: const Text('Return to call'),
                      ),
                    ),
                  );
                }
                if (!_conv.callActive) return const SizedBox.shrink();
                final n = _conv.callCount;
                return Material(
                  color: const Color(0xFF16A34A),
                  child: ListTile(
                    dense: true,
                    iconColor: Colors.white,
                    textColor: Colors.white,
                    leading: const Icon(Icons.groups_rounded),
                    title: Text(
                      n > 0
                          ? 'Call in progress · $n ${n == 1 ? 'person' : 'people'}'
                          : 'Call in progress',
                    ),
                    trailing: FilledButton.tonal(
                      onPressed: () => _call(video: false),
                      child: const Text('Join'),
                    ),
                  ),
                );
              },
            ),
          if (_pinnedCount > 0)
            Material(
              color: theme.colorScheme.surfaceContainerHighest,
              child: ListTile(
                dense: true,
                leading: const Icon(Icons.push_pin_rounded, size: 18),
                title: Text(
                  _pinnedCount == 1
                      ? '1 pinned message'
                      : '$_pinnedCount pinned messages',
                ),
                trailing: const Icon(Icons.chevron_right_rounded),
                onTap: _showPinned,
              ),
            ),
          Expanded(child: _list(theme)),
          if (_uploading) const LinearProgressIndicator(minHeight: 2),
          _composer(theme),
          if (_showEmoji)
            SizedBox(
              height: 280,
              child: EmojiPicker(
                textEditingController: _text,
                config: Config(
                  emojiViewConfig: EmojiViewConfig(
                    backgroundColor: theme.colorScheme.surface,
                  ),
                  categoryViewConfig: CategoryViewConfig(
                    backgroundColor: theme.colorScheme.surface,
                  ),
                  bottomActionBarConfig: const BottomActionBarConfig(
                    enabled: false,
                  ),
                  searchViewConfig: SearchViewConfig(
                    backgroundColor: theme.colorScheme.surface,
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }

  Widget _list(ThemeData theme) {
    if (_loading) return const Center(child: CircularProgressIndicator());
    if (_error != null && _messages.isEmpty) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Text(_error!, textAlign: TextAlign.center),
        ),
      );
    }
    if (_messages.isEmpty) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              Icons.waving_hand_rounded,
              size: 48,
              color: theme.colorScheme.primary,
            ),
            const SizedBox(height: 10),
            Text(
              _conv.isGroup
                  ? 'Say hello to ${_conv.name}'
                  : 'Say hello to ${_conv.name.split(' ').first}',
              style: theme.textTheme.titleMedium,
            ),
          ],
        ),
      );
    }
    return ListView.builder(
      controller: _scroll,
      reverse: true,
      padding: const EdgeInsets.fromLTRB(12, 8, 12, 8),
      itemCount: _messages.length + (_hasMore ? 1 : 0),
      itemBuilder: (_, i) {
        if (i >= _messages.length) {
          return const Padding(
            padding: EdgeInsets.all(12),
            child: Center(
              child: SizedBox(
                width: 20,
                height: 20,
                child: CircularProgressIndicator(strokeWidth: 2),
              ),
            ),
          );
        }
        final m = _messages[i];
        final older = i + 1 < _messages.length ? _messages[i + 1] : null;
        final newDay =
            older == null ||
            older.date.year != m.date.year ||
            older.date.month != m.date.month ||
            older.date.day != m.date.day;
        final showAuthor =
            _conv.isGroup &&
            (older == null || older.authorId != m.authorId || newDay);
        return Column(
          children: [
            if (newDay)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 10),
                child: Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 10,
                    vertical: 4,
                  ),
                  decoration: BoxDecoration(
                    color: theme.colorScheme.surfaceContainerHighest,
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: Text(
                    dayLabel(m.date),
                    style: theme.textTheme.labelSmall,
                  ),
                ),
              ),
            MessageBubble(
              message: m,
              showAuthor: showAuthor,
              allowDownload: _caps?.allows('download') ?? false,
              onLongPress: () => _actions(m),
              onReactionTap: (r) => _react(m, r.emoji, add: !r.mine),
            ),
          ],
        );
      },
    );
  }

  Widget _composer(ThemeData theme) {
    final hasText = _text.text.trim().isNotEmpty;
    final context_ = _replyTo ?? _editing;
    return SafeArea(
      top: false,
      child: Container(
        margin: const EdgeInsets.fromLTRB(10, 6, 10, 10),
        padding: const EdgeInsets.fromLTRB(6, 6, 6, 6),
        decoration: BoxDecoration(
          color: theme.colorScheme.surface,
          border: Border.all(color: theme.colorScheme.outlineVariant),
          borderRadius: BorderRadius.circular(26),
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (_mentionQuery != null && !_recording) _mentionList(theme),
            if (context_ != null)
              Container(
                margin: const EdgeInsets.only(bottom: 6),
                padding: const EdgeInsets.fromLTRB(10, 6, 4, 6),
                decoration: BoxDecoration(
                  color: theme.colorScheme.surfaceContainerHighest,
                  borderRadius: BorderRadius.circular(10),
                  border: Border(
                    left: BorderSide(
                      color: theme.colorScheme.primary,
                      width: 3,
                    ),
                  ),
                ),
                child: Row(
                  children: [
                    Icon(
                      _editing != null
                          ? Icons.edit_rounded
                          : Icons.reply_rounded,
                      size: 18,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            _editing != null
                                ? 'Edit message'
                                : 'Reply to ${context_.mine ? 'yourself' : context_.authorName}',
                            style: const TextStyle(
                              fontWeight: FontWeight.w600,
                              fontSize: 12.5,
                            ),
                          ),
                          Text(
                            context_.preview,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: theme.textTheme.bodySmall,
                          ),
                        ],
                      ),
                    ),
                    IconButton(
                      icon: const Icon(Icons.close_rounded, size: 18),
                      onPressed: () => setState(() {
                        if (_editing != null) _text.clear();
                        _replyTo = null;
                        _editing = null;
                      }),
                    ),
                  ],
                ),
              ),
            if (_recording)
              Row(
                children: [
                  IconButton(
                    tooltip: 'Cancel',
                    icon: Icon(
                      Icons.delete_outline_rounded,
                      color: theme.colorScheme.error,
                    ),
                    onPressed: () => _stopRecording(send: false),
                  ),
                  const Icon(
                    Icons.fiber_manual_record_rounded,
                    color: Colors.red,
                    size: 14,
                  ),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      'Recording  ${_elapsed()}',
                      style: theme.textTheme.bodyLarge,
                    ),
                  ),
                  IconButton.filled(
                    tooltip: 'Send',
                    icon: const Icon(Icons.send_rounded),
                    onPressed: () => _stopRecording(send: true),
                  ),
                ],
              )
            else
              Row(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Expanded(
                    child: Container(
                      decoration: BoxDecoration(
                        color: theme.colorScheme.surfaceContainerHighest,
                        borderRadius: BorderRadius.circular(24),
                      ),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.end,
                        children: [
                          IconButton(
                            tooltip: 'Emoji',
                            icon: Icon(
                              _showEmoji
                                  ? Icons.keyboard_rounded
                                  : Icons.emoji_emotions_outlined,
                            ),
                            onPressed: () {
                              setState(() => _showEmoji = !_showEmoji);
                              if (_showEmoji) {
                                _focus.unfocus();
                              } else {
                                _focus.requestFocus();
                              }
                            },
                          ),
                          Expanded(
                            child: TextField(
                              controller: _text,
                              focusNode: _focus,
                              minLines: 1,
                              maxLines: 5,
                              textCapitalization: TextCapitalization.sentences,
                              onTap: () => setState(() => _showEmoji = false),
                              decoration: const InputDecoration(
                                hintText: 'Type message…',
                                border: InputBorder.none,
                                enabledBorder: InputBorder.none,
                                focusedBorder: InputBorder.none,
                                filled: false,
                                contentPadding: EdgeInsets.symmetric(
                                  vertical: 12,
                                ),
                              ),
                            ),
                          ),
                          if (_editing == null)
                            IconButton(
                              tooltip: 'Attach',
                              icon: const Icon(Icons.attach_file_rounded),
                              onPressed: _attach,
                            ),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(width: 6),
                  IconButton.filled(
                    tooltip: hasText ? 'Send' : 'Voice message',
                    style: IconButton.styleFrom(
                      minimumSize: const Size(48, 48),
                    ),
                    icon: Icon(
                      hasText || _editing != null
                          ? Icons.send_rounded
                          : Icons.mic_rounded,
                    ),
                    onPressed: hasText
                        ? _send
                        : (_caps?.allows('voice') ?? false)
                        ? _startRecording
                        : null,
                  ),
                ],
              ),
          ],
        ),
      ),
    );
  }

  String _elapsed() {
    final d = DateTime.now().difference(_recordStart ?? DateTime.now());
    return '${d.inMinutes}:${(d.inSeconds % 60).toString().padLeft(2, '0')}';
  }
}

class _MenuRow extends StatelessWidget {
  const _MenuRow(this.icon, this.label, {this.danger = false});
  final IconData icon;
  final String label;
  final bool danger;

  @override
  Widget build(BuildContext context) {
    final color = danger ? Theme.of(context).colorScheme.error : null;
    return Row(
      children: [
        Icon(icon, size: 20, color: color),
        const SizedBox(width: 12),
        Flexible(
          child: Text(label, style: TextStyle(color: color)),
        ),
      ],
    );
  }
}
