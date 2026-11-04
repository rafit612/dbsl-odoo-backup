import 'dart:async';
import 'dart:convert';

// flutter_markdown_plus still styles from the legacy Material theme, which
// MaterialUiCompatibilityBridge in main.dart provides.
import 'package:flutter/material.dart' as legacy show Theme;
import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:file_picker/file_picker.dart';
import 'package:image_picker/image_picker.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'ai_action_card.dart';
import 'ai_live_page.dart';
import 'ai_voice.dart';
import '../about/about_data.dart';
import '../about/module_locked_view.dart';
import 'package:flutter_markdown_plus/flutter_markdown_plus.dart';

import '../../core/api/kormi_api.dart';

/// One turn in the conversation with the assistant.
class _Turn {
  _Turn(
    this.role,
    this.text, {
    this.tools = const [],
    this.refs = const [],
    this.error = false,
    this.files = const [],
    List<Map<String, Object?>>? actions,
  }) : actions = actions ?? [];
  final String role; // 'user' or 'assistant'
  final String text;
  final List<String> tools;

  /// Names of the files sent with a question.
  final List<String> files;

  /// What the assistant proposes to do: cards to Confirm or Cancel.
  final List<Map<String, Object?>> actions;

  /// What the answer came from: company documents and app data.
  final List<Map<String, Object?>> refs;
  final bool error;
}

const _suggestions = [
  'Who was late today?',
  'My expenses this month',
  'What does our leave policy say?',
  'Attendance summary for this month',
  'Who is on leave next week?',
  'Headcount by department',
  'Payroll totals for last month',
  'Who has missing check-outs this week?',
  'Who asked for time off today?',
  'Add a public holiday',
];

const _toolLabels = {
  'find_employees': 'Employees',
  'attendance_report': 'Attendance',
  'late_arrivals': 'Late arrivals',
  'today_overview': 'Today',
  'time_off': 'Time off',
  'leave_balance': 'Balances',
  'payroll': 'Payroll',
  'headcount': 'Headcount',
  'expenses': 'Expenses',
  'approval_requests': 'Approvals',
  'search_company_documents': 'Company documents',
};

/// Ask HR questions in plain words (dotbd_kormi_ai). Answers come from
/// server-side tools that read Odoo with this person's own rights.
class AiAssistantPage extends StatefulWidget {
  const AiAssistantPage({super.key});

  @override
  State<AiAssistantPage> createState() => _AiAssistantPageState();
}

class _AiAssistantPageState extends State<AiAssistantPage> {
  final _text = TextEditingController();
  final _scroll = ScrollController();
  final List<_Turn> _turns = [];
  bool _checking = true;
  bool _asking = false;
  String? _unavailable;
  bool _notInstalled = false;

  // Voice: a voice message from the mic button, or a live conversation.
  final _voice = AiVoice();
  bool _serverVoice = false;
  bool _recording = false;
  Completer<void>? _stopRecording;
  String _language = 'auto';

  /// The server keeps the conversation; only this id travels.
  int? _conversationId;

  /// Files and photos to send with the next question (CV, NID, receipt…).
  final List<_Attachment> _attachments = [];
  static const _maxFiles = 4;
  static const _maxBytes = 10 * 1024 * 1024;

  @override
  void initState() {
    super.initState();
    _checkStatus();
  }

  @override
  void dispose() {
    _voice.dispose();
    _text.dispose();
    _scroll.dispose();
    super.dispose();
  }

  Future<void> _checkStatus() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      _language = prefs.getString(aiLanguageKey) ?? _language;
    } catch (_) {}
    final r = await KormiApi.call('/ai/status');
    _serverVoice = r.ok && r.data['voice_out'] == true;
    final missing = r.ok
        ? false
        : (r.error == 'endpoint_missing' ||
              await kormiModuleMissing('dotbd_kormi_ai') == true);
    if (!mounted) return;
    setState(() {
      _checking = false;
      _notInstalled = missing;
      if (!r.ok) {
        _unavailable = r.error == 'endpoint_missing'
            ? 'The AI assistant is not installed on this Odoo server.'
            : r.displayMessage;
      } else if (r.data['available'] != true) {
        _unavailable =
            '${r.data['message'] ?? 'The AI assistant is not available.'}';
      }
    });
  }

  Future<void> _ask([String? preset]) async {
    final question = (preset ?? _text.text).trim();
    final files = preset == null ? List.of(_attachments) : <_Attachment>[];
    if ((question.isEmpty && files.isEmpty) || _asking) return;
    final history = [
      for (final t in _turns.where((t) => !t.error))
        {'role': t.role, 'text': t.text},
    ];
    setState(() {
      _turns.add(
        _Turn('user', question, files: [for (final f in files) f.name]),
      );
      _asking = true;
      if (files.isNotEmpty) _attachments.clear();
    });
    _text.clear();
    _scrollDown();
    final r = await KormiApi.call('/ai/ask', {
      'question': question,
      'history': history,
      'conversation_id': ?_conversationId,
      if (files.isNotEmpty)
        'files': [
          for (final f in files)
            {'name': f.name, 'mimetype': f.mimetype, 'data': f.data},
        ],
    });
    final cid = r.ok ? r.data['conversation_id'] : null;
    if (cid is num) _conversationId = cid.toInt();
    if (!mounted) return;
    setState(() {
      _asking = false;
      if (r.ok) {
        _turns.add(
          _Turn(
            'assistant',
            '${r.data['answer'] ?? ''}',
            tools: [
              for (final t in (r.data['tools_used'] as List? ?? const [])) '$t',
            ],
            refs: [
              for (final x in (r.data['references'] as List? ?? const []))
                if (x is Map) Map<String, Object?>.from(x),
            ],
            actions: _takeOver([
              for (final x in (r.data['actions'] as List? ?? const []))
                if (x is Map) Map<String, Object?>.from(x),
            ]),
          ),
        );
      } else {
        _turns.add(_Turn('assistant', r.displayMessage, error: true));
      }
    });
    _scrollDown();
  }

  /// A proposal updated after the person answered shows only on the newest
  /// answer: the older copy of the same card is removed.
  List<Map<String, Object?>> _takeOver(List<Map<String, Object?>> cards) {
    final ids = {for (final c in cards) c['id']};
    for (final t in _turns) {
      t.actions.removeWhere((c) => ids.contains(c['id']));
    }
    return cards;
  }

  /// Paperclip: a photo (camera or gallery) or any file (PDF, Word, text).
  Future<void> _attach() async {
    if (_attachments.length >= _maxFiles) {
      _snack('Up to $_maxFiles files at a time.');
      return;
    }
    final source = await showModalBottomSheet<String>(
      context: context,
      showDragHandle: true,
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
              title: const Text('Photo from gallery'),
              onTap: () => Navigator.pop(context, 'gallery'),
            ),
            ListTile(
              leading: const Icon(Icons.attach_file_rounded),
              title: const Text('File (PDF, Word, text)'),
              onTap: () => Navigator.pop(context, 'file'),
            ),
          ],
        ),
      ),
    );
    if (source == null) return;
    try {
      if (source == 'file') {
        final picked = await FilePicker.pickFiles(
          type: FileType.custom,
          allowedExtensions: const ['pdf', 'docx', 'txt', 'jpg', 'jpeg', 'png'],
        );
        for (final f in picked.take(_maxFiles - _attachments.length)) {
          _add(f.name, await f.readAsBytes());
        }
      } else {
        // Downscaled: enough to read a document, far fewer bytes to send.
        final photo = await ImagePicker().pickImage(
          source: source == 'camera' ? ImageSource.camera : ImageSource.gallery,
          maxWidth: 1800,
          maxHeight: 1800,
          imageQuality: 80,
        );
        if (photo != null) _add(photo.name, await photo.readAsBytes());
      }
    } catch (_) {
      _snack("Couldn't open that file.");
    }
  }

  void _add(String name, List<int> bytes) {
    if (bytes.length > _maxBytes) {
      _snack('$name is larger than 10 MB.');
      return;
    }
    if (!mounted) return;
    setState(() => _attachments.add(_Attachment(name, base64Encode(bytes))));
  }

  /// Mic button: record until the person stops talking (or taps again),
  /// turn it into text on the server, and ask it.
  Future<void> _voiceMessage() async {
    if (_recording) {
      _stopRecording?.complete();
      return;
    }
    if (!await _voice.microphoneAllowed()) {
      _snack('Allow the microphone to ask by voice.');
      return;
    }
    _stopRecording = Completer<void>();
    setState(() => _recording = true);
    final audio = await _voice.listen(manualStop: _stopRecording!.future);
    if (!mounted) return;
    setState(() => _recording = false);
    if (audio == null) {
      _snack("I didn't hear anything.");
      return;
    }
    setState(() => _asking = true);
    final r = await KormiApi.call('/ai/transcribe', {
      'audio': audio,
      'format': 'wav',
      'language': _language,
    });
    if (!mounted) return;
    setState(() => _asking = false);
    final text = r.ok ? '${r.data['text'] ?? ''}'.trim() : '';
    if (text.isEmpty) {
      _snack(r.ok ? "I couldn't make that out." : r.displayMessage);
      return;
    }
    _ask(text);
  }

  Future<void> _talkLive() async {
    final spoken = await Navigator.push<List<Map<String, String>>>(
      context,
      MaterialPageRoute(
        fullscreenDialog: true,
        builder: (_) => AiLivePage(
          history: [
            for (final t in _turns.where((t) => !t.error))
              {'role': t.role, 'text': t.text},
          ],
          serverVoice: _serverVoice,
          language: _language,
        ),
      ),
    );
    if (!mounted) return;
    try {
      final prefs = await SharedPreferences.getInstance();
      _language = prefs.getString(aiLanguageKey) ?? _language;
    } catch (_) {}
    if (spoken == null || spoken.isEmpty) return;
    setState(() {
      for (final t in spoken) {
        _turns.add(_Turn(t['role'] ?? 'user', t['text'] ?? ''));
      }
    });
    _scrollDown();
  }

  Future<void> _showHistory() async {
    final r = await KormiApi.call('/ai/conversations');
    if (!mounted || !r.ok) return;
    final rows = [
      for (final c in (r.data['conversations'] as List? ?? const []))
        if (c is Map) Map<String, Object?>.from(c),
    ];
    final picked = await showModalBottomSheet<int>(
      context: context,
      showDragHandle: true,
      builder: (context) => rows.isEmpty
          ? const Padding(
              padding: EdgeInsets.all(24),
              child: Text('No earlier conversations.'),
            )
          : ListView(
              shrinkWrap: true,
              children: [
                for (final c in rows)
                  ListTile(
                    leading: const Icon(Icons.chat_bubble_outline_rounded),
                    title: Text(
                      '${c['name']}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    subtitle: Text('${c['last_at']}'.split('.').first),
                    onTap: () =>
                        Navigator.pop(context, (c['id'] as num).toInt()),
                  ),
              ],
            ),
    );
    if (picked == null) return;
    final conv = await KormiApi.call('/ai/conversation', {
      'conversation_id': picked,
    });
    if (!mounted || !conv.ok) return;
    setState(() {
      _conversationId = picked;
      _turns
        ..clear()
        ..addAll([
          for (final m in (conv.data['messages'] as List? ?? const []))
            if (m is Map)
              _Turn(
                '${m['role']}',
                '${m['text'] ?? ''}',
                refs: [
                  for (final x in (m['references'] as List? ?? const []))
                    if (x is Map) Map<String, Object?>.from(x),
                ],
              ),
        ]);
    });
    _scrollDown();
  }

  Future<void> _showMemories() async {
    var r = await KormiApi.call('/ai/memories');
    if (!mounted || !r.ok) return;
    await showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (context) => StatefulBuilder(
        builder: (context, setSheet) {
          final items = [
            for (final m in (r.data['memories'] as List? ?? const []))
              if (m is Map) Map<String, Object?>.from(m),
          ];
          return ListView(
            shrinkWrap: true,
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 24),
            children: [
              Text(
                'Say "remember that…" and the assistant keeps it here. Only you see it.',
                style: Theme.of(context).textTheme.bodySmall,
              ),
              const SizedBox(height: 8),
              if (items.isEmpty) const Text('Nothing remembered yet.'),
              for (final m in items)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.bookmark_outline_rounded),
                  title: Text('${m['text']}'),
                  trailing: IconButton(
                    tooltip: 'Forget',
                    icon: const Icon(Icons.delete_outline_rounded),
                    onPressed: () async {
                      r = await KormiApi.call('/ai/memories', {
                        'delete_id': m['id'],
                      });
                      setSheet(() {});
                    },
                  ),
                ),
            ],
          );
        },
      ),
    );
  }

  void _snack(String text) =>
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

  void _scrollDown() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scroll.hasClients) {
        _scroll.animateTo(
          _scroll.position.maxScrollExtent,
          duration: const Duration(milliseconds: 250),
          curve: Curves.easeOut,
        );
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(
        title: const Text('HR Assistant'),
        actions: [
          if (_unavailable == null && !_checking && !_notInstalled)
            IconButton(
              tooltip: 'Talk live',
              icon: const Icon(Icons.graphic_eq_rounded),
              onPressed: _talkLive,
            ),
          if (_unavailable == null && !_checking && !_notInstalled)
            PopupMenuButton<String>(
              tooltip: 'More',
              onSelected: (v) =>
                  v == 'memory' ? _showMemories() : _showHistory(),
              itemBuilder: (_) => const [
                PopupMenuItem(
                  value: 'history',
                  child: Text('Earlier conversations'),
                ),
                PopupMenuItem(
                  value: 'memory',
                  child: Text('What it remembers about me'),
                ),
              ],
            ),
          if (_turns.isNotEmpty)
            IconButton(
              tooltip: 'New conversation',
              icon: const Icon(Icons.refresh_rounded),
              onPressed: () => setState(() {
                _turns.clear();
                _conversationId = null;
              }),
            ),
        ],
      ),
      body: _checking
          ? const Center(child: CircularProgressIndicator())
          : _notInstalled
          ? ModuleLockedView(
              moduleId: 'dotbd_kormi_ai',
              onRetry: () {
                setState(() => _checking = true);
                _checkStatus();
              },
            )
          : _unavailable != null
          ? Center(
              child: Padding(
                padding: const EdgeInsets.all(32),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(
                      Icons.auto_awesome_outlined,
                      size: 56,
                      color: theme.colorScheme.outline,
                    ),
                    const SizedBox(height: 12),
                    Text(
                      _unavailable!,
                      textAlign: TextAlign.center,
                      style: theme.textTheme.bodyLarge,
                    ),
                  ],
                ),
              ),
            )
          : Column(
              children: [
                Expanded(
                  child: _turns.isEmpty
                      ? _welcome(theme)
                      : _conversation(theme),
                ),
                _composer(theme),
              ],
            ),
    );
  }

  Widget _welcome(ThemeData theme) {
    return ListView(
      padding: const EdgeInsets.all(24),
      children: [
        const SizedBox(height: 24),
        Icon(
          Icons.auto_awesome_rounded,
          size: 56,
          color: theme.colorScheme.primary,
        ),
        const SizedBox(height: 12),
        Text(
          'Ask about your people',
          textAlign: TextAlign.center,
          style: theme.textTheme.titleLarge,
        ),
        const SizedBox(height: 6),
        Text(
          'Attendance, lateness, time off, payroll, headcount — answered from your Odoo, '
          'showing only what your account may see. Managers can also ask it to do things '
          '(add an employee from a CV, time off, a check-in, a holiday…): it shows a card '
          'first, and nothing changes until you press Confirm.',
          textAlign: TextAlign.center,
          style: theme.textTheme.bodyMedium?.copyWith(
            color: theme.colorScheme.onSurfaceVariant,
          ),
        ),
        const SizedBox(height: 24),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          alignment: WrapAlignment.center,
          children: [
            for (final s in _suggestions)
              ActionChip(label: Text(s), onPressed: () => _ask(s)),
          ],
        ),
      ],
    );
  }

  Widget _conversation(ThemeData theme) {
    return ListView.builder(
      controller: _scroll,
      padding: const EdgeInsets.fromLTRB(12, 12, 12, 12),
      itemCount: _turns.length + (_asking ? 1 : 0),
      itemBuilder: (_, i) {
        if (i >= _turns.length) {
          return Align(
            alignment: Alignment.centerLeft,
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const SizedBox(
                    width: 16,
                    height: 16,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  ),
                  const SizedBox(width: 10),
                  Text('Looking it up…', style: theme.textTheme.bodySmall),
                ],
              ),
            ),
          );
        }
        final t = _turns[i];
        final mine = t.role == 'user';
        return Align(
          alignment: mine ? Alignment.centerRight : Alignment.centerLeft,
          child: ConstrainedBox(
            constraints: BoxConstraints(
              maxWidth: MediaQuery.of(context).size.width * (mine ? 0.8 : 0.95),
            ),
            child: GestureDetector(
              onLongPress: () {
                Clipboard.setData(ClipboardData(text: t.text));
                ScaffoldMessenger.of(
                  context,
                ).showSnackBar(const SnackBar(content: Text('Copied')));
              },
              child: Container(
                margin: const EdgeInsets.symmetric(vertical: 4),
                padding: const EdgeInsets.fromLTRB(14, 10, 14, 10),
                decoration: BoxDecoration(
                  color: mine
                      ? theme.colorScheme.primary
                      : t.error
                      ? theme.colorScheme.errorContainer
                      : theme.colorScheme.surfaceContainerHighest,
                  borderRadius: BorderRadius.circular(16),
                ),
                child: mine
                    ? Column(
                        crossAxisAlignment: CrossAxisAlignment.end,
                        children: [
                          for (final f in t.files)
                            Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                Icon(
                                  Icons.attach_file_rounded,
                                  size: 14,
                                  color: theme.colorScheme.onPrimary,
                                ),
                                const SizedBox(width: 4),
                                Flexible(
                                  child: Text(
                                    f,
                                    overflow: TextOverflow.ellipsis,
                                    style: TextStyle(
                                      color: theme.colorScheme.onPrimary,
                                      fontSize: 12,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          if (t.text.isNotEmpty)
                            Text(
                              t.text,
                              style: TextStyle(
                                color: theme.colorScheme.onPrimary,
                                fontSize: 15,
                              ),
                            ),
                        ],
                      )
                    : Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          MarkdownBody(
                            data: t.text,
                            selectable: true,
                            styleSheet: MarkdownStyleSheet.fromTheme(legacy.Theme.of(context))
                                .copyWith(
                                  tableBorder: TableBorder.all(
                                    color: theme.colorScheme.outlineVariant,
                                  ),
                                  tableCellsPadding: const EdgeInsets.all(6),
                                ),
                          ),
                          if (t.refs.isNotEmpty) ...[
                            const SizedBox(height: 8),
                            Wrap(
                              spacing: 6,
                              runSpacing: 4,
                              children: [
                                for (final r in t.refs)
                                  Chip(
                                    visualDensity: VisualDensity.compact,
                                    materialTapTargetSize:
                                        MaterialTapTargetSize.shrinkWrap,
                                    avatar: Icon(
                                      r['kind'] == 'document'
                                          ? Icons.description_outlined
                                          : Icons.storage_rounded,
                                      size: 14,
                                    ),
                                    label: Text(
                                      '${r['title']}',
                                      style: const TextStyle(fontSize: 11),
                                    ),
                                  ),
                              ],
                            ),
                          ] else if (t.tools.isNotEmpty) ...[
                            const SizedBox(height: 8),
                            Wrap(
                              spacing: 6,
                              runSpacing: 4,
                              children: [
                                for (final tool in t.tools.toSet().where(
                                  (x) => !x.startsWith('propose_'),
                                ))
                                  Chip(
                                    visualDensity: VisualDensity.compact,
                                    materialTapTargetSize:
                                        MaterialTapTargetSize.shrinkWrap,
                                    avatar: const Icon(
                                      Icons.storage_rounded,
                                      size: 14,
                                    ),
                                    label: Text(
                                      _toolLabels[tool] ?? tool,
                                      style: const TextStyle(fontSize: 11),
                                    ),
                                  ),
                              ],
                            ),
                          ],
                          for (final card in t.actions)
                            AiActionCard(
                              key: ValueKey('action-${card['id']}'),
                              card: card,
                              onChoose: _asking ? null : _ask,
                            ),
                        ],
                      ),
              ),
            ),
          ),
        );
      },
    );
  }

  Widget _composer(ThemeData theme) {
    return SafeArea(
      top: false,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(12, 6, 12, 10),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (_attachments.isNotEmpty)
              Align(
                alignment: Alignment.centerLeft,
                child: Padding(
                  padding: const EdgeInsets.only(bottom: 6),
                  child: Wrap(
                    spacing: 6,
                    runSpacing: 4,
                    children: [
                      for (final f in _attachments)
                        InputChip(
                          avatar: Icon(f.icon, size: 16),
                          label: Text(
                            f.name,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(fontSize: 12),
                          ),
                          onDeleted: () =>
                              setState(() => _attachments.remove(f)),
                        ),
                    ],
                  ),
                ),
              ),
            Row(
              children: [
                IconButton(
                  tooltip: 'Attach a file or photo',
                  onPressed: _asking || _recording ? null : _attach,
                  icon: const Icon(Icons.attach_file_rounded),
                ),
                Expanded(
                  child: TextField(
                    controller: _text,
                    minLines: 1,
                    maxLines: 4,
                    textInputAction: TextInputAction.send,
                    onSubmitted: (_) => _ask(),
                    decoration: InputDecoration(
                      hintText: _recording
                          ? (_language == 'bn'
                                ? 'শুনছি… বলুন'
                                : 'Listening… speak now')
                          : _attachments.isNotEmpty
                          ? 'What should I do with it?'
                          : 'Ask, or tell me what to do…',
                      prefixIcon: Icon(
                        _recording
                            ? Icons.graphic_eq_rounded
                            : Icons.auto_awesome_outlined,
                      ),
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                ValueListenableBuilder<TextEditingValue>(
                  valueListenable: _text,
                  builder: (context, value, _) =>
                      value.text.trim().isEmpty && _attachments.isEmpty
                      // Empty box: the mic asks by voice (tap again to send).
                      ? IconButton.filled(
                          tooltip: _recording ? 'Send' : 'Ask by voice',
                          style: IconButton.styleFrom(
                            backgroundColor: _recording
                                ? theme.colorScheme.error
                                : null,
                          ),
                          onPressed: _asking ? null : _voiceMessage,
                          icon: Icon(
                            _recording ? Icons.stop_rounded : Icons.mic_rounded,
                          ),
                        )
                      : IconButton.filled(
                          tooltip: 'Ask',
                          onPressed: _asking ? null : _ask,
                          icon: const Icon(Icons.arrow_upward_rounded),
                        ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _Attachment {
  _Attachment(this.name, this.data);
  final String name;
  final String data; // base64

  String get mimetype {
    final ext = name.split('.').last.toLowerCase();
    return switch (ext) {
      'pdf' => 'application/pdf',
      'png' => 'image/png',
      'jpg' || 'jpeg' => 'image/jpeg',
      'webp' => 'image/webp',
      'heic' => 'image/heic',
      'txt' => 'text/plain',
      'docx' =>
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      _ => 'application/octet-stream',
    };
  }

  IconData get icon => mimetype.startsWith('image/')
      ? Icons.image_outlined
      : mimetype == 'application/pdf'
      ? Icons.picture_as_pdf_outlined
      : Icons.description_outlined;
}
