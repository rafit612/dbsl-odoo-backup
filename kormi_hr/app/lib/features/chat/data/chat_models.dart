/// Plain data for chat and calls, parsed from `dotbd_kormi_chat` answers.
///
/// Times arrive as UTC ISO strings ending in `Z`; everything here holds them
/// as local [DateTime]s so screens never convert.
library;

DateTime? _time(Object? raw) {
  if (raw is! String || raw.isEmpty) return null;
  return DateTime.tryParse(raw)?.toLocal();
}

int _int(Object? raw) => raw is num ? raw.toInt() : 0;
int? _intOrNull(Object? raw) => raw is num ? raw.toInt() : null;
String _str(Object? raw) => raw is String ? raw : '';
List<Map<String, Object?>> _maps(Object? raw) => (raw is List ? raw : const [])
    .whereType<Map>()
    .map((e) => Map<String, Object?>.from(e))
    .toList();

/// Why something is not allowed, as the server put it.
class ChatDenial {
  const ChatDenial(this.code, this.message);
  final String code;
  final String message;

  static ChatDenial? from(Object? raw) {
    if (raw is! Map) return null;
    return ChatDenial(_str(raw['code']), _str(raw['message']));
  }
}

/// What this person may do, from `/chat/settings`.
class ChatCapabilities {
  const ChatCapabilities({
    required this.chat,
    required this.voice,
    required this.video,
    required this.createGroup,
    required this.turnConfigured,
    required this.maxFileMb,
    required this.attachments,
    this.chatDenied,
    this.voiceDenied,
    this.videoDenied,
    this.busVersion,
    this.busLastId = 0,
    this.polls = false,
    this.pollCreate = false,
    this.favorites = false,
    this.odooMajor = 0,
    this.partnerId = 0,
  });

  final bool chat;
  final bool voice;
  final bool video;
  final bool createGroup;
  final bool turnConfigured;
  final int maxFileMb;
  final Map<String, bool> attachments;
  final ChatDenial? chatDenied;
  final ChatDenial? voiceDenied;
  final ChatDenial? videoDenied;
  final String? busVersion;

  /// Odoo 20: polls (starting one is for staff) and favorite chats.
  final bool polls, pollCreate, favorites;

  /// The server's newest bus id when these settings were read: the
  /// websocket starts after it instead of replaying old events.
  final int busLastId;
  final int odooMajor;

  /// The signed-in person's own contact id.
  final int partnerId;

  bool allows(String kind) => attachments[kind] ?? false;

  factory ChatCapabilities.fromJson(Map<String, Object?> j) {
    final att = j['attachments'];
    return ChatCapabilities(
      chat: j['chat'] == true,
      voice: j['voice'] == true,
      video: j['video'] == true,
      createGroup: j['create_group'] == true,
      turnConfigured: j['turn_configured'] == true,
      maxFileMb: _int(j['max_file_mb']),
      attachments: att is Map
          ? {for (final e in att.entries) '${e.key}': e.value == true}
          : const {},
      chatDenied: ChatDenial.from(j['chat_denied']),
      voiceDenied: ChatDenial.from(j['voice_denied']),
      videoDenied: ChatDenial.from(j['video_denied']),
      busVersion: j['bus_version'] as String?,
      busLastId: _int(j['bus_last_id']),
      polls: j['polls'] == true,
      pollCreate: j['poll_create'] == true,
      favorites: j['favorites'] == true,
      odooMajor: _int(j['odoo_major']),
      partnerId: _int(j['partner_id']),
    );
  }
}

/// A colleague the app can show: name, job, presence.
class ChatPerson {
  const ChatPerson({
    required this.partnerId,
    required this.name,
    this.userId,
    this.job = '',
    this.department = '',
    this.departmentId,
    this.imStatus = 'offline',
    this.lastSeen,
    this.isPortal = false,
    this.avatar,
  });

  final int partnerId;
  final int? userId;
  final String name;
  final String job;
  final String department;
  final int? departmentId;
  final String imStatus;
  final DateTime? lastSeen;
  final bool isPortal;
  final String? avatar;

  bool get online => imStatus == 'online';
  bool get away => imStatus == 'away';

  factory ChatPerson.fromJson(Map<String, Object?> j) => ChatPerson(
    partnerId: _int(j['partner_id']),
    userId: _intOrNull(j['user_id']),
    name: _str(j['name']),
    job: _str(j['job']),
    department: _str(j['department']),
    departmentId: _intOrNull(j['department_id']),
    imStatus: _str(j['im_status']).isEmpty ? 'offline' : _str(j['im_status']),
    lastSeen: _time(j['last_seen']),
    isPortal: j['is_portal'] == true,
    avatar: j['avatar'] as String?,
  );

  ChatPerson withStatus(String status) => ChatPerson(
    partnerId: partnerId,
    userId: userId,
    name: name,
    job: job,
    department: department,
    departmentId: departmentId,
    imStatus: status,
    lastSeen: lastSeen,
    isPortal: isPortal,
    avatar: avatar,
  );
}

class ChatAttachment {
  const ChatAttachment({
    required this.id,
    required this.name,
    required this.mimetype,
    required this.size,
    required this.url,
    this.isVoice = false,
  });

  final int id;
  final String name;
  final String mimetype;
  final int size;
  final String url;
  final bool isVoice;

  bool get isImage => mimetype.startsWith('image/');
  bool get isAudio => isVoice || mimetype.startsWith('audio/');
  bool get isVideo => mimetype.startsWith('video/');

  factory ChatAttachment.fromJson(Map<String, Object?> j) => ChatAttachment(
    id: _int(j['id']),
    name: _str(j['name']),
    mimetype: _str(j['mimetype']),
    size: _int(j['size']),
    url: _str(j['url']),
    isVoice: j['is_voice'] == true,
  );
}

class ChatReaction {
  const ChatReaction(this.emoji, this.count, this.mine);
  final String emoji;
  final int count;
  final bool mine;
}

/// sent → delivered → seen, for the reader's own messages.
enum MessageState { sending, failed, sent, delivered, seen }

MessageState? _state(Object? raw) => switch (raw) {
  'sent' => MessageState.sent,
  'delivered' => MessageState.delivered,
  'seen' => MessageState.seen,
  _ => null,
};

class ChatMessage {
  ChatMessage({
    required this.id,
    required this.authorId,
    required this.authorName,
    required this.mine,
    required this.text,
    required this.date,
    this.attachments = const [],
    this.reactions = const [],
    this.pinned = false,
    this.deleted = false,
    this.replyToId,
    this.replyToAuthor,
    this.replyToText,
    this.state,
    this.localKey,
    this.mentionIds = const [],
    this.mentionNames = const [],
    this.mentionAll = false,
    this.poll,
    this.pollResult = false,
  });

  final int id;
  final int authorId;
  final String authorName;
  final bool mine;
  final String text;
  final DateTime date;
  final List<ChatAttachment> attachments;
  final List<ChatReaction> reactions;
  final bool pinned;
  final bool deleted;
  final int? replyToId;
  final String? replyToAuthor;
  final String? replyToText;
  MessageState? state;

  /// Set on a message still being sent, so the answer can replace it.
  final String? localKey;

  /// People this message "@"-mentions (contact ids and their names as
  /// written), and whether it says "@everyone".
  final List<int> mentionIds;
  final List<String> mentionNames;
  final bool mentionAll;

  /// An Odoo 20 poll this message starts — or, with [pollResult], whose
  /// result it announces.
  ChatPoll? poll;
  final bool pollResult;

  factory ChatMessage.fromJson(Map<String, Object?> j) {
    final reply = j['reply_to'];
    return ChatMessage(
      id: _int(j['id']),
      authorId: _int(j['author_id']),
      authorName: _str(j['author_name']),
      mine: j['mine'] == true,
      text: _str(j['text']),
      date: _time(j['date']) ?? DateTime.now(),
      attachments: _maps(
        j['attachments'],
      ).map(ChatAttachment.fromJson).toList(),
      reactions: _maps(j['reactions'])
          .map(
            (r) => ChatReaction(
              _str(r['emoji']),
              _int(r['count']),
              r['mine'] == true,
            ),
          )
          .toList(),
      pinned: j['pinned'] == true,
      deleted: j['deleted'] == true,
      replyToId: reply is Map ? _intOrNull(reply['id']) : null,
      replyToAuthor: reply is Map ? _str(reply['author_name']) : null,
      replyToText: reply is Map ? _str(reply['text']) : null,
      mentionIds: (j['mentions'] as List? ?? const [])
          .whereType<num>()
          .map((n) => n.toInt())
          .toList(),
      mentionNames: (j['mention_names'] as List? ?? const [])
          .map((n) => '$n')
          .toList(),
      mentionAll: j['mention_all'] == true,
      poll: j['poll'] is Map
          ? ChatPoll.fromJson(Map<String, Object?>.from(j['poll'] as Map))
          : null,
      pollResult: j['poll_result'] == true,
      state: _state(j['state']),
    );
  }

  /// One line for lists and notifications.
  String get preview {
    if (deleted) return 'Message deleted';
    if (poll != null)
      return '📊 ${pollResult ? 'Poll ended' : 'Poll'}: ${poll!.question}';
    if (text.isNotEmpty) return text;
    if (attachments.isEmpty) return '';
    final a = attachments.first;
    if (a.isVoice) return '🎤 Voice message';
    if (a.isImage) return '📷 Photo';
    if (a.isVideo) return '🎬 Video';
    return '📎 ${a.name}';
  }
}

class ChatConversation {
  ChatConversation({
    required this.id,
    required this.type,
    required this.name,
    required this.unread,
    this.mutedUntil,
    this.lastMessage,
    this.lastActivity,
    this.peer,
    this.avatar,
    this.memberCount = 0,
    this.callActive = false,
    this.callCount = 0,
    this.inviteUrl,
    this.isMeeting = false,
    this.meetingAt,
    this.meetingMinutes = 0,
    this.recordingBy,
    this.favorite = false,
  });

  final int id;

  /// Starred (Odoo 20's favorite channels): listed first.
  bool favorite;

  /// Odoo's join link for a group or channel (guests can open it too).
  final String? inviteUrl;
  final bool isMeeting;
  final DateTime? meetingAt;
  final int meetingMinutes;

  /// Who is recording its call right now, or null.
  String? recordingBy;

  /// 'chat' (one-to-one), 'group', or 'channel' (a Discuss #channel).
  final String type;
  final String name;
  int unread;
  DateTime? mutedUntil;
  ChatMessage? lastMessage;
  DateTime? lastActivity;
  ChatPerson? peer;
  final String? avatar;
  final int memberCount;
  bool callActive;

  /// People in the call right now (0 when there is none).
  int callCount;

  /// More than two people can be in it: groups and #channels.
  bool get isGroup => type == 'group' || type == 'channel';
  bool get isChannel => type == 'channel';
  bool get muted => mutedUntil != null && mutedUntil!.isAfter(DateTime.now());

  factory ChatConversation.fromJson(Map<String, Object?> j) {
    final last = j['last_message'];
    final peer = j['peer'];
    return ChatConversation(
      id: _int(j['id']),
      type: _str(j['type']),
      name: _str(j['name']),
      unread: _int(j['unread']),
      mutedUntil: _time(j['muted_until']),
      favorite: j['favorite'] == true,
      lastMessage: last is Map
          ? ChatMessage.fromJson(Map<String, Object?>.from(last))
          : null,
      lastActivity: _time(j['last_activity']),
      peer: peer is Map
          ? ChatPerson.fromJson(Map<String, Object?>.from(peer))
          : null,
      avatar: j['avatar'] as String?,
      memberCount: _int(j['member_count']),
      callActive: j['call_active'] == true,
      callCount: _int(j['call_count']),
      inviteUrl: j['invite_url'] as String?,
      isMeeting: j['is_meeting'] == true,
      meetingAt: _time(j['meeting_at']),
      meetingMinutes: _int(j['meeting_minutes']),
      recordingBy: j['recording'] is Map
          ? _str((j['recording'] as Map)['by'])
          : null,
    );
  }
}

/// A meeting recording the signed-in person made or was shared.
class CallRecording {
  const CallRecording({
    required this.id,
    required this.name,
    required this.channelName,
    required this.recordedBy,
    required this.mine,
    required this.start,
    required this.duration,
    required this.size,
    required this.url,
    required this.sharedWith,
    this.canManage = false,
    this.linkAccess = 'people',
    this.shareUrl,
    this.downloadUrl,
  });

  final int id;
  final String name;
  final String channelName;

  /// The recorder, or a recordings manager: share, link, download, delete.
  final bool canManage;

  /// 'people' (sign in, only those it is shared with) or 'public'.
  final String linkAccess;
  final String? shareUrl;
  final String? downloadUrl;
  final String recordedBy;
  final bool mine;
  final DateTime? start;
  final int duration;
  final int size;
  final String url;
  final List<({int id, String name})> sharedWith;

  factory CallRecording.fromJson(Map<String, Object?> j) => CallRecording(
    id: _int(j['id']),
    name: _str(j['name']),
    channelName: _str(j['channel_name']),
    recordedBy: _str(j['recorded_by']),
    mine: j['mine'] == true,
    start: _time(j['start']),
    duration: _int(j['duration']),
    size: _int(j['size']),
    url: _str(j['url']),
    canManage: j['can_manage'] == true,
    linkAccess: _str(j['link_access']).isEmpty
        ? 'people'
        : _str(j['link_access']),
    shareUrl: j['share_url'] as String?,
    downloadUrl: j['download_url'] as String?,
    sharedWith: [
      for (final u in (j['shared_with'] as List? ?? const []).whereType<Map>())
        (id: _int(u['id']), name: _str(u['name'])),
    ],
  );
}

class CallLogEntry {
  const CallLogEntry({
    required this.id,
    required this.channelId,
    required this.name,
    required this.outgoing,
    required this.video,
    required this.state,
    required this.missed,
    required this.start,
    required this.duration,
    this.avatar,
    this.peerPartnerId,
    this.isGroup = false,
  });

  final int id;
  final int channelId;
  final String name;
  final bool outgoing;
  final bool video;
  final String state;
  final bool missed;
  final DateTime? start;
  final int duration;
  final String? avatar;
  final int? peerPartnerId;
  final bool isGroup;

  factory CallLogEntry.fromJson(Map<String, Object?> j) => CallLogEntry(
    id: _int(j['id']),
    channelId: _int(j['channel_id']),
    name: _str(j['name']),
    outgoing: j['direction'] == 'outgoing',
    video: j['video'] == true,
    state: _str(j['state']),
    missed: j['missed'] == true,
    start: _time(j['start']),
    duration: _int(j['duration']),
    avatar: j['avatar'] as String?,
    peerPartnerId: _intOrNull(j['peer_partner_id']),
    isGroup: j['channel_type'] == 'group' || j['channel_type'] == 'channel',
  );
}

/// An Odoo 20 poll.
class ChatPoll {
  ChatPoll({
    required this.id,
    required this.question,
    required this.multiple,
    required this.ended,
    required this.totalVotes,
    required this.voters,
    required this.options,
    required this.canEnd,
    this.endsAt,
  });

  final int id;
  final String question;
  final bool multiple, ended, canEnd;
  final int totalVotes, voters;
  final DateTime? endsAt;
  final List<ChatPollOption> options;

  bool get voted => options.any((o) => o.mine);

  factory ChatPoll.fromJson(Map<String, Object?> j) => ChatPoll(
    id: _int(j['id']),
    question: _str(j['question']),
    multiple: j['multiple'] == true,
    ended: j['ended'] == true,
    totalVotes: _int(j['total_votes']),
    voters: _int(j['voters']),
    canEnd: j['can_end'] == true,
    endsAt: _time(j['ends_at']),
    options: [
      for (final o in (j['options'] as List? ?? const []).whereType<Map>())
        ChatPollOption(
          id: _int(o['id']),
          label: _str(o['label']),
          votes: _int(o['votes']),
          percent: _int(o['percent']),
          mine: o['mine'] == true,
        ),
    ],
  );
}

class ChatPollOption {
  const ChatPollOption({
    required this.id,
    required this.label,
    required this.votes,
    required this.percent,
    required this.mine,
  });
  final int id, votes, percent;
  final String label;
  final bool mine;
}
