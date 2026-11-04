import 'dart:async';
import 'dart:convert';

import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_callkit_incoming/entities/entities.dart';
import 'package:flutter_callkit_incoming/flutter_callkit_incoming.dart';
import 'package:flutter_foreground_task/flutter_foreground_task.dart';
import 'package:flutter_webrtc/flutter_webrtc.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:proximity_screen_lock/proximity_screen_lock.dart';
import 'package:wakelock_plus/wakelock_plus.dart';

import '../../core/api/kormi_api.dart';
import '../../core/const/keys/global_keys.dart';
import '../chat/data/chat_api.dart';
import '../chat/data/chat_store.dart';
import '../chat/data/odoo_bus.dart';
import '../chat/widgets/chat_widgets.dart';
import 'call_page.dart';

enum CallPhase { idle, outgoing, incoming, connecting, connected, ended }

/// Someone in the call according to the server, whether or not our
/// connection to them is up yet.
class CallMember {
  const CallMember(
    this.sessionId,
    this.partnerId,
    this.name,
    this.camera,
    this.muted,
  );
  final int sessionId;
  final int? partnerId;
  final String name;
  final bool camera;
  final bool muted;
}

/// How long someone may stay alone in a group call before the phone leaves
/// by itself, so nobody sits in an empty call by mistake.
const aloneTimeout = Duration(minutes: 3);

/// One other person in the call: their connection and their video.
/// Connection quality shown as signal bars (worst to best reads poor).
enum CallQuality { good, fair, poor }

class CallPeer {
  CallPeer(this.sessionId, this.connection);
  final int sessionId;
  final RTCPeerConnection connection;
  RTCDataChannel? dataChannel;

  /// Set from the channel's own state events; the plugin's `state` getter
  /// is not reliably filled in.
  bool dataOpen = false;

  /// Who this is (from the server's session list).
  String name = '';
  int? partnerId;

  /// Camera and screen come on separate slots (Odoo: audio, camera, screen)
  /// and are shown separately: a shared screen goes big, cameras in a grid.
  final RTCVideoRenderer renderer = RTCVideoRenderer();
  final RTCVideoRenderer screenRenderer = RTCVideoRenderer();
  MediaStream? stream;
  MediaStream? screenStream;
  bool cameraOn = false;
  bool screenOn = false;
  bool muted = false;
  bool remoteDescriptionSet = false;
  final List<RTCIceCandidate> pendingCandidates = [];
  bool sawRelayCandidate = false;
  bool restartedIce = false;
  RTCIceConnectionState? iceState;
  CallQuality quality = CallQuality.good;
  CallQuality _lastRaw = CallQuality.good;
  final DateTime createdAt = DateTime.now();
  int _missing = 0;
  Timer? _checkingTimer;
  int _lastLost = 0;
  int _lastReceived = 0;

  /// The connection's sequence as the other side numbered it; Odoo only
  /// accepts a renegotiation offer whose sequence is not older.
  int? sequence;

  /// When the link to this person went bad (ICE disconnected/failed) while
  /// they are still in the call; the heartbeat reconnects after a while.
  DateTime? badSince;

  /// Speaking now (their audio level, or Odoo web's own isTalking).
  bool talking = false;
  DateTime? _talkUntil;
  bool handRaised = false;
  bool deaf = false;
}

/// Voice and video calls, on Odoo's own call sessions.
///
/// Speaks the peer-to-peer protocol of Odoo's web client
/// (mail/static/src/discuss/call/common/peer_to_peer.js): messages are
/// `{event, channelId, payload}` with offer / answer / ice-candidate /
/// disconnect / trackChange, relayed as peer notifications; the joiner sends
/// the offers; transceivers are ordered audio, camera, screen; a data
/// channel "notifications" negotiated as id 1 carries `info` (mute, camera).
/// So a phone and a browser can call each other.
///
/// The bugs this replaces, from the old OdooHub app:
/// * other side hangs up → the server ends the call for both, and we learn it
///   three ways (bus event, data push, the 8-second heartbeat), so a phone
///   whose socket was asleep still hangs up;
/// * low voice quality → echo cancellation, noise suppression and auto gain
///   on the microphone, Android in communication mode;
/// * earpiece / speaker / Bluetooth / wired headset → routed by the audio
///   manager in communication mode and switchable from the call screen;
/// * screen stays on at the ear → proximity lock during voice calls;
/// * killed in the background or on lock → a foreground service for the
///   length of the call, and incoming calls through CallKit's full-screen UI;
/// * no voice ⇄ video switch, no camera off, no camera flip → all here.
class CallManager extends ChangeNotifier {
  CallManager._();
  static final CallManager instance = CallManager._();

  CallPhase phase = CallPhase.idle;
  int? channelId;
  String name = '';

  /// A group or channel call: people come and go and the call carries on
  /// until the last one leaves (a one-to-one call ends when either leaves).
  bool isGroup = false;

  /// Everyone in the call, from the server (join and heartbeat answers).
  List<CallMember> members = const [];

  /// Since when this phone has been the only one left in a group call.
  DateTime? aloneSince;

  /// Our own screen, while shared.
  MediaStream? screenStream;
  bool get screenSharing => screenStream != null;

  /// Who is recording this call (from Odoo web), or null.
  String? recordingBy;

  /// Our microphone picks up speech (and we are not muted).
  bool selfTalking = false;
  DateTime? _selfTalkUntil;
  bool handRaised = false;

  /// Deafened: nobody's audio plays here (Odoo's "Deafen").
  bool deafened = false;

  /// The network dropped (the media link or the heartbeats); the call UI
  /// says so on both sides until it is back.
  bool reconnecting = false;
  int _pingFails = 0;

  /// Calling out: the other phone is showing our ring ("Ringing…"); until
  /// then it is "Calling…" — their phone may be off or offline.
  bool delivered = false;
  Timer? _levelTimer;
  Timer? _qualityTimer;
  StreamSubscription<List<ConnectivityResult>>? _netSub;

  /// This phone has no network at all (Android says so at once), as
  /// opposed to the other person's dropping.
  bool deviceOffline = false;

  /// How good the connection is, from round-trip time and packet loss:
  /// the signal bars on the call screen.
  CallQuality quality = CallQuality.good;

  /// True once the person pressed End; anything else that drops us out of
  /// a group call that is still going (network) rejoins instead.
  bool _userLeft = false;
  int _rejoins = 0;
  String? avatar;
  bool videoCall = false;
  int? mySessionId;
  List<Map<String, dynamic>> _iceServers = const [];

  /// Completes once the join reply has given this call's STUN/TURN servers.
  /// The other side's offer often arrives by websocket before that reply
  /// (answering a call): a connection made then had no servers at all, so
  /// behind NAT it failed and only the repair ~20 s later got through.
  Completer<void> _iceKnown = Completer<void>();

  MediaStream? localStream;
  final RTCVideoRenderer localRenderer = RTCVideoRenderer();
  final Map<int, CallPeer> peers = {};

  bool muted = false;
  bool cameraOn = false;
  bool speakerOn = false;
  bool frontCamera = true;
  DateTime? connectedAt;
  String? endMessage;

  String? _callkitId;
  Timer? _pingTimer;
  Timer? _ringTimeout;
  StreamSubscription? _busSub;
  StreamSubscription? _callkitSub;
  bool _renderersReady = false;
  int _sequence = 0;
  bool _initialised = false;

  /// Incoming call waiting to be answered.
  ({int channelId, String name, String? avatar, bool video, bool group})?
  _incoming;

  bool get busy => phase != CallPhase.idle && phase != CallPhase.ended;
  bool get remoteVideo => peers.values.any(
    (p) =>
        (p.cameraOn && p.stream != null) ||
        (p.screenOn && p.screenStream != null),
  );

  /// Other people in the call right now (not counting this phone).
  List<CallMember> get others =>
      members.where((m) => m.sessionId != mySessionId).toList();

  /// Hook up the bus and CallKit once, after sign-in.
  Future<void> init() async {
    if (_initialised) return;
    _initialised = true;
    _busSub = ChatStore.instance.callEvents.listen(_onBus);
    _callkitSub = FlutterCallkitIncoming.onEvent.listen(_onCallkit);
    unawaited(_dropStaleRings());
    FlutterForegroundTask.init(
      androidNotificationOptions: AndroidNotificationOptions(
        channelId: 'kormi_call',
        channelName: 'Ongoing calls',
        channelDescription: 'Keeps a call running while the screen is off',
        channelImportance: NotificationChannelImportance.LOW,
        priority: NotificationPriority.LOW,
      ),
      iosNotificationOptions: const IOSNotificationOptions(
        showNotification: false,
      ),
      foregroundTaskOptions: ForegroundTaskOptions(
        eventAction: ForegroundTaskEventAction.nothing(),
        allowWakeLock: true,
        allowWifiLock: true,
      ),
    );
    // A call accepted from the lock screen while the app was not running
    // arrives as an already-accepted CallKit call.
    final active = await FlutterCallkitIncoming.activeCalls();
    for (final call in active) {
      if (call.isAccepted) await _acceptFromCallkit(call);
    }
  }

  // ── Starting and answering ────────────────────────────────────────────────

  Future<void> start(
    BuildContext context, {
    required int channelId,
    required String name,
    String? avatar,
    required bool video,
    bool group = false,
  }) async {
    await init();
    if (busy) {
      if (context.mounted) {
        _say(
          context,
          this.channelId == channelId
              ? 'You are already in this call.'
              : 'You are already in a call.',
        );
      }
      if (this.channelId == channelId) _openScreen();
      return;
    }
    // A ring on screen while placing a call. From the person being called:
    // they are calling us at the same moment — our start joins their call
    // on the server, so the two simply connect. From someone else: turn it
    // down (they hear "busy"). Either way the ring goes first; Android
    // holds the microphone for a ringing call and our call hung waiting.
    final ring = _incoming;
    if (ring != null) {
      _incoming = null;
      if (_callkitId != null) await FlutterCallkitIncoming.endCall(_callkitId!);
      if (ring.channelId != channelId)
        unawaited(ChatApi.callDecline(ring.channelId));
    }
    if (!await _permissions(video)) {
      if (context.mounted)
        _say(
          context,
          'Allow the microphone${video ? ' and camera' : ''} to make calls.',
        );
      return;
    }
    _reset(
      channelId: channelId,
      name: name,
      avatar: avatar,
      video: video,
      group: group,
    );
    phase = CallPhase.outgoing;
    notifyListeners();
    _openScreen();
    if (!await _openMedia(video))
      return _fail('Your microphone could not be opened.');
    final r = await ChatApi.callStart(channelId, video: video);
    if (!r.ok) return _fail(denialText(r.error, r.message));
    await _joined(r.data);
    // Joined a call already going (they were calling us): no ringing.
    if (_others(r.data).isNotEmpty) return;
    _ringTimeout = Timer(const Duration(seconds: 45), () {
      if (phase != CallPhase.outgoing) return;
      // Never rang anywhere: their phone is off or offline.
      hangUp(
        message: delivered || isGroup
            ? 'No answer'
            : '$name is unavailable right now',
      );
    });
  }

  /// A ring arrived (bus while the app is open, or push while it is not).
  Future<void> incoming({
    required int channelId,
    required String name,
    String? avatar,
    required bool video,
    bool group = false,
    Object? sentAt,
    Object? ringCallId,
  }) async {
    await init();
    if (busy) {
      // Already on a call: let this one ring out as missed rather than
      // dropping the call the person is on.
      return;
    }
    final newCall = int.tryParse('${ringCallId ?? ''}');
    if (_incoming?.channelId == channelId) {
      // The same ring again (websocket and push): nothing to do. A newer
      // call in the same chat replaces the old ring.
      if (newCall == null || newCall == _ringCallId) return;
      if (_callkitId != null) await FlutterCallkitIncoming.endCall(_callkitId!);
    }
    _incoming = (
      channelId: channelId,
      name: name,
      avatar: avatar,
      video: video,
      group: group,
    );
    _ringSentAt =
        int.tryParse('${sentAt ?? ''}') ??
        DateTime.now().millisecondsSinceEpoch ~/ 1000;
    _ringCallId = int.tryParse('${ringCallId ?? ''}');
    _callkitId = _uuid(channelId, _ringCallId);
    await FlutterCallkitIncoming.showCallkitIncoming(
      _callkitParams(name, avatar, video),
    );
  }

  /// The ring we last told the caller about (one "Ringing…" per ring).
  String? _ackedRing;

  Future<void> answer() async {
    final call = _incoming;
    if (call == null || busy) return;
    _incoming = null;
    // Busy from this instant, before any await: Android can deliver the
    // "accept" twice, and a second answer during the permission check used
    // to join the call again — replacing our own session, so the call ended
    // two seconds after it was answered.
    _reset(
      channelId: call.channelId,
      name: call.name,
      avatar: call.avatar,
      video: call.video,
      group: call.group,
    );
    callId = _ringCallId;
    phase = CallPhase.connecting;
    notifyListeners();
    if (!await _permissions(call.video)) {
      phase = CallPhase.idle;
      _incoming = call;
      await decline();
      return;
    }
    _openScreen();
    await _clearOtherRings();
    if (!await _openMedia(call.video))
      return _fail('Your microphone could not be opened.');
    final r = await ChatApi.callJoin(call.channelId, video: call.video);
    if (!r.ok) return _fail(denialText(r.error, r.message));
    await _joined(r.data);
  }

  /// The ring plugin saves its rings and shows them again when the app
  /// starts — rings for calls long over, which then time out into a
  /// "missed call", or get answered into nothing. End those. A ring less
  /// than 45 s old (for instance the one whose Accept just opened the app)
  /// stays.
  Future<void> _dropStaleRings() async {
    try {
      // CallKitParams objects (not maps: reading them as maps skipped
      // every entry, so nothing was ever cleaned up).
      for (final c in await FlutterCallkitIncoming.activeCalls()) {
        final id = c.id;
        final extra = c.extra ?? const {};
        final sentAt = int.tryParse('${extra['sent_at'] ?? ''}');
        final fresh =
            sentAt != null &&
            DateTime.now().millisecondsSinceEpoch ~/ 1000 - sentAt <= 45;
        if (id.isNotEmpty && !fresh && id != _callkitId) {
          await FlutterCallkitIncoming.endCall(id);
        }
      }
    } catch (_) {}
  }

  /// End every CallKit entry except the call in hand (leftovers from earlier
  /// rings); our own is ignored by _onCallkit when its "ended" comes back.
  Future<void> _clearOtherRings() async {
    try {
      for (final c in await FlutterCallkitIncoming.activeCalls()) {
        final id = c.id;
        if (id.isNotEmpty && id != _callkitId)
          await FlutterCallkitIncoming.endCall(id);
      }
    } catch (_) {}
  }

  Future<void> decline() async {
    final call = _incoming;
    _incoming = null;
    if (_callkitId != null) await FlutterCallkitIncoming.endCall(_callkitId!);
    if (call != null) await ChatApi.callDecline(call.channelId);
  }

  void _readMembers(Map<String, Object?> data) {
    members = (data['sessions'] as List? ?? const [])
        .whereType<Map>()
        .map(
          (s) => CallMember(
            (s['id'] as num).toInt(),
            (s['partner_id'] as num?)?.toInt(),
            '${s['name'] ?? ''}',
            s['camera'] == true,
            s['muted'] == true,
          ),
        )
        .toList();
    for (final m in members) {
      final peer = peers[m.sessionId];
      if (peer != null) {
        peer.name = m.name;
        peer.partnerId = m.partnerId;
      }
    }
  }

  Future<void> _joined(Map<String, Object?> data) async {
    mySessionId = (data['session_id'] as num?)?.toInt();
    callId = (data['log_id'] as num?)?.toInt() ?? callId;
    _readMembers(data);
    _iceServers = (data['ice_servers'] as List? ?? const [])
        .whereType<Map>()
        .map((e) => Map<String, dynamic>.from(e))
        .map(_cleanIce)
        .toList();
    if (_iceServers.isEmpty) {
      _iceServers = [
        {'urls': 'stun:stun.l.google.com:19302'},
      ];
    }
    if (!_iceKnown.isCompleted) _iceKnown.complete();
    await OdooBus.instance.start();
    await _startForeground();
    _applyAudioRoute();
    _sequence = DateTime.now().millisecondsSinceEpoch;
    // Joiner offers: connect to everyone already in the call.
    for (final s in _others(data)) {
      await _offer(s);
    }
    if (_others(data).isNotEmpty && phase == CallPhase.outgoing)
      phase = CallPhase.connecting;
    _pingTimer?.cancel();
    _pingTimer = Timer.periodic(const Duration(seconds: 8), (_) => _ping());
    _levelTimer?.cancel();
    _levelTimer = Timer.periodic(
      const Duration(milliseconds: 300),
      (_) => _levels(),
    );
    _qualityTimer?.cancel();
    quality = CallQuality.good;
    _qualityTimer = Timer.periodic(
      const Duration(seconds: 3),
      (_) => _measureQuality(),
    );
    _netSub?.cancel();
    deviceOffline = false;
    _netSub = Connectivity().onConnectivityChanged.listen((r) {
      final was = deviceOffline;
      deviceOffline = r.isEmpty || r.every((c) => c == ConnectivityResult.none);
      _updateReconnecting();
      if (was && !deviceOffline) _networkBack();
    });
    final channel = channelId;
    if (channel != null) {
      ChatApi.recordingStatus(channel).then((r) {
        if (!r.ok || channelId != channel) return;
        final rec = r.data['recording'];
        recordingBy = rec is Map ? '${rec['by'] ?? ''}' : null;
        notifyListeners();
      });
    }
    notifyListeners();
  }

  /// "turn:turn:host" (an address saved with its scheme on a server that
  /// adds the scheme again) makes WebRTC refuse the whole configuration: no
  /// connection is created and the call hangs on "Connecting…". Keep one.
  static Map<String, dynamic> _cleanIce(Map<String, dynamic> server) {
    String fix(Object? url) => '$url'.replaceFirstMapped(
      RegExp(
        r'^((?:stuns?|turns?):)(?:(?:stuns?|turns?):)+',
        caseSensitive: false,
      ),
      (m) => m[1]!,
    );
    final urls = server['urls'];
    return {
      ...server,
      'urls': urls is List ? urls.map(fix).toList() : fix(urls),
    };
  }

  List<int> _others(Map<String, Object?> data) =>
      (data['sessions'] as List? ?? const [])
          .whereType<Map>()
          .map((s) => (s['id'] as num).toInt())
          .where((id) => id != mySessionId)
          .toList();

  // ── Ending ────────────────────────────────────────────────────────────────

  Future<void> hangUp({String? message}) async {
    _userLeft = true;
    final channel = channelId;
    final wasRinging = phase == CallPhase.outgoing;
    await _cleanup(message ?? (wasRinging ? 'Cancelled' : 'Call ended'));
    if (channel != null) await ChatApi.callLeave(channel);
  }

  /// The other side (or the server) ended it.
  Future<void> _remoteEnded(String reason) async {
    _trace('remote ended: $reason (phase ${phase.name}, call $callId)');
    if (!busy || _moving) return;
    final message = switch (reason) {
      'declined' => '$name is busy',
      'missed' ||
      'cancelled' => phase == CallPhase.outgoing ? 'No answer' : 'Call ended',
      _ => 'Call ended',
    };
    await _cleanup(message);
  }

  Future<void> _fail(String message) async {
    final channel = channelId;
    await _cleanup(message);
    if (channel != null) await ChatApi.callLeave(channel);
  }

  bool _cleaning = false;

  /// Once per call: "ended" arrives by websocket and by push, often
  /// together, and two clean-ups at once disposed the same renderers twice
  /// (errors, and a half-torn-down call screen).
  Future<void> _cleanup(String message) async {
    if (_cleaning || phase == CallPhase.ended || phase == CallPhase.idle)
      return;
    _cleaning = true;
    try {
      await _cleanupNow(message);
    } finally {
      _cleaning = false;
    }
  }

  Future<void> _cleanupNow(String message) async {
    _pingTimer?.cancel();
    _ringTimeout?.cancel();
    _qualityTimer?.cancel();
    _qualityTimer = null;
    await _netSub?.cancel();
    _netSub = null;
    deviceOffline = false;
    _linkDownSince = null;
    _levelTimer?.cancel();
    _levelTimer = null;
    recordingBy = null;
    selfTalking = false;
    handRaised = false;
    deafened = false;
    reconnecting = false;
    _pingFails = 0;
    // Let a WebRTC step in progress finish before closing connections
    // under it (closing mid-negotiation crashes the native library).
    await _work.timeout(const Duration(seconds: 5), onTimeout: () {});
    final closing = List.of(peers.values);
    peers.clear();
    for (final p in closing) {
      try {
        await p.dataChannel?.close();
        await p.connection.close();
        p.renderer.srcObject = null;
        await p.renderer.dispose();
        await p.screenRenderer.dispose();
      } catch (_) {
        // already closed or disposed
      }
    }
    members = const [];
    _missingSince.clear();
    _repairs.clear();
    _outboxTimer?.cancel();
    _outboxTimer = null;
    _outbox.clear();
    for (final t in screenStream?.getTracks() ?? <MediaStreamTrack>[]) {
      await t.stop();
    }
    await screenStream?.dispose();
    screenStream = null;
    _creating.clear();
    for (final t in localStream?.getTracks() ?? <MediaStreamTrack>[]) {
      await t.stop();
    }
    await localStream?.dispose();
    localStream = null;
    if (_renderersReady) localRenderer.srcObject = null;
    if (_callkitId != null) await FlutterCallkitIncoming.endCall(_callkitId!);
    await ProximityScreenLock.setActive(false);
    await WakelockPlus.disable();
    await FlutterForegroundTask.stopService();
    await Helper.setSpeakerphoneOn(false);
    try {
      await Helper.clearAndroidCommunicationDevice();
    } catch (_) {}
    // Back to normal media audio: left in call mode, voice notes and videos
    // played after a call come out of the earpiece, quietly or not at all.
    try {
      await Helper.setAndroidAudioConfiguration(
        AndroidAudioConfiguration.media,
      );
    } catch (_) {}
    reconnecting = false;
    _linkDownSince = null;
    endMessage = message;
    phase = CallPhase.ended;
    mySessionId = null;
    notifyListeners();
    ChatStore.instance.refreshConversations();
    // The call screen shows the outcome briefly, then closes. "Busy" or
    // "No answer" needs to be read, so it stays longer than a plain end.
    final plain = message == 'Call ended' || message == 'Cancelled';
    Future.delayed(Duration(milliseconds: plain ? 1500 : 3000), () {
      if (phase == CallPhase.ended) {
        phase = CallPhase.idle;
        channelId = null;
        notifyListeners();
      }
    });
  }

  // ── Controls ──────────────────────────────────────────────────────────────

  Future<void> toggleMute() async {
    muted = !muted;
    for (final t in localStream?.getAudioTracks() ?? <MediaStreamTrack>[]) {
      t.enabled = !muted;
    }
    _broadcastInfo();
    if (mySessionId != null) ChatApi.callPing(mySessionId!, muted: muted);
    notifyListeners();
  }

  /// Camera on or off; turning it on during a voice call makes it a video
  /// call, turning it off makes it a voice call.
  Future<void> toggleCamera() async {
    if (!cameraOn) {
      if (!await Permission.camera.request().isGranted) return;
      var track = localStream?.getVideoTracks().firstOrNull;
      if (track == null) {
        final cam = await navigator.mediaDevices.getUserMedia(
          _videoConstraints(),
        );
        track = cam.getVideoTracks().first;
        await localStream?.addTrack(track);
        localRenderer.srcObject = localStream;
      }
      track.enabled = true;
      cameraOn = true;
      // State first, track second: Odoo's web client reads isCameraOn at the
      // moment the track arrives and would otherwise show the avatar.
      _broadcastInfo();
      await _eachPeer((p) => _sendCamera(p, track));
      if (!speakerOn) await setSpeaker(true);
    } else {
      final track = localStream?.getVideoTracks().firstOrNull;
      if (track != null) {
        await localStream?.removeTrack(track);
        await track.stop();
      }
      cameraOn = false;
      _broadcastInfo();
      await _eachPeer((p) => _sendCamera(p, null));
    }
    if (mySessionId != null) ChatApi.callPing(mySessionId!, camera: cameraOn);
    _applyAudioRoute();
    notifyListeners();
  }

  /// Raise or lower a hand (shown to Odoo web and other phones).
  void toggleHand() {
    handRaised = !handRaised;
    _broadcastInfo();
    notifyListeners();
  }

  /// Stop (or resume) hearing everyone; our microphone is not affected.
  void toggleDeafen() {
    deafened = !deafened;
    for (final p in peers.values) {
      for (final t in p.stream?.getAudioTracks() ?? <MediaStreamTrack>[]) {
        t.enabled = !deafened;
      }
    }
    _broadcastInfo();
    notifyListeners();
  }

  /// Add people to this group call and ring them.
  Future<KormiResult?> addPeople(List<int> partnerIds) async {
    final channel = channelId;
    if (channel == null || partnerIds.isEmpty) return null;
    if (isGroup) return ChatApi.groupAdd(channel, partnerIds, ring: true);
    // One-to-one: the server makes a group of everyone and puts us in its
    // call; the other person's app follows on its own ("moved").
    _moving = true;
    try {
      final r = await ChatApi.callUpgrade(channel, partnerIds);
      if (!r.ok) return r;
      await _switchTo(
        (r.data['channel_id'] as num).toInt(),
        '${r.data['name'] ?? name}',
        joined: r.data,
      );
      return r;
    } finally {
      _moving = false;
    }
  }

  /// A call moving from a one-to-one chat into a group: the old session
  /// is removed on the server, and its "session ended" must not end the
  /// call here.
  bool _moving = false;

  /// Leave the old conversation's links quietly and carry on in [group]'s
  /// call — joined already ([joined], we moved it) or joined here (they
  /// moved it: retried briefly, as their join may still be under way).
  Future<void> _switchTo(
    int group,
    String groupName, {
    Map<String, Object?>? joined,
  }) async {
    await _serial(() async {
      for (final id in peers.keys.toList()) {
        await _dropPeer(id);
      }
    });
    channelId = group;
    isGroup = true;
    name = groupName;
    callId = null;
    mySessionId = null;
    notifyListeners();
    var data = joined;
    for (var i = 0; data == null && i < 6; i++) {
      final r = await ChatApi.callJoin(group, video: cameraOn);
      if (r.ok) {
        data = r.data;
      } else {
        await Future.delayed(const Duration(seconds: 1));
      }
    }
    if (data == null) {
      _moving = false;
      await _fail('The call could not move to the group.');
      return;
    }
    await _joined(data);
    ChatStore.instance.refreshConversations();
  }

  /// Who is speaking, from the audio levels WebRTC reports: a green ring on
  /// their tile, and our own state sent to the others (Odoo's isTalking).
  static const _talkLevel = 0.035;
  static const _talkHold = Duration(milliseconds: 700);
  bool _levelBusy = false;

  Future<void> _levels() async {
    if (_levelBusy || phase != CallPhase.connected) return;
    _levelBusy = true;
    var changed = false;
    final now = DateTime.now();
    double? mine;
    try {
      for (final p in List.of(peers.values)) {
        final List<StatsReport> reports;
        try {
          reports = await p.connection.getStats();
        } catch (_) {
          continue;
        }
        double? theirs;
        for (final r in reports) {
          final v = r.values;
          if (v['kind'] != 'audio') continue;
          final level = (v['audioLevel'] as num?)?.toDouble();
          if (level == null) continue;
          if (r.type == 'inbound-rtp') theirs = level;
          if (r.type == 'media-source') mine = level;
        }
        if (theirs != null && theirs > _talkLevel)
          p._talkUntil = now.add(_talkHold);
        final talking =
            !p.muted && p._talkUntil != null && p._talkUntil!.isAfter(now);
        if (talking != p.talking) {
          p.talking = talking;
          changed = true;
        }
      }
      if (!muted && mine != null && mine > _talkLevel)
        _selfTalkUntil = now.add(_talkHold);
      final meTalking =
          !muted && _selfTalkUntil != null && _selfTalkUntil!.isAfter(now);
      if (meTalking != selfTalking) {
        selfTalking = meTalking;
        changed = true;
        _broadcastInfo();
      }
    } finally {
      _levelBusy = false;
    }
    if (changed) notifyListeners();
  }

  Future<void> _sendCamera(CallPeer p, MediaStreamTrack? track) async {
    final t0 = DateTime.now();
    final transceivers = await p.connection.getTransceivers();
    if (transceivers.length < 2) return;
    final camera = transceivers[1];
    await camera.sender.replaceTrack(track);
    final wanted = track == null
        ? TransceiverDirection.RecvOnly
        : TransceiverDirection.SendRecv;
    final renegotiate = (await camera.getCurrentDirection()) != wanted;
    if (renegotiate) {
      await camera.setDirection(wanted);
      await _renegotiate(p);
    }
    _trace(
      'camera ${track == null ? 'off' : 'on'} to ${p.sessionId}: '
      '${DateTime.now().difference(t0).inMilliseconds} ms${renegotiate ? ', renegotiated' : ''}',
    );
    _signal(
      [p.sessionId],
      'trackChange',
      {
        'type': 'camera',
        'state': {'isSendingVideo': track != null},
      },
    );
  }

  /// Share this phone's screen with everyone in the call, or stop.
  ///
  /// Android 14 order: the person's consent first, then the call's
  /// foreground service restarted with the screen-capture type, then the
  /// capture itself (which reuses that consent).
  Future<void> toggleScreenShare() async {
    if (screenSharing) return _stopScreenShare();
    try {
      if (!await Helper.requestCapturePermission()) return;
    } catch (_) {
      return;
    }
    await _startForeground(screen: true);
    final MediaStream display;
    try {
      display = await navigator.mediaDevices.getDisplayMedia({
        'video': true,
        'audio': false,
      });
    } catch (e) {
      _trace('screen share refused: $e');
      await _startForeground(screen: false);
      return;
    }
    final track = display.getVideoTracks().firstOrNull;
    if (track == null) return;
    screenStream = display;
    // Stopped from Android's own "stop sharing" control.
    track.onEnded = () {
      if (screenSharing) _stopScreenShare();
    };
    _broadcastInfo(); // state before track, as for the camera
    await _eachPeer((p) => _sendScreen(p, track));
    if (mySessionId != null) ChatApi.callPing(mySessionId!, screen: true);
    notifyListeners();
  }

  Future<void> _stopScreenShare() async {
    final display = screenStream;
    screenStream = null;
    _broadcastInfo();
    await _eachPeer((p) => _sendScreen(p, null));
    for (final t in display?.getTracks() ?? <MediaStreamTrack>[]) {
      await t.stop();
    }
    await display?.dispose();
    if (mySessionId != null) ChatApi.callPing(mySessionId!, screen: false);
    await _startForeground(screen: false);
    notifyListeners();
  }

  Future<void> _sendScreen(CallPeer p, MediaStreamTrack? track) async {
    final transceivers = await p.connection.getTransceivers();
    if (transceivers.length < 3) return;
    final screen = transceivers[2];
    await screen.sender.replaceTrack(track);
    final wanted = track == null
        ? TransceiverDirection.RecvOnly
        : TransceiverDirection.SendRecv;
    if ((await screen.getCurrentDirection()) != wanted) {
      await screen.setDirection(wanted);
      await _renegotiate(p);
    }
  }

  Future<void> switchCamera() async {
    final track = localStream?.getVideoTracks().firstOrNull;
    if (track == null) return;
    await Helper.switchCamera(track);
    frontCamera = !frontCamera;
    notifyListeners();
  }

  Future<void> setSpeaker(bool on) async {
    speakerOn = on;
    await Helper.setSpeakerphoneOn(on);
    _applyProximity();
    notifyListeners();
  }

  /// Earpiece, speaker, Bluetooth and wired outputs the phone offers now.
  Future<List<MediaDeviceInfo>> audioOutputs() => Helper.audiooutputs;

  Future<void> selectOutput(MediaDeviceInfo device) async {
    await Helper.selectAudioOutput(device.deviceId);
    final label = device.label.toLowerCase();
    speakerOn = label.contains('speaker');
    _applyProximity();
    notifyListeners();
  }

  void _applyAudioRoute() {
    // Video calls start on the loudspeaker, voice calls at the ear; a
    // connected headset or Bluetooth device wins in communication mode.
    setSpeaker(cameraOn || videoCall);
  }

  void _applyProximity() {
    final atEar = busy && !cameraOn && !remoteVideo && !speakerOn;
    ProximityScreenLock.setActive(atEar);
    if (cameraOn || remoteVideo) {
      WakelockPlus.enable();
    } else {
      WakelockPlus.disable();
    }
  }

  // ── Media ─────────────────────────────────────────────────────────────────

  Future<bool> _permissions(bool video) async {
    final mic = await Permission.microphone.request();
    if (!mic.isGranted) return false;
    if (video) await Permission.camera.request();
    return true;
  }

  Map<String, dynamic> _videoConstraints() => {
    'audio': false,
    'video': {
      'facingMode': frontCamera ? 'user' : 'environment',
      'width': {'ideal': 640},
      'height': {'ideal': 480},
      'frameRate': {'ideal': 24, 'max': 30},
    },
  };

  Future<bool> _openMedia(bool video) async {
    try {
      await Helper.setAndroidAudioConfiguration(
        AndroidAudioConfiguration.communication,
      );
    } catch (_) {}
    try {
      localStream = await navigator.mediaDevices.getUserMedia({
        'audio': {
          'echoCancellation': true,
          'noiseSuppression': true,
          'autoGainControl': true,
          'googEchoCancellation': true,
          'googNoiseSuppression': true,
          'googHighpassFilter': true,
          'googAutoGainControl': true,
        },
        'video': video && await Permission.camera.isGranted
            ? _videoConstraints()['video']
            : false,
      });
    } catch (_) {
      return false;
    }
    cameraOn = localStream!.getVideoTracks().isNotEmpty;
    if (!_renderersReady) {
      await localRenderer.initialize();
      _renderersReady = true;
    }
    localRenderer.srcObject = localStream;
    return true;
  }

  // ── Peers ─────────────────────────────────────────────────────────────────

  /// Connections being created, so an offer and an ICE candidate arriving
  /// together share one instead of each making its own (the second used to
  /// replace the first, and the answer then landed on the wrong one).
  final Map<int, Future<CallPeer>> _creating = {};

  Future<CallPeer> _peer(int remoteId, {required bool offering}) {
    final existing = peers[remoteId];
    if (existing != null) return Future.value(existing);
    // A block body on purpose: whenComplete waits for a Future its callback
    // returns, and remove() returns this very future — it would wait on
    // itself forever.
    return _creating[remoteId] ??= _createPeer(remoteId, offering: offering)
        .whenComplete(() {
          _creating.remove(remoteId);
        });
  }

  Future<CallPeer> _createPeer(int remoteId, {required bool offering}) async {
    await _iceKnown.future.timeout(
      const Duration(seconds: 5),
      onTimeout: () {},
    );
    final pc = await createPeerConnection({
      'iceServers': _iceServers,
      'sdpSemantics': 'unified-plan',
      // One transport for audio, camera, screen and data (as browsers do):
      // without it each got its own and a call gathered ~76 candidates,
      // checked one set at a time — a slow, fragile "Connecting…".
      'bundlePolicy': 'max-bundle',
      'rtcpMuxPolicy': 'require',
    });
    final peer = CallPeer(remoteId, pc);
    peers[remoteId] = peer;
    final member = members.where((m) => m.sessionId == remoteId).firstOrNull;
    if (member != null) {
      peer.name = member.name;
      peer.partnerId = member.partnerId;
    }
    await peer.renderer.initialize();
    await peer.screenRenderer.initialize();
    // Same data channel as Odoo's client: pre-negotiated, id 1.
    peer.dataChannel = await pc.createDataChannel(
      'notifications',
      RTCDataChannelInit()
        ..negotiated = true
        ..id = 1,
    );
    peer.dataChannel!.onMessage = (m) =>
        _serial(() => _onPeerMessage(remoteId, m.text));
    peer.dataChannel!.onDataChannelState = (s) {
      peer.dataOpen = s == RTCDataChannelState.RTCDataChannelOpen;
      if (!peer.dataOpen) return;
      // Odoo's handshake: our state, then a broadcast carrying the
      // connection's sequence. Odoo's web client only marks the connection
      // ready — and only then attaches our audio and video — once that
      // broadcast arrives (peer_to_peer.js, BROADCAST → peer.ready).
      _sendInfo(peer);
      _sendData(peer, 'broadcast', {'sequence': peer.sequence ?? _sequence});
    };
    if (offering) {
      final audio = localStream?.getAudioTracks().firstOrNull;
      final video = localStream?.getVideoTracks().firstOrNull;
      // Odoo's order: audio, camera, screen. A slot with no track yet is
      // added by kind; the camera track goes in later with replaceTrack.
      await _addTransceiver(
        pc,
        audio,
        RTCRtpMediaType.RTCRtpMediaTypeAudio,
        TransceiverDirection.SendRecv,
      );
      await _addTransceiver(
        pc,
        video,
        RTCRtpMediaType.RTCRtpMediaTypeVideo,
        video != null
            ? TransceiverDirection.SendRecv
            : TransceiverDirection.RecvOnly,
      );
      await pc.addTransceiver(
        kind: RTCRtpMediaType.RTCRtpMediaTypeVideo,
        init: RTCRtpTransceiverInit(direction: TransceiverDirection.RecvOnly),
      );
    }
    pc.onIceCandidate = (c) {
      if (c.candidate == null) return;
      if ((c.candidate ?? '').contains(' typ relay'))
        peer.sawRelayCandidate = true;
      _trace(
        'candidate out to $remoteId: ${RegExp(r' typ (\w+)').firstMatch(c.candidate ?? '')?.group(1)} '
        '${RegExp(r'candidate:\S+ \d+ (\w+) \d+ (\S+) (\d+)').firstMatch(c.candidate ?? '')?.groups([1, 2, 3]).join(' ')}',
      );
      _signal(
        [remoteId],
        'ice-candidate',
        {
          'candidate': {
            'candidate': c.candidate,
            'sdpMid': c.sdpMid,
            'sdpMLineIndex': c.sdpMLineIndex,
          },
        },
      );
    };
    pc.onTrack = (event) => _serial(() async {
      if (peers[remoteId] != peer) return; // dropped meanwhile
      // Which of Odoo's three slots (audio, camera, screen) this track came
      // in on: a shared screen must not replace the person's camera.
      var slot = event.track.kind == 'audio' ? 0 : 1;
      final id = event.transceiver?.transceiverId;
      if (id != null && id.isNotEmpty) {
        final all = await pc.getTransceivers();
        final i = all.indexWhere((t) => t.transceiverId == id);
        if (i >= 0) slot = i;
      }
      _trace(
        'track ${event.track.kind} from $remoteId: slot $slot, mid ${event.transceiver?.mid}',
      );
      if (slot == 2) {
        final screen =
            peer.screenStream ??
            await createLocalMediaStream('screen_$remoteId');
        await screen.addTrack(event.track);
        if (peer.screenStream == screen)
          peer.screenRenderer.srcObject = null; // re-attach, as below
        peer.screenStream = screen;
        peer.screenRenderer.srcObject = screen;
      } else {
        // Odoo's web client adds bare tracks (addTransceiver without a
        // stream); gather audio and camera into one so both play.
        final stream =
            peer.stream ?? await createLocalMediaStream('remote_$remoteId');
        if (!stream.getTracks().any((t) => t.id == event.track.id)) {
          await stream.addTrack(event.track);
        }
        final added = peer.stream == stream;
        peer.stream = stream;
        if (event.track.kind == 'audio') event.track.enabled = !deafened;
        // A track added to a stream the view already shows is not picked up
        // by the video view: after a reconnect the other person's camera
        // stayed black. Re-attach so it renders the new track.
        if (added) peer.renderer.srcObject = null;
        peer.renderer.srcObject = stream;
      }
      _applyProximity();
      notifyListeners();
    });
    pc.onIceConnectionState = (state) => _onIceState(peer, state);
    return peer;
  }

  Future<void> _addTransceiver(
    RTCPeerConnection pc,
    MediaStreamTrack? track,
    RTCRtpMediaType kind,
    TransceiverDirection direction,
  ) async {
    final init = RTCRtpTransceiverInit(
      direction: direction,
      streams: [?localStream],
    );
    if (track != null) {
      await pc.addTransceiver(track: track, kind: kind, init: init);
    } else {
      await pc.addTransceiver(kind: kind, init: init);
    }
  }

  Future<void> _offer(int remoteId) async {
    final peer = await _peer(remoteId, offering: true);
    await _renegotiate(peer);
  }

  Future<void> _renegotiate(CallPeer peer) async {
    final offer = await peer.connection.createOffer();
    await peer.connection.setLocalDescription(offer);
    final m = RegExp(
      r'^m=',
      multiLine: true,
    ).allMatches(offer.sdp ?? '').length;
    _trace(
      'local offer set: ${await peer.connection.getSignalingState()}, $m m-lines',
    );
    _signal(
      [peer.sessionId],
      'offer',
      {
        'sdp': {'type': offer.type, 'sdp': offer.sdp},
        'sequence': peer.sequence ?? _sequence,
      },
    );
  }

  Future<void> _onIceState(CallPeer peer, RTCIceConnectionState state) async {
    _trace(
      'ice ${peer.sessionId}: ${state.name}${peers[peer.sessionId] == peer ? '' : ' (old link)'}',
    );
    if (peers[peer.sessionId] != peer)
      return; // a replaced link: its states are no longer ours
    peer.iceState = state;
    _updateReconnecting();
    // Still "checking" 8 s on: restart the attempt now rather than wait for
    // WebRTC to call it failed (15-30 s of "Connecting…" otherwise).
    peer._checkingTimer?.cancel();
    if (state == RTCIceConnectionState.RTCIceConnectionStateChecking &&
        !peer.restartedIce) {
      peer._checkingTimer = Timer(const Duration(seconds: 8), () {
        if (peers[peer.sessionId] != peer || peer.restartedIce) return;
        if (peer.iceState !=
            RTCIceConnectionState.RTCIceConnectionStateChecking)
          return;
        _trace('still checking with ${peer.sessionId} after 8 s: restarting');
        peer.restartedIce = true;
        _serial(() async {
          if (peers[peer.sessionId] != peer) return;
          await peer.connection.restartIce();
          await _renegotiate(peer);
        });
      });
    }
    switch (state) {
      case RTCIceConnectionState.RTCIceConnectionStateConnected:
      case RTCIceConnectionState.RTCIceConnectionStateCompleted:
        if (phase != CallPhase.connected) {
          phase = CallPhase.connected;
          connectedAt ??= DateTime.now();
          _ringTimeout?.cancel();
          if (_callkitId != null)
            FlutterCallkitIncoming.setCallConnected(_callkitId!);
          _applyProximity();
          notifyListeners();
        }
      case RTCIceConnectionState.RTCIceConnectionStateFailed:
        if (peers[peer.sessionId] != peer) return; // already replaced
        if (!peer.restartedIce) {
          peer.restartedIce = true;
          await _serial(() async {
            if (peers[peer.sessionId] != peer) return;
            await peer.connection.restartIce();
            await _renegotiate(peer);
          });
          return;
        }
        if (isGroup && peers.length > 1) {
          // One person unreachable must not end everyone else's call.
          // They stay listed; the heartbeat tries to reach them again.
          await _serial(() async {
            if (peers[peer.sessionId] == peer)
              await _dropPeer(peer.sessionId, left: false);
          });
          return;
        }
        if (connectedAt != null) {
          // A call that was working lost its network (lift, tunnel, Wi-Fi
          // to mobile data). Ending it here cut calls after ~15 s of a
          // blip; instead the heartbeat keeps rebuilding the link and the
          // screen says "Reconnecting…" — for up to [_linkGiveUp].
          peer.badSince ??= DateTime.now().subtract(_repairAfter);
          _updateReconnecting();
          return;
        }
        final turn = ChatStore.instance.capabilities?.turnConfigured ?? false;
        await _fail(
          denialText(
            turn && peer.sawRelayCandidate
                ? 'network_error'
                : 'turn_unreachable',
            null,
          ),
        );
      default:
        break;
    }
  }

  // ── Signalling ────────────────────────────────────────────────────────────

  /// One line per signalling step in the device log ("kormi-call:"), so a
  /// call that connects without sound can be read back afterwards.
  void _trace(String line) => debugPrint('kormi-call: $line');

  final List<(List<int>, Map<String, Object?>)> _outbox = [];
  Timer? _outboxTimer;

  /// Queued and sent every 100 ms in one request, as Odoo's own client
  /// does: a new connection produces a burst of ICE candidates, and one
  /// request each can exhaust the server's database connections — losing
  /// the offer that happened to be in the burst.
  void _signal(List<int> targets, String event, Map<String, Object?> payload) {
    if (event != 'ice-candidate') _trace('send $event to $targets');
    if (mySessionId == null || channelId == null) return;
    _outbox.add((
      targets,
      {'event': event, 'channelId': channelId, 'payload': payload},
    ));
    _outboxTimer ??= Timer(const Duration(milliseconds: 100), _flushSignals);
  }

  Future<void> _flushSignals() async {
    _outboxTimer = null;
    final session = mySessionId;
    if (session == null || _outbox.isEmpty) {
      _outbox.clear();
      return;
    }
    final batch = List.of(_outbox);
    _outbox.clear();
    final r = await ChatApi.callSignalBatch(session, batch);
    // call_ended: our session is gone (the heartbeat will rejoin or end).
    if (!r.ok && r.error != 'call_ended' && mySessionId == session) {
      // Busy or offline for a moment: try once more, in order.
      _trace('signal batch failed (${r.error}), retrying');
      await Future.delayed(const Duration(milliseconds: 700));
      if (mySessionId == session) await ChatApi.callSignalBatch(session, batch);
    }
  }

  void _sendData(CallPeer peer, String event, Map<String, Object?> payload) {
    if (!peer.dataOpen || peer.dataChannel == null) return;
    peer.dataChannel!.send(
      RTCDataChannelMessage(
        jsonEncode({
          'event': event,
          'channelId': channelId,
          'payload': payload,
        }),
      ),
    );
  }

  void _sendInfo(CallPeer peer) => _sendData(peer, 'info', {
    'isSelfMuted': muted,
    'isTalking': selfTalking,
    'isCameraOn': cameraOn,
    'isScreenSharingOn': screenSharing,
    'isDeaf': deafened,
    'isRaisingHand': handRaised,
  });

  void _broadcastInfo() {
    for (final p in peers.values) {
      _sendInfo(p);
    }
  }

  Future<void> _work = Future.value();

  /// Run WebRTC steps one after another, across all connections. Two of
  /// them interleaving — a track being wired up on one connection while an
  /// answer is applied on another — crashed the native WebRTC library
  /// (SIGABRT on its signalling thread, seen joining a call with a screen
  /// already shared). Odoo's web client is safe from this by being
  /// single-threaded; on the phone each step awaits the native side.
  /// [send] for every connection, one at a time on the WebRTC queue.
  /// One queued step per person: the queue's time limit covered everyone at
  /// once, so in a group one slow link (a phone decoding several videos)
  /// used it up and the people after it never got the change — turning the
  /// camera on reached one person of three.
  Future<void> _eachPeer(Future<void> Function(CallPeer) send) async {
    for (final p in List.of(peers.values)) {
      await _serial(() async {
        if (peers[p.sessionId] == p) await send(p);
      });
    }
  }

  Future<void> _serial(Future<void> Function() step) {
    final next = _work
        .then((_) => step().timeout(const Duration(seconds: 20)))
        .catchError((Object e) {
          _trace('step failed: $e');
        });
    _work = next;
    return next;
  }

  Future<void> _onPeerMessage(int from, String raw) async {
    final Object? decoded;
    try {
      decoded = jsonDecode(raw);
    } catch (_) {
      return;
    }
    if (decoded is! Map) return;
    if (decoded['channelId'] != null && decoded['channelId'] != channelId)
      return;
    final event = decoded['event'];
    final payload = decoded['payload'] is Map
        ? Map<String, Object?>.from(decoded['payload'] as Map)
        : <String, Object?>{};
    if (event != 'ice-candidate') {
      final state = peers[from] == null
          ? 'no peer'
          : '${await peers[from]!.connection.getSignalingState()}';
      _trace('got $event from $from ($state)');
    }
    switch (event) {
      case 'offer':
        final existing = peers[from];
        if (existing != null &&
            await existing.connection.getSignalingState() ==
                RTCSignalingState.RTCSignalingStateHaveLocalOffer) {
          // Both sides offered at once. Odoo's rule (peer_to_peer.js,
          // hasPriority): the offer from the higher session id wins, the
          // other side drops its own. Theirs loses: ignore it, they answer
          // ours. Ours loses: start over as the answering side.
          final mine = mySessionId ?? 0;
          if (from < mine) {
            _trace('offer collision with $from: keeping ours');
            return;
          }
          _trace('offer collision with $from: taking theirs');
          await _dropPeer(from, left: false);
        }
        // Someone new (joined since our last heartbeat): list them now,
        // not up to 8 s later.
        if (!members.any((m) => m.sessionId == from)) unawaited(_ping());
        final peer = await _peer(from, offering: false);
        final sdp = payload['sdp'] as Map;
        await peer.connection.setRemoteDescription(
          RTCSessionDescription('${sdp['sdp']}', '${sdp['type']}'),
        );
        peer.remoteDescriptionSet = true;
        await _flushCandidates(peer);
        if (payload['sequence'] is num)
          peer.sequence = (payload['sequence'] as num).toInt();
        var transceivers = await peer.connection.getTransceivers();
        final audio = localStream?.getAudioTracks().firstOrNull;
        final video = localStream?.getVideoTracks().firstOrNull;
        // Odoo's web client opens with a data-channel-only offer; the side
        // that answers adds the audio, camera and screen slots (in that
        // order) and then offers them back (peer_to_peer.js, OFFER case).
        // Without this the call connects but carries no sound or video.
        final addSlots = transceivers.isEmpty;
        if (addSlots) {
          await _addTransceiver(
            peer.connection,
            audio,
            RTCRtpMediaType.RTCRtpMediaTypeAudio,
            TransceiverDirection.SendRecv,
          );
          await _addTransceiver(
            peer.connection,
            video,
            RTCRtpMediaType.RTCRtpMediaTypeVideo,
            video != null
                ? TransceiverDirection.SendRecv
                : TransceiverDirection.RecvOnly,
          );
          await _addTransceiver(
            peer.connection,
            null,
            RTCRtpMediaType.RTCRtpMediaTypeVideo,
            TransceiverDirection.RecvOnly,
          );
          transceivers = await peer.connection.getTransceivers();
        }
        if (transceivers.isNotEmpty) {
          await transceivers[0].sender.replaceTrack(audio);
          await transceivers[0].setDirection(TransceiverDirection.SendRecv);
        }
        if (transceivers.length > 1) {
          await transceivers[1].sender.replaceTrack(video);
          await transceivers[1].setDirection(
            video != null
                ? TransceiverDirection.SendRecv
                : TransceiverDirection.RecvOnly,
          );
        }
        final answer = await peer.connection.createAnswer();
        await peer.connection.setLocalDescription(answer);
        _signal(
          [from],
          'answer',
          {
            'sdp': {'type': answer.type, 'sdp': answer.sdp},
          },
        );
        if (addSlots) {
          // Offer our audio/camera/screen back once the first (data-only)
          // link is up. Sent at once — 50 ms after the answer, mid-ICE — Odoo
          // web dropped the connection 5 s later and started over: every
          // phone-to-browser call took ~12 s to connect.
          unawaited(() async {
            for (
              var i = 0;
              i < 40 && !peer.dataOpen && peers[from] == peer;
              i++
            ) {
              await Future.delayed(const Duration(milliseconds: 100));
            }
            if (peers[from] != peer) return;
            await _serial(() async {
              if (peers[from] == peer) await _renegotiate(peer);
            });
          }());
        }
        if (phase == CallPhase.outgoing) phase = CallPhase.connecting;
        notifyListeners();
      case 'answer':
        final peer = peers[from];
        if (peer == null) return;
        // As Odoo's own client: only an answer we are waiting for.
        if (await peer.connection.getSignalingState() !=
            RTCSignalingState.RTCSignalingStateHaveLocalOffer) {
          return;
        }
        final sdp = payload['sdp'] as Map;
        await peer.connection.setRemoteDescription(
          RTCSessionDescription('${sdp['sdp']}', '${sdp['type']}'),
        );
        peer.remoteDescriptionSet = true;
        await _flushCandidates(peer);
      case 'ice-candidate':
        final c = payload['candidate'];
        if (c is! Map) return;
        final candidate = RTCIceCandidate(
          c['candidate'] as String?,
          c['sdpMid'] as String?,
          (c['sdpMLineIndex'] as num?)?.toInt(),
        );
        final peer = peers[from] ?? await _peer(from, offering: false);
        _trace(
          'candidate in from $from: ${RegExp(r' typ (\w+)').firstMatch('${c['candidate']}')?.group(1)} '
          '${peer.remoteDescriptionSet ? 'added' : 'queued'}',
        );
        if (peer.remoteDescriptionSet) {
          await peer.connection.addCandidate(candidate);
        } else {
          peer.pendingCandidates.add(candidate);
        }
      case 'disconnect':
        // Only a hint. Their link to us closed — not necessarily the call:
        // Odoo's web client closes every peer-to-peer link when a call of
        // 3+ moves to an SFU server, and a flaky network does the same. And
        // it may not even be about this link: Odoo addresses peer messages
        // to the person, so after we rejoin, a "disconnect" meant for our
        // old session arrives here too — closing the new link on it
        // crashed the native WebRTC library mid-negotiation. The heartbeat
        // looks at the real connection state and reconnects if needed.
        final peer = peers[from];
        if (peer != null)
          peer.badSince ??= DateTime.now().subtract(_repairAfter ~/ 2);
      case 'trackChange':
        final peer = peers[from];
        final state = payload['state'];
        if (peer != null && payload['type'] == 'camera' && state is Map) {
          peer.cameraOn = state['isSendingVideo'] == true;
          _applyProximity();
          notifyListeners();
        }
      case 'info':
        final peer = peers[from];
        _trace(
          'info from $from: camera=${payload['isCameraOn']} peer=${peer != null}',
        );
        if (peer != null) {
          peer.cameraOn = payload['isCameraOn'] == true;
          peer.screenOn = payload['isScreenSharingOn'] == true;
          peer.muted = payload['isSelfMuted'] == true;
          peer.deaf = payload['isDeaf'] == true;
          final hand = payload['isRaisingHand'];
          peer.handRaised = hand != null && hand != false && hand != 0;
          if (payload.containsKey('isTalking')) {
            final t = payload['isTalking'] == true;
            peer.talking = t;
            peer._talkUntil = t
                ? DateTime.now().add(const Duration(seconds: 2))
                : null;
          }
          _applyProximity();
          notifyListeners();
        }
    }
  }

  Future<void> _flushCandidates(CallPeer peer) async {
    for (final c in peer.pendingCandidates) {
      await peer.connection.addCandidate(c);
    }
    peer.pendingCandidates.clear();
  }

  /// [left]: they are out of the call, not just our link to them.
  Future<void> _dropPeer(int id, {bool left = true}) async {
    final peer = peers.remove(id);
    if (peer == null) return;
    _trace(
      'drop link $id (left=$left) from ${StackTrace.current.toString().split('\n').skip(1).take(3).map((l) => l.replaceAll(RegExp(r'\s+'), ' ').trim()).join(' <- ')}',
    );
    peer._checkingTimer?.cancel();
    try {
      await peer.dataChannel?.close();
      await peer.connection.close();
      await peer.renderer.dispose();
      await peer.screenRenderer.dispose();
    } catch (_) {
      // already closed or disposed
    }
    if (left) {
      members = members.where((m) => m.sessionId != id).toList();
      _missingSince.remove(id);
      _repairs.remove(id);
    }
    _checkAlone();
    notifyListeners();
  }

  // ── Heartbeat and events ─────────────────────────────────────────────────

  /// Whether it is this phone that lost the network (else the other side).
  bool get selfOffline => deviceOffline || (_pingFails >= 2 && peers.isEmpty);

  /// "Reconnecting…": our heartbeats fail (we are offline), or — in a
  /// one-to-one call — the media link to the other person dropped (they
  /// are offline). WebRTC notices that within ~5 s, heartbeats only after
  /// two misses, so both sides now see it at once.
  void _updateReconnecting() {
    // Not while hanging up: the links being closed report "disconnected",
    // which left the next call starting as "reconnecting" and ending at
    // its first heartbeat.
    if (_cleaning ||
        (phase != CallPhase.connected && phase != CallPhase.connecting))
      return;
    // Once connected, anything but connected is down (a restart passes
    // through "checking", which is still no sound).
    final linkDown =
        !isGroup &&
        peers.values.isNotEmpty &&
        peers.values.every(
          (p) =>
              p.iceState !=
                  RTCIceConnectionState.RTCIceConnectionStateConnected &&
              p.iceState !=
                  RTCIceConnectionState.RTCIceConnectionStateCompleted,
        );
    // Heartbeats failing while the media still flows is the Odoo server
    // being down, not the call: the two phones keep talking directly.
    final serverOnlyDown = _pingFails >= 2 && peers.isNotEmpty && !linkDown;
    final now =
        deviceOffline ||
        (_pingFails >= 2 && !serverOnlyDown) ||
        (phase == CallPhase.connected && linkDown);
    _linkDownSince = now ? (_linkDownSince ?? DateTime.now()) : null;
    if (now != reconnecting) {
      reconnecting = now;
      if (now) quality = CallQuality.poor;
      notifyListeners();
    }
  }

  /// This phone is online again: rebuild the call's links now rather than
  /// after the heartbeat's repair delay (~20 s), which with a lost first
  /// offer let a 20 s outage run past the give-up time. A short pause lets
  /// the websocket reconnect first, or the new offer's answer is missed.
  void _networkBack() {
    Future.delayed(const Duration(seconds: 3), () async {
      if (!busy || phase != CallPhase.connected) return;
      final now = DateTime.now();
      for (final p in peers.values) {
        if (p.iceState !=
                RTCIceConnectionState.RTCIceConnectionStateConnected &&
            p.iceState !=
                RTCIceConnectionState.RTCIceConnectionStateCompleted) {
          p.badSince = now.subtract(_repairAfter);
        }
      }
      _repairs.clear();
      _missingSince.updateAll((_, _) => now.subtract(_repairAfter));
      await _ping();
    });
  }

  /// When the network went; after [_linkGiveUp] without it the call ends.
  DateTime? _linkDownSince;
  static const _linkGiveUp = Duration(seconds: 60);

  /// Called by the heartbeat, which keeps running while offline.
  Future<bool> _gaveUpReconnecting() async {
    final since = _linkDownSince;
    if (since == null || DateTime.now().difference(since) < _linkGiveUp)
      return false;
    _linkDownSince = null;
    await _fail('Call ended: connection lost');
    return true;
  }

  /// Signal bars: the worst link's round-trip time and packet loss over the
  /// last few seconds (loss matters most for voice; above ~8 % it breaks up).
  Future<void> _measureQuality() async {
    if (phase != CallPhase.connected) return;
    var worst = CallQuality.good;
    for (final p in List.of(peers.values)) {
      final List<StatsReport> reports;
      try {
        reports = await p.connection.getStats();
      } catch (_) {
        continue;
      }
      double? rtt;
      var lost = 0, received = 0;
      for (final r in reports) {
        final v = r.values;
        if (r.type == 'candidate-pair' &&
            (v['nominated'] == true || v['state'] == 'succeeded')) {
          final t = (v['currentRoundTripTime'] as num?)?.toDouble();
          if (t != null) rtt = rtt == null ? t : (t > rtt ? t : rtt);
        }
        if (r.type == 'inbound-rtp') {
          lost += (v['packetsLost'] as num?)?.toInt() ?? 0;
          received += (v['packetsReceived'] as num?)?.toInt() ?? 0;
        }
      }
      final dLost = lost - p._lastLost, dRecv = received - p._lastReceived;
      p._lastLost = lost;
      p._lastReceived = received;
      final loss = dLost + dRecv > 0 ? dLost / (dLost + dRecv) : 0.0;
      var q = CallQuality.good;
      if (dRecv <= 0 || loss > 0.08 || (rtt ?? 0) > 0.6) {
        q = CallQuality.poor;
      } else if (loss > 0.03 || (rtt ?? 0) > 0.3) {
        q = CallQuality.fair;
      }
      // Worse only after two readings in a row (one slow round trip or a
      // link still starting showed "Weak connection" on a fine call);
      // better at once.
      final agreed = q.index < p._lastRaw.index ? q.index : p._lastRaw.index;
      p._lastRaw = q;
      p.quality = q.index <= p.quality.index
          ? q
          : CallQuality.values[agreed > p.quality.index
                ? agreed
                : p.quality.index];
      if (p.quality.index > worst.index) worst = p.quality;
    }
    if (reconnecting) worst = CallQuality.poor;
    if (worst != quality) {
      quality = worst;
      notifyListeners();
    }
  }

  Future<void> _ping() async {
    final session = mySessionId;
    if (session == null) return;
    _updateReconnecting();
    if (await _gaveUpReconnecting()) return;
    final asked = DateTime.now();
    final r = await ChatApi.callPing(session);
    // Offline for a moment: keep trying; the next answer decides. After two
    // misses in a row (16 s) the call screen says it is reconnecting.
    if (!r.ok) {
      _pingFails++;
      _updateReconnecting();
      return;
    }
    if (_pingFails > 0) {
      _pingFails = 0;
      _updateReconnecting();
    }
    if (r.data['ended'] == true) {
      // Our session is gone. In a group call that is still going (we were
      // cut off, e.g. the network dropped for over a minute) join again.
      if (isGroup && !_userLeft && await _rejoin()) return;
      await _remoteEnded('ended');
      return;
    }
    _readMembers(r.data);
    // Anyone who left without a word (their app died): drop them. Only
    // links older than this heartbeat: a person who joined while it was on
    // its way is missing from its answer, and their working link was
    // closed 3 s into every call (then "connection dropped" for 20 s).
    // And not on one reply alone while the link itself is up: a reply can
    // be stale, and dropping a working link cost 20 s of "Reconnecting…".
    final live = _others(r.data).toSet();
    for (final entry in peers.entries.toList()) {
      final peer = entry.value;
      if (live.contains(entry.key) || !peer.createdAt.isBefore(asked)) {
        peer._missing = 0;
        continue;
      }
      peer._missing++;
      final up =
          peer.iceState ==
              RTCIceConnectionState.RTCIceConnectionStateConnected ||
          peer.iceState == RTCIceConnectionState.RTCIceConnectionStateCompleted;
      if (!up || peer._missing >= 2) {
        await _serial(() => _dropPeer(entry.key));
      }
    }
    await _repairLinks(live);
    _checkAlone();
    notifyListeners();
  }

  /// Sessions in the call we have no working link to, and since when.
  final Map<int, DateTime> _missingSince = {};
  final Map<int, int> _repairs = {};
  static const _repairAfter = Duration(seconds: 12);
  static const _maxRepairs = 4;

  /// Reconnect to anyone still in the call whose link to us is missing or
  /// broken. Happens when Odoo's web moves a 3+ call to its SFU server (it
  /// drops its peer-to-peer links, but still answers a new offer — that is
  /// Odoo's own fallback for clients that cannot use the SFU), or after a
  /// network blip on either side. Waits [_repairAfter] first, so a person
  /// who just joined gets to send their own offer.
  Future<void> _repairLinks(Set<int> live) async {
    if (phase == CallPhase.ended || phase == CallPhase.idle) return;
    final now = DateTime.now();
    _missingSince.removeWhere((id, _) => !live.contains(id));
    for (final id in live) {
      final peer = peers[id];
      if (peer != null) {
        final ice = await peer.connection.getIceConnectionState();
        // Never connected counts too: an offer or answer lost on the way
        // leaves a link waiting forever.
        final bad =
            ice == RTCIceConnectionState.RTCIceConnectionStateFailed ||
            ice == RTCIceConnectionState.RTCIceConnectionStateClosed ||
            ice == RTCIceConnectionState.RTCIceConnectionStateDisconnected ||
            ice == RTCIceConnectionState.RTCIceConnectionStateNew ||
            ice == RTCIceConnectionState.RTCIceConnectionStateChecking;
        if (!bad) {
          peer.badSince = null;
          _repairs.remove(id);
          continue;
        }
        peer.badSince ??= now;
        if (now.difference(peer.badSince!) < _repairAfter) continue;
        await _serial(() async {
          if (peers[id] == peer) await _dropPeer(id, left: false);
        });
      } else if (_creating.containsKey(id)) {
        continue;
      } else {
        final since = _missingSince.putIfAbsent(id, () => now);
        if (now.difference(since) < _repairAfter) continue;
      }
      final tries = _repairs[id] ?? 0;
      if (tries >= _maxRepairs) continue;
      _repairs[id] = tries + 1;
      _missingSince.remove(id);
      _trace('reconnecting to $id (attempt ${tries + 1})');
      await _serial(() async {
        if (peers.containsKey(id) || !busy) return;
        // A newer sequence than the dropped link, or Odoo refuses the offer.
        _sequence = DateTime.now().millisecondsSinceEpoch;
        final peer2 = await _peer(id, offering: true);
        peer2.sequence = _sequence;
        await _renegotiate(peer2);
      });
    }
  }

  /// Group call, everyone else gone: wait for them a while, then leave.
  void _checkAlone() {
    if (!isGroup || phase == CallPhase.outgoing) return;
    if (others.isNotEmpty) {
      aloneSince = null;
      return;
    }
    aloneSince ??= DateTime.now();
    if (DateTime.now().difference(aloneSince!) >= aloneTimeout) {
      hangUp(message: 'Everyone left');
    }
  }

  /// Join the same group call again after being cut off. True when there
  /// was still a call to go back to.
  Future<bool> _rejoin() async {
    final channel = channelId;
    if (channel == null || _rejoins >= 3) return false;
    _rejoins++;
    _trace('rejoining channel $channel (attempt $_rejoins)');
    await _serial(() async {
      for (final id in peers.keys.toList()) {
        await _dropPeer(id);
      }
    });
    final r = await ChatApi.callJoin(channel, video: cameraOn);
    if (!r.ok) return false;
    final everyoneElse = (r.data['sessions'] as List? ?? const [])
        .whereType<Map>()
        .where(
          (s) =>
              (s['id'] as num).toInt() !=
              (r.data['session_id'] as num?)?.toInt(),
        );
    if (everyoneElse.isEmpty) {
      // Nobody left to talk to: don't sit in a fresh empty call.
      await ChatApi.callLeave(channel);
      return false;
    }
    phase = CallPhase.connecting;
    await _joined(r.data);
    return true;
  }

  void _onBus(dynamic event) {
    final type = event.type as String;
    final payload = event.payload as Map<String, Object?>;
    final channel = (payload['channel_id'] as num?)?.toInt();
    switch (type) {
      case 'kormi.call/incoming':
        debugPrint(
          'kormi-ring: bus ch=$channel sent_at=${payload['sent_at']} call=${payload['call_id']}',
        );
        if (channel == null || staleRing(payload['sent_at'])) return;
        final group =
            payload['channel_type'] == 'group' ||
            payload['channel_type'] == 'channel';
        incoming(
          channelId: channel,
          name: group
              ? '${payload['caller_name'] ?? 'Call'} · ${payload['channel_name'] ?? 'Group'}'
              : '${payload['caller_name'] ?? 'Call'}',
          video: payload['video'] == true,
          avatar: _str(payload['caller_avatar']),
          group: group,
          sentAt: payload['sent_at'],
          ringCallId: payload['call_id'],
        );
      case 'kormi.call/moved':
        final to = (payload['to'] as num?)?.toInt();
        if (channel == null || channel != channelId || to == null || !busy)
          return;
        _trace('call moved to group $to by ${payload['by']}');
        _moving = true;
        _switchTo(
          to,
          '${payload['name'] ?? name}',
        ).whenComplete(() => _moving = false);
      case 'kormi.call/ringing':
        if (channel == null || channel != channelId || delivered) return;
        delivered = true;
        notifyListeners();
      case 'kormi.call/recording':
        if (channel == null || channel != channelId) return;
        recordingBy = payload['on'] == true ? '${payload['by'] ?? ''}' : null;
        notifyListeners();
      case 'kormi.call/ended':
        if (channel == null) return;
        final ended = payload['call_id'];
        if (_incoming?.channelId == channel &&
            !_isOtherCall(ended, _ringCallId)) {
          _incoming = null;
          if (_callkitId != null) FlutterCallkitIncoming.endCall(_callkitId!);
        }
        if (channel == channelId && !_isOtherCall(ended, callId)) {
          _remoteEnded('${payload['reason'] ?? 'ended'}');
        }
      case 'discuss.channel.rtc.session/ended':
        if ((payload['sessionId'] as num?)?.toInt() == mySessionId) {
          if (isGroup && !_userLeft) {
            _rejoin().then((back) {
              if (!back) _remoteEnded('ended');
            });
          } else {
            _remoteEnded('ended');
          }
        }
      case 'discuss.channel.rtc.session/peer_notification':
        final sender = (payload['sender'] as num?)?.toInt();
        final notes = payload['notifications'];
        if (sender == null || notes is! List) return;
        for (final n in notes) {
          if (n is String) _serial(() => _onPeerMessage(sender, n));
        }
    }
  }

  /// A push for a call or its end, while the app is open or just woken.
  Future<void> onPush(Map<String, dynamic> data) async {
    final channel = int.tryParse('${data['channel_id']}');
    if (channel == null) return;
    if (data['kind'] == 'call_incoming') {
      debugPrint(
        'kormi-ring: push ch=$channel sent_at=${data['sent_at']} call=${data['call_id']}',
      );
      if (staleRing(data['sent_at'])) return;
      final group =
          data['channel_type'] == 'group' || data['channel_type'] == 'channel';
      await incoming(
        channelId: channel,
        name: group
            ? '${data['caller_name'] ?? 'Call'} · ${data['channel_name'] ?? 'Group'}'
            : '${data['caller_name'] ?? data['title'] ?? 'Call'}',
        video: data['video'] == '1',
        avatar: _str(data['caller_avatar']),
        group: group,
        sentAt: data['sent_at'],
        ringCallId: data['call_id'],
      );
    } else if (data['kind'] == 'call_ended') {
      final ended = data['call_id'];
      if (_incoming?.channelId == channel &&
          !_isOtherCall(ended, _ringCallId)) {
        _incoming = null;
        if (_callkitId != null)
          await FlutterCallkitIncoming.endCall(_callkitId!);
      }
      if (channel == channelId && !_isOtherCall(ended, callId)) {
        await _remoteEnded('${data['reason'] ?? 'ended'}');
      }
    }
  }

  Future<void> _onCallkit(CallEvent? event) async {
    // Only events for the ring or call in hand: an old CallKit entry being
    // cleared must never hang up, decline or answer the current call.
    bool current(String? id) => _callkitId == null || id == _callkitId;
    switch (event) {
      case CallEventActionCallIncoming(:final callKitParams):
        // However the ring got here (websocket, or a push handled while the
        // app slept), it is on screen now: tell the caller "Ringing…".
        final channel = int.tryParse(
          '${callKitParams.extra?['channel_id'] ?? ''}',
        );
        final sentAt = callKitParams.extra?['sent_at'];
        if (channel != null &&
            !staleRing(sentAt) &&
            _ackedRing != '$channel:$sentAt') {
          _ackedRing = '$channel:$sentAt';
          unawaited(ChatApi.callRinging(channel));
        }
      case CallEventActionCallAccept(:final callKitParams):
        if (busy) return; // already in a call: a stale accept
        await _acceptFromCallkit(callKitParams);
      case CallEventActionCallDecline(:final callKitParams):
        if (_incoming != null && current(callKitParams.id) && !busy)
          await decline();
      case CallEventActionCallTimeout(:final id):
        if (_incoming != null && current(id) && !busy) await decline();
      case CallEventActionCallEnded(:final callKitParams):
        if (busy && current(callKitParams.id)) await hangUp();
      case CallEventActionCallToggleMute(:final isMuted):
        if (isMuted != muted) await toggleMute();
      default:
        break;
    }
  }

  Future<void> _acceptFromCallkit(CallKitParams params) async {
    if (busy) return;
    if (_incoming == null) {
      final extra = params.extra ?? const {};
      final channel = int.tryParse('${extra['channel_id']}');
      if (channel == null) return;
      _incoming = (
        channelId: channel,
        name: params.nameCaller ?? 'Call',
        avatar: null,
        video: params.type == 1,
        group: '${extra['group'] ?? ''}' == '1',
      );
      _callkitId = params.id;
    }
    await ChatStore.instance.start();
    await answer();
  }

  // ── Helpers ───────────────────────────────────────────────────────────────

  void _reset({
    required int channelId,
    required String name,
    String? avatar,
    required bool video,
    bool group = false,
  }) {
    this.channelId = channelId;
    isGroup = group;
    callId = null; // set by the join reply (or, answering, by the ring)
    members = const [];
    aloneSince = null;
    _userLeft = false;
    _rejoins = 0;
    this.name = name;
    this.avatar = avatar;
    videoCall = video;
    muted = false;
    cameraOn = false;
    speakerOn = video;
    frontCamera = true;
    connectedAt = null;
    endMessage = null;
    mySessionId = null;
    if (_iceKnown.isCompleted) _iceKnown = Completer<void>();
    reconnecting = false;
    _pingFails = 0;
    _linkDownSince = null;
    deviceOffline = false;
    quality = CallQuality.good;
    delivered = false;
  }

  /// One CallKit id per call: the same ring arriving twice (websocket and
  /// push, or push in the background isolate) must stay one entry — a
  /// time-based id made two or three, whose leftovers later hung up or
  /// answered the wrong call. But not one id per conversation either: the
  /// ring plugin files Android Telecom calls under this id, and when a call
  /// ended just as the next one in the same chat began, the old call's
  /// cleanup removed the new call's entry. That call then stayed "ringing"
  /// in Telecom for good, and Android refused every later ring
  /// (MAX_RINGING_CALLS) — a locked phone no longer woke for calls.
  /// The server's call id (0 from older servers) makes it per call.
  static String _uuid(int channelId, [int? callId]) {
    final c = channelId.toRadixString(16).padLeft(8, '0');
    final n = (callId ?? 0).toRadixString(16).padLeft(12, '0');
    return '${c.substring(c.length - 8)}-0000-4000-8000-${n.substring(n.length - 12)}';
  }

  int? _ringSentAt;

  /// The server's id for the call in hand (its call log) and for the ring
  /// on screen. "Ended" notices carry the id of the call they are about.
  int? callId;
  int? _ringCallId;

  /// True when [ended] names a different call than [current]: a late push
  /// from an earlier call in the same chat, which used to hang up the call
  /// just answered. Unknown ids (older servers) count as this call.
  static bool _isOtherCall(Object? ended, int? current) {
    final id = ended is num ? ended.toInt() : int.tryParse('${ended ?? ''}');
    if (id == null || id == 0 || current == null || current == 0) return false;
    return id != current;
  }

  CallKitParams _callkitParams(String caller, String? avatar, bool video) =>
      callkitParams(
        id: _callkitId!,
        caller: caller,
        video: video,
        avatar: avatar,
        channelId: _incoming?.channelId ?? channelId ?? 0,
        group: _incoming?.group ?? isGroup,
        sentAt: _ringSentAt,
        callId: _ringCallId,
      );

  /// The full-screen ring. Static so the background push handler, which
  /// runs without the app's state, can show the same one.
  static CallKitParams callkitParams({
    required String id,
    required String caller,
    required bool video,
    required int channelId,
    String? avatar,
    bool group = false,
    Object? sentAt,
    Object? callId,
  }) => CallKitParams(
    id: id,
    nameCaller: caller,
    // A signed link from the server: the call screen loads it without the
    // app's session. Empty shows the plugin's default silhouette.
    avatar: (avatar ?? '').isEmpty ? null : avatar,
    appName: 'kormiDotHRM',
    handle: video ? 'Video call' : 'Voice call',
    type: video ? 1 : 0,
    duration: 45000,
    extra: {
      'channel_id': '$channelId',
      'group': group ? '1' : '0',
      // When the server sent the ring: lets a restart drop old rings.
      'sent_at': '${sentAt ?? DateTime.now().millisecondsSinceEpoch ~/ 1000}',
      'call_id': '${callId ?? ''}',
    },
    missedCallNotification: const NotificationParams(
      showNotification: true,
      subtitle: 'Missed call',
      isShowCallback: false,
    ),
    android: const AndroidParams(
      isCustomNotification: true,
      isShowLogo: false,
      backgroundColor: '#101B2C',
      actionColor: '#16856B',
      textColor: '#FFFFFF',
      incomingCallNotificationChannelName: 'Incoming calls',
      missedCallNotificationChannelName: 'Missed calls',
      isShowFullLockedScreen: true,
      isImportant: true,
      textAccept: 'Answer',
      textDecline: 'Decline',
    ),
    ios: const IOSParams(
      handleType: 'generic',
      supportsVideo: true,
      audioSessionMode: 'voiceChat',
    ),
  );

  static String callkitIdFor(int channelId, [Object? callId]) =>
      _uuid(channelId, int.tryParse('${callId ?? ''}'));

  static String? _str(Object? v) => v == null || '$v'.isEmpty ? null : '$v';

  /// A ring the server stamped more than 40 s ago (the ring itself lasts 45)
  /// is for a call that is already over: a phone coming back online, or a
  /// queued push, must not ring for it. Unstamped rings (older servers) ring.
  static bool staleRing(Object? sentAt) {
    final t = sentAt is num ? sentAt.toInt() : int.tryParse('${sentAt ?? ''}');
    if (t == null || t <= 0) return false;
    final age = DateTime.now().millisecondsSinceEpoch ~/ 1000 - t;
    return age > 40;
  }

  bool _serviceHasScreen = false;

  /// The call's foreground service. Its types cannot be changed while it
  /// runs, so adding or removing screen capture restarts it.
  Future<void> _startForeground({bool screen = false}) async {
    if (await FlutterForegroundTask.isRunningService) {
      if (_serviceHasScreen == screen) return;
      await FlutterForegroundTask.stopService();
    }
    _serviceHasScreen = screen;
    // Android 14 refuses a camera-type service without camera permission.
    final camera = await Permission.camera.isGranted;
    await FlutterForegroundTask.startService(
      serviceTypes: [
        ForegroundServiceTypes.microphone,
        if (camera) ForegroundServiceTypes.camera,
        if (screen) ForegroundServiceTypes.mediaProjection,
      ],
      notificationTitle: 'Call with $name',
      notificationText: 'Tap to return to the call',
    );
  }

  static const callRoute = '/kormi-call';
  int _screens = 0;

  /// CallPage reports itself, so "Return to call" goes back to the one on
  /// the stack instead of stacking a second.
  void screenShown() => _screens++;
  void screenHidden() => _screens = (_screens - 1).clamp(0, 99);

  /// Show the call screen again (from the chat, a notification…).
  void openScreen() {
    final nav = navigatorKey.currentState;
    if (nav == null || !busy) return;
    if (_screens > 0) {
      nav.popUntil((r) => r.settings.name == callRoute || r.isFirst);
      return;
    }
    _openScreen();
  }

  void _openScreen() {
    final nav = navigatorKey.currentState;
    if (nav == null) return;
    nav.push(
      MaterialPageRoute(
        settings: const RouteSettings(name: callRoute),
        builder: (_) => const CallPage(),
        fullscreenDialog: true,
      ),
    );
  }

  void _say(BuildContext context, String text) {
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
  }

  @override
  void dispose() {
    _busSub?.cancel();
    _callkitSub?.cancel();
    super.dispose();
  }
}
