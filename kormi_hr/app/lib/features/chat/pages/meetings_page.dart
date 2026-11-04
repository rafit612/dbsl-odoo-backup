import '../../../core/design/kormi_communication.dart';
import 'dart:io';

import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;
import 'package:intl/intl.dart';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';
import 'package:video_player/video_player.dart';

import '../../call/call_manager.dart';
import '../data/chat_api.dart';
import '../data/chat_models.dart';
import '../data/chat_store.dart';
import '../widgets/chat_widgets.dart';
import 'conversation_page.dart';
import 'people_picker_page.dart';

/// The Chat screen's Meetings tab: going on now (join), coming up (join,
/// share the link), the last week, and meeting recordings.
class MeetingsTab extends StatefulWidget {
  const MeetingsTab({super.key});

  @override
  State<MeetingsTab> createState() => MeetingsTabState();
}

class MeetingsTabState extends State<MeetingsTab> {
  List<ChatConversation> _live = [];
  List<ChatConversation> _upcoming = [];
  List<ChatConversation> _recent = [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    reload();
  }

  Future<void> reload() async {
    final r = await ChatApi.meetings();
    if (!mounted) return;
    List<ChatConversation> rows(String key) =>
        (r.data[key] as List? ?? const [])
            .whereType<Map>()
            .map((e) => ChatConversation.fromJson(Map<String, Object?>.from(e)))
            .toList();
    setState(() {
      _loading = false;
      _error = r.ok ? null : denialText(r.error, r.message);
      if (r.ok) {
        _live = rows('live');
        _upcoming = rows('upcoming');
        _recent = rows('recent');
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    if (_loading) return const Center(child: CircularProgressIndicator());
    return RefreshIndicator(
      onRefresh: reload,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 96),
        children: [
          const KormiSectionIntro(
            title: 'Make room for teamwork',
            subtitle: 'Meet now, plan ahead, and keep everyone connected.',
            icon: Icons.video_camera_front_rounded,
          ),
          Row(
            children: [
              Expanded(
                child: FilledButton.icon(
                  onPressed: () =>
                      startMeetingNow(context).then((_) => reload()),
                  icon: const Icon(Icons.video_call_rounded),
                  label: const Text('Start now'),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: () async {
                    await Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (_) => const ScheduleMeetingPage(),
                      ),
                    );
                    reload();
                  },
                  icon: const Icon(Icons.event_rounded),
                  label: const Text('Schedule'),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          ListTile(
            contentPadding: EdgeInsets.zero,
            leading: CircleAvatar(
              backgroundColor: theme.colorScheme.errorContainer,
              child: Icon(
                Icons.fiber_manual_record_rounded,
                color: theme.colorScheme.error,
              ),
            ),
            title: const Text('Meeting recordings'),
            subtitle: const Text('Yours, and the ones shared with you'),
            trailing: const Icon(Icons.chevron_right_rounded),
            onTap: () => Navigator.push(
              context,
              MaterialPageRoute(builder: (_) => const RecordingsPage()),
            ),
          ),
          if (_error != null)
            Padding(padding: const EdgeInsets.all(24), child: Text(_error!)),
          if (_live.isNotEmpty) _section(theme, 'Going on now'),
          for (final m in _live) _meeting(m, live: true),
          if (_upcoming.isNotEmpty) _section(theme, 'Coming up'),
          for (final m in _upcoming) _meeting(m),
          if (_recent.isNotEmpty) _section(theme, 'Last 7 days'),
          for (final m in _recent) _meeting(m),
          if (_error == null &&
              _live.isEmpty &&
              _upcoming.isEmpty &&
              _recent.isEmpty)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 48),
              child: Column(
                children: [
                  Icon(
                    Icons.groups_2_outlined,
                    size: 56,
                    color: theme.colorScheme.outline,
                  ),
                  const SizedBox(height: 12),
                  const Text('No meetings yet', textAlign: TextAlign.center),
                  const SizedBox(height: 4),
                  Text(
                    'Start one now, or schedule it with a Calendar invite and a join link.',
                    textAlign: TextAlign.center,
                    style: theme.textTheme.bodySmall,
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }

  Widget _section(ThemeData theme, String label) => Padding(
    padding: const EdgeInsets.fromLTRB(4, 18, 4, 4),
    child: Text(
      label,
      style: theme.textTheme.labelLarge?.copyWith(
        color: theme.colorScheme.onSurfaceVariant,
      ),
    ),
  );

  Widget _meeting(ChatConversation m, {bool live = false}) {
    final when = m.meetingAt?.toLocal();
    final time = when == null
        ? ''
        : DateFormat('EEE d MMM · h:mm a').format(when);
    final subtitle = live
        ? 'In the call · ${m.callCount} ${m.callCount == 1 ? 'person' : 'people'}'
        : [
            time,
            if (m.meetingMinutes > 0) '${m.meetingMinutes} min',
            '${m.memberCount} invited',
          ].where((s) => s.isNotEmpty).join(' · ');
    final theme = Theme.of(context);
    return Card(
      margin: const EdgeInsets.symmetric(vertical: 6),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => Navigator.push(
          context,
          MaterialPageRoute(builder: (_) => ConversationPage(conversation: m)),
        ),
        child: Padding(
          padding: const EdgeInsets.all(18),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  ChatAvatar(
                    name: m.name,
                    path: m.avatar,
                    group: true,
                    size: 44,
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Text(
                      m.name,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: theme.textTheme.titleMedium,
                    ),
                  ),
                  if (m.inviteUrl != null)
                    IconButton(
                      tooltip: 'Share invite link',
                      icon: const Icon(Icons.ios_share_rounded),
                      onPressed: () => shareMeetingLink(m),
                    ),
                ],
              ),
              const SizedBox(height: 14),
              Text(subtitle, style: theme.textTheme.bodySmall),
              const SizedBox(height: 16),
              Row(
                children: [
                  Icon(
                    live ? Icons.radio_button_checked : Icons.event_outlined,
                    size: 16,
                    color: live
                        ? theme.colorScheme.secondary
                        : theme.colorScheme.onSurfaceVariant,
                  ),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      live ? 'Live now' : 'Team meeting',
                      style: theme.textTheme.labelMedium,
                    ),
                  ),
                  FilledButton.tonalIcon(
                    onPressed: () => CallManager.instance.start(
                      context,
                      channelId: m.id,
                      name: m.name,
                      avatar: m.avatar,
                      video: true,
                      group: true,
                    ),
                    icon: const Icon(Icons.videocam_outlined, size: 18),
                    label: Text(live ? 'Join call' : 'Start'),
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

Future<void> shareMeetingLink(ChatConversation m) async {
  final link = m.inviteUrl;
  if (link == null) return;
  await Clipboard.setData(ClipboardData(text: link));
  await SharePlus.instance.share(ShareParams(text: 'Join "${m.name}": $link'));
}

/// "Start now": a meeting group with the people picked (or just you, to
/// invite with the link), then straight into a video call.
Future<void> startMeetingNow(BuildContext context) async {
  final ids = await PeoplePickerPage.pick(
    context,
    title: 'Start a meeting',
    action: 'Start video call',
    allowEmpty: true,
  );
  if (ids == null || !context.mounted) return;
  final r = await ChatApi.meetingStart(partnerIds: ids);
  if (!context.mounted) return;
  if (!r.ok) {
    ScaffoldMessenger.of(
      context,
    ).showSnackBar(SnackBar(content: Text(denialText(r.error, r.message))));
    return;
  }
  final m = ChatConversation.fromJson(r.data);
  ChatStore.instance.upsert(m);
  await CallManager.instance.start(
    context,
    channelId: m.id,
    name: m.name,
    avatar: m.avatar,
    video: true,
    group: true,
  );
}

/// "Schedule for later": name, time, length, people. Makes the meeting and,
/// when Odoo has Calendar, an event with the join link (Odoo sends the
/// invitations and reminders).
class ScheduleMeetingPage extends StatefulWidget {
  const ScheduleMeetingPage({super.key});

  @override
  State<ScheduleMeetingPage> createState() => _ScheduleMeetingPageState();
}

class _ScheduleMeetingPageState extends State<ScheduleMeetingPage> {
  final _name = TextEditingController();
  final _note = TextEditingController();
  late DateTime _start = _nextSlot();
  int _minutes = 30;
  List<int> _people = [];
  bool _saving = false;

  static DateTime _nextSlot() {
    final now = DateTime.now().add(const Duration(hours: 1));
    return DateTime(
      now.year,
      now.month,
      now.day,
      now.hour,
      now.minute < 30 ? 30 : 0,
    ).add(Duration(hours: now.minute < 30 ? 0 : 1));
  }

  @override
  void dispose() {
    _name.dispose();
    _note.dispose();
    super.dispose();
  }

  Future<void> _pickDate() async {
    final d = await showDatePicker(
      context: context,
      initialDate: _start,
      firstDate: DateTime.now().subtract(const Duration(days: 1)),
      lastDate: DateTime.now().add(const Duration(days: 365)),
    );
    if (d != null) {
      setState(
        () => _start = DateTime(
          d.year,
          d.month,
          d.day,
          _start.hour,
          _start.minute,
        ),
      );
    }
  }

  Future<void> _pickTime() async {
    final t = await showTimePicker(
      context: context,
      initialTime: TimeOfDay.fromDateTime(_start),
    );
    if (t != null) {
      setState(
        () => _start = DateTime(
          _start.year,
          _start.month,
          _start.day,
          t.hour,
          t.minute,
        ),
      );
    }
  }

  Future<void> _save() async {
    setState(() => _saving = true);
    final r = await ChatApi.meetingSchedule(
      name: _name.text.trim(),
      start: _start,
      minutes: _minutes,
      partnerIds: _people,
      description: _note.text.trim(),
    );
    if (!mounted) return;
    setState(() => _saving = false);
    if (!r.ok) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(denialText(r.error, r.message))));
      return;
    }
    final m = ChatConversation.fromJson(r.data);
    ChatStore.instance.upsert(m);
    final calendar = r.data['event_id'] != null;
    Navigator.pop(context);
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          calendar
              ? 'Scheduled. Invitations sent from Odoo Calendar.'
              : 'Scheduled.',
        ),
        action: SnackBarAction(
          label: 'Share link',
          onPressed: () => shareMeetingLink(m),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final date = DateFormat('EEE d MMM yyyy').format(_start);
    final time = DateFormat('h:mm a').format(_start);
    return Scaffold(
      appBar: AppBar(title: const Text('Schedule a meeting')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const KormiSectionIntro(
            title: 'Bring your team together',
            subtitle: 'Choose a time and invite the people who matter.',
            icon: Icons.event_available_rounded,
          ),
          TextField(
            controller: _name,
            maxLength: 80,
            decoration: const InputDecoration(
              labelText: 'Meeting name',
              prefixIcon: Icon(Icons.title_rounded),
            ),
          ),
          Row(
            children: [
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: _pickDate,
                  icon: const Icon(Icons.calendar_today_rounded),
                  label: Text(date),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: _pickTime,
                  icon: const Icon(Icons.schedule_rounded),
                  label: Text(time),
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          Text('Length', style: Theme.of(context).textTheme.labelLarge),
          const SizedBox(height: 6),
          Wrap(
            spacing: 8,
            children: [
              for (final m in const [15, 30, 45, 60, 90, 120])
                ChoiceChip(
                  label: Text(
                    m < 60
                        ? '$m min'
                        : '${m ~/ 60}${m % 60 == 0 ? '' : '.5'} h',
                  ),
                  selected: _minutes == m,
                  onSelected: (_) => setState(() => _minutes = m),
                ),
            ],
          ),
          const SizedBox(height: 16),
          ListTile(
            contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.group_add_rounded),
            title: Text(
              _people.isEmpty ? 'Invite people' : '${_people.length} invited',
            ),
            subtitle: const Text('Anyone else can join with the link'),
            trailing: const Icon(Icons.chevron_right_rounded),
            onTap: () async {
              final ids = await PeoplePickerPage.pick(
                context,
                title: 'Invite people',
                action: 'Done',
                initial: _people.toSet(),
              );
              if (ids != null) setState(() => _people = ids);
            },
          ),
          TextField(
            controller: _note,
            minLines: 2,
            maxLines: 5,
            decoration: const InputDecoration(
              labelText: 'Agenda (optional)',
              alignLabelWithHint: true,
            ),
          ),
        ],
      ),
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: FilledButton.icon(
            onPressed: _saving ? null : _save,
            icon: _saving
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Icon(Icons.event_available_rounded),
            label: const Text('Schedule'),
          ),
        ),
      ),
    );
  }
}

/// Meeting recordings: made from Odoo web, private to their recorder until
/// shared. Play here; the recorder can share, unshare and delete.
class RecordingsPage extends StatefulWidget {
  const RecordingsPage({super.key});

  @override
  State<RecordingsPage> createState() => _RecordingsPageState();
}

class _RecordingsPageState extends State<RecordingsPage> {
  List<CallRecording> _items = [];
  bool _canRecord = false;
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final r = await ChatApi.recordings();
    if (!mounted) return;
    setState(() {
      _loading = false;
      _error = r.ok ? null : denialText(r.error, r.message);
      _canRecord = r.data['can_record'] == true;
      _items = (r.data['recordings'] as List? ?? const [])
          .whereType<Map>()
          .map((e) => CallRecording.fromJson(Map<String, Object?>.from(e)))
          .toList();
    });
  }

  String _length(int s) => s >= 3600
      ? '${s ~/ 3600}:${(s % 3600 ~/ 60).toString().padLeft(2, '0')}:${(s % 60).toString().padLeft(2, '0')}'
      : '${s ~/ 60}:${(s % 60).toString().padLeft(2, '0')}';

  String _size(int b) => b > 1 << 30
      ? '${(b / (1 << 30)).toStringAsFixed(1)} GB'
      : '${(b / (1 << 20)).toStringAsFixed(b > 10 << 20 ? 0 : 1)} MB';

  Future<void> _share(CallRecording r) async {
    final ids = await PeoplePickerPage.pick(
      context,
      title: 'Share recording',
      action: 'Share',
    );
    if (ids == null || ids.isEmpty) return;
    final res = await ChatApi.recordingShare(r.id, ids);
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          res.ok
              ? 'Shared. They get a notification.'
              : denialText(res.error, res.message),
        ),
      ),
    );
    _load();
  }

  void _say(String text) =>
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

  Future<void> _setAccess(CallRecording r, String access) async {
    final res = await ChatApi.recordingLink(r.id, access: access);
    if (!mounted) return;
    if (!res.ok) return _say(denialText(res.error, res.message));
    await _load();
    _say(
      access == 'public'
          ? 'Anyone with the link can watch it now.'
          : 'Only people it is shared with can watch.',
    );
  }

  Future<void> _shareLink(CallRecording r) async {
    final link = r.shareUrl;
    if (link == null) return;
    await Clipboard.setData(ClipboardData(text: link));
    await SharePlus.instance.share(
      ShareParams(text: '${r.name}: $link', subject: r.name),
    );
  }

  /// Downloads to the phone (streamed: meetings can be large), then the
  /// phone's own sheet saves it to Files/Drive or sends it.
  Future<void> _download(CallRecording r) async {
    final url = r.downloadUrl;
    final s = await ChatApi.session();
    if (url == null || s == null) return;
    _say('Downloading…');
    try {
      final dir = await getTemporaryDirectory();
      final safe = r.name.replaceAll(RegExp(r'[^\w.\- ]'), '_');
      final file = File('${dir.path}/$safe.webm');
      final request = http.Request('GET', Uri.parse('${s.base}$url'))
        ..headers['Cookie'] = 'session_id=${s.sessionId}';
      final response = await http.Client().send(request);
      if (response.statusCode != 200) {
        throw Exception('HTTP ${response.statusCode}');
      }
      final sink = file.openWrite();
      await response.stream.pipe(sink);
      if (!mounted) return;
      await SharePlus.instance.share(
        ShareParams(
          files: [XFile(file.path, mimeType: 'video/webm')],
          subject: r.name,
        ),
      );
    } catch (_) {
      if (mounted) _say('The recording could not be downloaded.');
    }
  }

  Future<void> _manage(CallRecording r) async {
    await showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (sheet) => SafeArea(
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              ListTile(
                leading: const Icon(Icons.person_add_alt_1_rounded),
                title: const Text('Share with people'),
                subtitle: const Text(
                  'Internal or portal users; they sign in to watch',
                ),
                onTap: () {
                  Navigator.pop(sheet);
                  _share(r);
                },
              ),
              const Divider(height: 1),
              RadioGroup<String>(
                groupValue: r.linkAccess,
                onChanged: (v) {
                  Navigator.pop(sheet);
                  if (v != null && v != r.linkAccess) _setAccess(r, v);
                },
                child: const Column(
                  children: [
                    RadioListTile<String>(
                      value: 'people',
                      title: Text('Link: only people it is shared with'),
                    ),
                    RadioListTile<String>(
                      value: 'public',
                      title: Text('Link: anyone with the link'),
                      subtitle: Text('No sign-in needed — share with care'),
                    ),
                  ],
                ),
              ),
              ListTile(
                leading: const Icon(Icons.link_rounded),
                title: const Text('Copy and share link'),
                onTap: () {
                  Navigator.pop(sheet);
                  _shareLink(r);
                },
              ),
              if (r.linkAccess == 'public')
                ListTile(
                  leading: const Icon(Icons.autorenew_rounded),
                  title: const Text('New link (old one stops working)'),
                  onTap: () async {
                    Navigator.pop(sheet);
                    await ChatApi.recordingLink(r.id, renew: true);
                    await _load();
                    if (mounted) {
                      _say('New link made. The old one no longer works.');
                    }
                  },
                ),
              ListTile(
                leading: const Icon(Icons.download_rounded),
                title: const Text('Download'),
                onTap: () {
                  Navigator.pop(sheet);
                  _download(r);
                },
              ),
              const Divider(height: 1),
              for (final u in r.sharedWith)
                ListTile(
                  leading: const Icon(Icons.person_outline_rounded),
                  title: Text(u.name),
                  trailing: TextButton(
                    onPressed: () async {
                      Navigator.pop(sheet);
                      await ChatApi.recordingUnshare(r.id, [u.id]);
                      _load();
                    },
                    child: const Text('Remove'),
                  ),
                ),
              ListTile(
                leading: Icon(
                  Icons.delete_outline_rounded,
                  color: Theme.of(context).colorScheme.error,
                ),
                title: Text(
                  'Delete recording',
                  style: TextStyle(color: Theme.of(context).colorScheme.error),
                ),
                subtitle: Text('Frees ${_size(r.size)}'),
                onTap: () async {
                  Navigator.pop(sheet);
                  final ok = await showDialog<bool>(
                    context: context,
                    builder: (d) => AlertDialog(
                      title: const Text('Delete this recording?'),
                      content: const Text(
                        'It is removed for everyone it is shared with, and its link stops working.',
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
                  if (ok == true) {
                    await ChatApi.recordingDelete(r.id);
                    _load();
                  }
                },
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Meeting recordings')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _load,
              child: ListView(
                padding: const EdgeInsets.all(12),
                children: [
                  if (_error != null)
                    Padding(
                      padding: const EdgeInsets.all(24),
                      child: Text(_error!),
                    ),
                  if (_items.isEmpty && _error == null)
                    Padding(
                      padding: const EdgeInsets.symmetric(
                        vertical: 60,
                        horizontal: 24,
                      ),
                      child: Text(
                        _canRecord
                            ? 'No recordings yet. Record a call from its call bar in Odoo web (Discuss); '
                                  'it appears here when it ends.'
                            : 'Recordings shared with you appear here.',
                        textAlign: TextAlign.center,
                      ),
                    ),
                  for (final r in _items)
                    Card(
                      child: ListTile(
                        leading: CircleAvatar(
                          backgroundColor: theme.colorScheme.primaryContainer,
                          child: const Icon(Icons.play_arrow_rounded),
                        ),
                        title: Text(
                          r.name,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                        ),
                        subtitle: Text(
                          [
                            _length(r.duration),
                            _size(r.size),
                            if (r.linkAccess == 'public') 'Public link',
                            r.mine
                                ? (r.sharedWith.isEmpty
                                      ? 'Only you'
                                      : 'Shared with ${r.sharedWith.length}')
                                : 'By ${r.recordedBy}',
                          ].join(' · '),
                        ),
                        trailing: r.canManage
                            ? IconButton(
                                icon: const Icon(Icons.more_vert_rounded),
                                onPressed: () => _manage(r),
                              )
                            : null,
                        onTap: () => Navigator.push(
                          context,
                          MaterialPageRoute(
                            builder: (_) => RecordingPlayerPage(recording: r),
                          ),
                        ),
                      ),
                    ),
                ],
              ),
            ),
    );
  }
}

class RecordingPlayerPage extends StatefulWidget {
  const RecordingPlayerPage({super.key, required this.recording});
  final CallRecording recording;

  @override
  State<RecordingPlayerPage> createState() => _RecordingPlayerPageState();
}

class _RecordingPlayerPageState extends State<RecordingPlayerPage> {
  VideoPlayerController? _c;
  String? _error;

  @override
  void initState() {
    super.initState();
    _open();
  }

  Future<void> _open() async {
    final url = await ChatApi.absolute(widget.recording.url);
    final headers = await ChatApi.authHeaders();
    final c = VideoPlayerController.networkUrl(
      Uri.parse(url),
      httpHeaders: headers,
    );
    try {
      await c.initialize();
      await c.play();
      if (!mounted) {
        await c.dispose();
        return;
      }
      setState(() => _c = c);
    } catch (e) {
      await c.dispose();
      if (mounted) {
        setState(
          () => _error = 'This recording cannot be played on this phone.',
        );
      }
    }
  }

  @override
  void dispose() {
    _c?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final c = _c;
    return Scaffold(
      backgroundColor: Colors.black,
      appBar: AppBar(
        backgroundColor: Colors.black,
        foregroundColor: Colors.white,
        iconTheme: const IconThemeData(color: Colors.white),
        title: Text(
          widget.recording.name,
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: const TextStyle(
            color: Colors.white,
            fontSize: 17,
            fontWeight: FontWeight.w600,
          ),
        ),
      ),
      body: Center(
        child: _error != null
            ? Text(_error!, style: const TextStyle(color: Colors.white70))
            : c == null
            ? const CircularProgressIndicator()
            : Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  AspectRatio(
                    aspectRatio: c.value.aspectRatio,
                    child: VideoPlayer(c),
                  ),
                  VideoProgressIndicator(
                    c,
                    allowScrubbing: true,
                    padding: const EdgeInsets.all(12),
                  ),
                  ValueListenableBuilder(
                    valueListenable: c,
                    builder: (context, v, _) => IconButton(
                      iconSize: 48,
                      color: Colors.white,
                      icon: Icon(
                        v.isPlaying
                            ? Icons.pause_circle_filled_rounded
                            : Icons.play_circle_fill_rounded,
                      ),
                      onPressed: () => v.isPlaying ? c.pause() : c.play(),
                    ),
                  ),
                ],
              ),
      ),
    );
  }
}
