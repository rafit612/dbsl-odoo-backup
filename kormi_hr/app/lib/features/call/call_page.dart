import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:floating/floating.dart';
import 'package:flutter_webrtc/flutter_webrtc.dart';
import 'package:share_plus/share_plus.dart';

import '../chat/data/chat_store.dart';
import '../chat/pages/conversation_page.dart';
import '../chat/pages/people_picker_page.dart';
import '../chat/widgets/chat_widgets.dart';
import 'call_manager.dart';
import '../../core/design/kormi_communication.dart';

/// The call screen. Follows [CallManager]; closes itself when the call is
/// over, after showing how it ended.
///
/// One-to-one: the other person full screen, you in a corner. Group: a grid
/// of everyone, or one large speaker with the rest in a strip. A shared
/// screen always takes the main area. Whoever is speaking gets a green ring
/// and a pulsing mic; a red REC badge shows while Odoo web records the call.
/// Leaving the app during a call shrinks it to picture-in-picture.
class CallPage extends StatefulWidget {
  const CallPage({super.key});

  @override
  State<CallPage> createState() => _CallPageState();
}

class _CallPageState extends State<CallPage> {
  final _call = CallManager.instance;
  final _floating = Floating();
  Timer? _clock;
  bool _closing = false;

  /// Group layout: false = grid, true = one big speaker.
  bool _speakerLayout = false;
  int? _pinned; // session id shown big in speaker layout

  @override
  void initState() {
    super.initState();
    _call.screenShown();
    _call.addListener(_changed);
    _clock = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted) setState(() {});
    });
    _enablePip();
  }

  Future<void> _enablePip() async {
    try {
      if (await _floating.isPipAvailable) {
        await _floating.enable(
          const OnLeavePiP(aspectRatio: Rational.vertical()),
        );
      }
    } catch (_) {
      // PiP is a nicety; the call goes on without it.
    }
  }

  @override
  void dispose() {
    _call.screenHidden();
    _call.removeListener(_changed);
    _clock?.cancel();
    _floating.cancelOnLeavePiP().catchError((_) {});
    super.dispose();
  }

  void _changed() {
    if (!mounted) return;
    if (_call.phase == CallPhase.idle && !_closing) {
      _closing = true;
      Navigator.of(context).maybePop();
      return;
    }
    setState(() {});
  }

  String get _status {
    switch (_call.phase) {
      case CallPhase.outgoing:
        return _call.delivered ? 'Ringing…' : 'Calling…';
      case CallPhase.incoming:
        return 'Incoming call';
      case CallPhase.connecting:
        return 'Connecting…';
      case CallPhase.connected:
        if (_call.reconnecting) return 'Reconnecting…';
        if (_call.isGroup && _call.others.isEmpty) {
          final left =
              aloneTimeout -
              DateTime.now().difference(_call.aloneSince ?? DateTime.now());
          return 'Waiting for others… (${left.inMinutes}:${(left.inSeconds % 60).toString().padLeft(2, '0')})';
        }
        final d = DateTime.now().difference(
          _call.connectedAt ?? DateTime.now(),
        );
        final h = d.inHours;
        final m = (d.inMinutes % 60).toString().padLeft(2, '0');
        final s = (d.inSeconds % 60).toString().padLeft(2, '0');
        final time = h > 0 ? '$h:$m:$s' : '$m:$s';
        return _call.isGroup
            ? '$time · ${_call.others.length + 1} people'
            : time;
      case CallPhase.ended:
        return _call.endMessage ?? 'Call ended';
      case CallPhase.idle:
        return '';
    }
  }

  String get _myName =>
      _call.members
          .where((m) => m.sessionId == _call.mySessionId)
          .firstOrNull
          ?.name ??
      'You';

  // ── Actions ──────────────────────────────────────────────────────────────

  Future<void> _pickOutput() async {
    final outputs = await _call.audioOutputs();
    if (!mounted) return;
    if (outputs.length <= 1) {
      await _call.setSpeaker(!_call.speakerOn);
      return;
    }
    final picked = await showModalBottomSheet<MediaDeviceInfo>(
      context: context,
      showDragHandle: true,
      builder: (sheet) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            for (final o in outputs)
              ListTile(
                leading: Icon(_outputIcon(o.label)),
                title: Text(o.label.isEmpty ? 'Audio output' : o.label),
                onTap: () => Navigator.pop(sheet, o),
              ),
          ],
        ),
      ),
    );
    if (picked != null) await _call.selectOutput(picked);
  }

  IconData _outputIcon(String label) {
    final l = label.toLowerCase();
    if (l.contains('bluetooth')) return Icons.bluetooth_audio_rounded;
    if (l.contains('headset') ||
        l.contains('wired') ||
        l.contains('headphone')) {
      return Icons.headphones_rounded;
    }
    if (l.contains('speaker')) return Icons.volume_up_rounded;
    return Icons.phone_in_talk_rounded;
  }

  void _say(String text) =>
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

  Future<void> _addPeople() async {
    final exclude = {
      for (final m in _call.members)
        if (m.partnerId != null) m.partnerId!,
    };
    final ids = await PeoplePickerPage.pick(
      context,
      title: 'Add to call',
      action: 'Add and ring',
      exclude: exclude,
    );
    if (ids == null || ids.isEmpty) return;
    final r = await _call.addPeople(ids);
    if (!mounted || r == null) return;
    _say(
      r.ok
          ? 'Ringing ${ids.length == 1 ? 'them' : '${ids.length} people'}…'
          : denialText(r.error, r.message),
    );
  }

  void _openChat() {
    final channel = _call.channelId;
    final conv = ChatStore.instance.conversations
        .where((c) => c.id == channel)
        .firstOrNull;
    if (conv == null) {
      _say('Open this conversation from Chat to write in it.');
      return;
    }
    Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => ConversationPage(conversation: conv)),
    );
  }

  Future<void> _shareInvite() async {
    final conv = ChatStore.instance.conversations
        .where((c) => c.id == _call.channelId)
        .firstOrNull;
    final link = conv?.inviteUrl;
    if (link == null) return;
    await Clipboard.setData(ClipboardData(text: link));
    await SharePlus.instance.share(
      ShareParams(text: 'Join "${conv!.name}": $link'),
    );
  }

  void _participants() {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (sheet) => ListenableBuilder(
        listenable: _call,
        builder: (context, _) => SafeArea(
          child: ConstrainedBox(
            constraints: BoxConstraints(
              maxHeight: MediaQuery.sizeOf(context).height * 0.75,
            ),
            child: ListView(
              shrinkWrap: true,
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 0, 12, 8),
                  child: Wrap(
                    spacing: 12,
                    runSpacing: 8,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      Text(
                        'In this call · ${_call.others.length + 1}',
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                      if (_call.isGroup)
                        FilledButton.tonalIcon(
                          onPressed: () {
                            Navigator.pop(sheet);
                            _addPeople();
                          },
                          icon: const Icon(Icons.person_add_alt_1_rounded),
                          label: const Text('Add people'),
                        ),
                    ],
                  ),
                ),
                ListTile(
                  leading: ChatAvatar(name: _myName, size: 40),
                  title: Text('$_myName (you)'),
                  trailing: _statusIcons(
                    talking: _call.selfTalking,
                    muted: _call.muted,
                    hand: _call.handRaised,
                  ),
                ),
                for (final m in _call.others)
                  ListTile(
                    leading: ChatAvatar(name: m.name, size: 40),
                    title: Text(m.name),
                    subtitle: _call.peers[m.sessionId] == null
                        ? const Text('Connecting…')
                        : null,
                    trailing: _statusIcons(
                      talking: _call.peers[m.sessionId]?.talking ?? false,
                      muted: _call.peers[m.sessionId]?.muted ?? m.muted,
                      hand: _call.peers[m.sessionId]?.handRaised ?? false,
                    ),
                  ),
                const SizedBox(height: 12),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _statusIcons({
    required bool talking,
    required bool muted,
    required bool hand,
  }) => Row(
    mainAxisSize: MainAxisSize.min,
    children: [
      if (hand)
        const Padding(
          padding: EdgeInsets.only(right: 6),
          child: Text('✋', style: TextStyle(fontSize: 18)),
        ),
      Icon(
        muted ? Icons.mic_off_rounded : Icons.mic_rounded,
        color: muted
            ? Colors.redAccent
            : (talking ? const Color(0xFF22C55E) : null),
      ),
    ],
  );

  void _more() {
    final hasLink = ChatStore.instance.conversations.any(
      (c) => c.id == _call.channelId && c.inviteUrl != null,
    );
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      // Taller than half the screen in a group call (six rows, plus a
      // "… is sharing now" line): let it grow and scroll instead of cutting
      // off the last rows.
      isScrollControlled: true,
      builder: (sheet) {
        void run(VoidCallback f) {
          Navigator.pop(sheet);
          f();
        }

        return SafeArea(
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                ListTile(
                  leading: Icon(
                    _call.screenSharing
                        ? Icons.stop_screen_share_rounded
                        : Icons.screen_share_rounded,
                  ),
                  title: Text(
                    _call.screenSharing
                        ? 'Stop sharing screen'
                        : 'Share screen',
                  ),
                  // One screen at a time: a second share would split everyone's
                  // view (and the other person's screen would be hidden here).
                  subtitle: !_call.screenSharing && _sharer != null
                      ? Text(
                          '${_sharer!.name.isEmpty ? 'Someone' : _sharer!.name} is sharing now',
                        )
                      : null,
                  onTap: () {
                    final other = _sharer;
                    if (!_call.screenSharing && other != null) {
                      Navigator.pop(sheet);
                      ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(
                          content: Text(
                            '${other.name.isEmpty ? 'Someone' : other.name} is sharing their screen. '
                            'You can share when they stop.',
                          ),
                        ),
                      );
                      return;
                    }
                    run(_call.toggleScreenShare);
                  },
                ),
                ListTile(
                  leading: const Text('✋', style: TextStyle(fontSize: 22)),
                  title: Text(_call.handRaised ? 'Lower hand' : 'Raise hand'),
                  onTap: () => run(_call.toggleHand),
                ),
                ListTile(
                  leading: Icon(
                    _call.deafened
                        ? Icons.hearing_rounded
                        : Icons.hearing_disabled_rounded,
                  ),
                  title: Text(
                    _call.deafened ? 'Undeafen' : 'Deafen (hear nobody)',
                  ),
                  onTap: () => run(_call.toggleDeafen),
                ),
                ListTile(
                  leading: const Icon(Icons.people_alt_rounded),
                  title: const Text('Participants'),
                  onTap: () => run(_participants),
                ),
                // In a one-to-one call too: the call then becomes a group call.
                ListTile(
                  leading: const Icon(Icons.person_add_alt_1_rounded),
                  title: const Text('Add people'),
                  onTap: () => run(_addPeople),
                ),
                ListTile(
                  leading: const Icon(Icons.chat_bubble_outline_rounded),
                  title: const Text('Messages'),
                  onTap: () => run(_openChat),
                ),
                if (_call.isGroup)
                  ListTile(
                    leading: Icon(
                      _speakerLayout
                          ? Icons.grid_view_rounded
                          : Icons.person_pin_rounded,
                    ),
                    title: Text(
                      _speakerLayout ? 'Grid layout' : 'Speaker layout',
                    ),
                    onTap: () => run(
                      () => setState(() {
                        _speakerLayout = !_speakerLayout;
                        if (!_speakerLayout) _pinned = null;
                      }),
                    ),
                  ),
                if (hasLink)
                  ListTile(
                    leading: const Icon(Icons.link_rounded),
                    title: const Text('Share invite link'),
                    onTap: () => run(_shareInvite),
                  ),
              ],
            ),
          ),
        );
      },
    );
  }

  // ── Layout ────────────────────────────────────────────────────────────────

  CallPeer? get _sharer => _call.peers.values
      .where((p) => p.screenOn && p.screenStream != null)
      .firstOrNull;

  @override
  Widget build(BuildContext context) {
    return TickerMode(
      enabled: !MediaQuery.disableAnimationsOf(context),
      // Picture-in-picture shrinks the window to a thumbnail: switch on the
      // size. The plugin's PiPSwitcher asked the phone 100 times a second
      // (a 10 ms timer that ran on after the call, for the life of the
      // app) — a warm phone and a drained battery.
      child: MediaQuery.sizeOf(context).shortestSide < 240
          ? _pipView()
          : _fullView(),
    );
  }

  /// Picture-in-picture: the speaker (or shared screen) and nothing else.
  Widget _pipView() {
    final sharer = _sharer;
    final focus = _focusPeer();
    Widget body;
    if (sharer != null) {
      body = RTCVideoView(
        sharer.screenRenderer,
        objectFit: RTCVideoViewObjectFit.RTCVideoViewObjectFitContain,
      );
    } else if (focus != null && focus.cameraOn && focus.stream != null) {
      body = RTCVideoView(
        focus.renderer,
        objectFit: RTCVideoViewObjectFit.RTCVideoViewObjectFitCover,
      );
    } else {
      body = Center(
        child: _SpeakingRing(
          talking: focus?.talking ?? false,
          child: ChatAvatar(
            name: focus?.name.isNotEmpty == true ? focus!.name : _call.name,
            size: 72,
          ),
        ),
      );
    }
    return Scaffold(
      backgroundColor: const Color(0xFF101B2C),
      body: Stack(
        fit: StackFit.expand,
        children: [
          body,
          Positioned(left: 6, bottom: 6, child: _label(_status)),
          if (_call.recordingBy != null)
            const Positioned(right: 6, top: 6, child: _RecBadge(compact: true)),
        ],
      ),
    );
  }

  /// The person to show big: pinned, else whoever speaks, else the first.
  CallPeer? _focusPeer() {
    final peers = _call.peers.values.toList();
    if (peers.isEmpty) return null;
    return peers.where((p) => p.sessionId == _pinned).firstOrNull ??
        peers.where((p) => p.talking).firstOrNull ??
        peers.first;
  }

  Widget _fullView() {
    final ended = _call.phase == CallPhase.ended;
    final sharer = _sharer;
    final oneToOne = !_call.isGroup;
    final remote = _call.peers.values
        .where((p) => p.cameraOn && p.stream != null)
        .toList();
    final fullRemote = oneToOne && sharer == null && remote.isNotEmpty;

    return PopScope(
      canPop: _call.phase == CallPhase.idle || ended,
      child: Scaffold(
        backgroundColor: const Color(0xFF101B2C),
        body: Stack(
          fit: StackFit.expand,
          children: [
            if (fullRemote)
              RTCVideoView(
                remote.first.renderer,
                objectFit: RTCVideoViewObjectFit.RTCVideoViewObjectFitCover,
              )
            else
              Container(
                decoration: const BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topLeft,
                    end: Alignment.bottomRight,
                    colors: [
                      Color(0xFF233D54),
                      Color(0xFF101B2C),
                      Color(0xFF17263C),
                    ],
                  ),
                ),
              ),
            // Over a bright picture the white name, timer and button labels
            // disappeared: shade the top and bottom of the video.
            if (fullRemote)
              const IgnorePointer(
                child: DecoratedBox(
                  decoration: BoxDecoration(
                    gradient: LinearGradient(
                      begin: Alignment.topCenter,
                      end: Alignment.bottomCenter,
                      colors: [
                        Color(0x99000000),
                        Color(0x00000000),
                        Color(0x00000000),
                        Color(0xB3000000),
                      ],
                      stops: [0, 0.22, 0.68, 1],
                    ),
                  ),
                ),
              ),
            SafeArea(
              child: Column(
                children: [
                  Padding(
                    padding: const EdgeInsets.fromLTRB(20, 12, 12, 4),
                    child: Row(
                      children: [
                        const Icon(
                          Icons.graphic_eq_rounded,
                          color: Color(0xFF79DECB),
                          size: 20,
                        ),
                        const SizedBox(width: 8),
                        Text(
                          _call.isGroup ? 'KORMI MEETING' : 'KORMI CALL',
                          style: const TextStyle(
                            color: Colors.white70,
                            fontSize: 11,
                            letterSpacing: 2,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        const Spacer(),
                        IconButton(
                          tooltip: 'Participants',
                          onPressed: _participants,
                          icon: const Icon(
                            Icons.people_outline_rounded,
                            color: Colors.white,
                          ),
                        ),
                      ],
                    ),
                  ),
                  _header(
                    showAvatar:
                        oneToOne &&
                        !fullRemote &&
                        sharer == null &&
                        MediaQuery.sizeOf(context).height >= 450,
                  ),
                  if (_call.reconnecting) _reconnectingBanner(),
                  if (_call.screenSharing) _sharingBanner(),
                  Expanded(
                    child: sharer != null
                        ? _screenLayout(sharer)
                        : _call.isGroup
                        ? (_speakerLayout ? _speakerView() : _grid())
                        : const SizedBox.shrink(),
                  ),
                  if (!ended) _controls(),
                  const SizedBox(height: 24),
                ],
              ),
            ),
            if (oneToOne &&
                sharer == null &&
                _call.cameraOn &&
                _call.localStream != null)
              Positioned(
                right: 16,
                bottom: 150,
                width: 110,
                height: 160,
                child: _selfPreview(),
              ),
          ],
        ),
      ),
    );
  }

  Widget _header({required bool showAvatar}) {
    final ended = _call.phase == CallPhase.ended;
    const shadow = [Shadow(blurRadius: 6, color: Colors.black54)];
    final other = _call.peers.values.firstOrNull;
    return Column(
      children: [
        if (_call.recordingBy != null)
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: _RecBadge(by: _call.recordingBy!),
          ),
        if (showAvatar) ...[
          SizedBox(height: MediaQuery.sizeOf(context).height < 700 ? 8 : 40),
          _SpeakingRing(
            talking: other?.talking ?? false,
            child: ChatAvatar(
              name: _call.name,
              path: _call.avatar,
              size: MediaQuery.sizeOf(context).height < 700 ? 72 : 120,
              group: _call.isGroup,
            ),
          ),
          const SizedBox(height: 22),
        ],
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 24),
          child: Text(
            _call.name,
            textAlign: TextAlign.center,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
              color: Colors.white,
              fontSize: 28,
              letterSpacing: -0.7,
              fontWeight: FontWeight.w700,
              shadows: shadow,
            ),
          ),
        ),
        const SizedBox(height: 6),
        Text(
          _status,
          textAlign: TextAlign.center,
          style: TextStyle(
            color: ended || _call.reconnecting
                ? Colors.redAccent.shade100
                : Colors.white70,
            fontSize: 15,
            shadows: shadow,
          ),
        ),
        if (_call.phase == CallPhase.connected && !_call.reconnecting)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: _SignalBars(quality: _call.quality),
          ),
        if (!_call.isGroup &&
            other != null &&
            (other.muted || other.handRaised))
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                if (other.handRaised)
                  const Text('✋ ', style: TextStyle(fontSize: 16)),
                if (other.muted) ...[
                  const Icon(
                    Icons.mic_off_rounded,
                    color: Colors.white70,
                    size: 16,
                  ),
                  const SizedBox(width: 4),
                  const Text('Muted', style: TextStyle(color: Colors.white70)),
                ],
              ],
            ),
          ),
        const SizedBox(height: 12),
      ],
    );
  }

  Widget _reconnectingBanner() => Container(
    margin: const EdgeInsets.fromLTRB(16, 0, 16, 10),
    padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
    decoration: BoxDecoration(
      color: const Color(0xFFB45309),
      borderRadius: BorderRadius.circular(12),
    ),
    child: Row(
      children: [
        const SizedBox(
          width: 16,
          height: 16,
          child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: Text(
            _call.selfOffline || _call.isGroup
                ? 'No connection. Rejoining the call when the network is back…'
                : "${_call.name}'s connection dropped. Waiting for them…",
            style: const TextStyle(color: Colors.white),
          ),
        ),
      ],
    ),
  );

  Widget _sharingBanner() => Container(
    margin: const EdgeInsets.fromLTRB(16, 0, 16, 10),
    padding: const EdgeInsets.fromLTRB(14, 6, 6, 6),
    decoration: BoxDecoration(
      color: const Color(0xFF2563EB),
      borderRadius: BorderRadius.circular(12),
    ),
    child: Row(
      children: [
        const Icon(Icons.screen_share_rounded, color: Colors.white, size: 18),
        const SizedBox(width: 8),
        const Expanded(
          child: Text(
            'You are sharing your screen',
            style: TextStyle(color: Colors.white),
          ),
        ),
        TextButton(
          onPressed: _call.toggleScreenShare,
          child: const Text(
            'Stop',
            style: TextStyle(color: Colors.white, fontWeight: FontWeight.w700),
          ),
        ),
      ],
    ),
  );

  /// Someone's shared screen, big, with everyone in a strip below.
  Widget _screenLayout(CallPeer sharer) {
    return Column(
      children: [
        Expanded(
          child: Container(
            margin: const EdgeInsets.symmetric(horizontal: 12),
            decoration: BoxDecoration(
              color: Colors.black,
              borderRadius: BorderRadius.circular(12),
            ),
            clipBehavior: Clip.antiAlias,
            child: Stack(
              children: [
                Positioned.fill(
                  child: InteractiveViewer(
                    maxScale: 4,
                    child: RTCVideoView(
                      sharer.screenRenderer,
                      objectFit:
                          RTCVideoViewObjectFit.RTCVideoViewObjectFitContain,
                    ),
                  ),
                ),
                Positioned(
                  left: 8,
                  top: 8,
                  child: _label(
                    '${sharer.name.isEmpty ? 'Someone' : sharer.name} is sharing their screen',
                  ),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 10),
        _strip(_tiles()),
        const SizedBox(height: 12),
      ],
    );
  }

  Widget _strip(List<_Tile> tiles) => SizedBox(
    height: 110,
    child: ListView(
      scrollDirection: Axis.horizontal,
      padding: const EdgeInsets.symmetric(horizontal: 12),
      children: [
        for (final t in tiles)
          Padding(
            padding: const EdgeInsets.only(right: 8),
            child: SizedBox(width: 90, child: _tile(t, compact: true)),
          ),
      ],
    ),
  );

  /// One person large (pinned, else whoever is speaking), the rest below.
  Widget _speakerView() {
    final tiles = _tiles();
    final focusId = _focusPeer()?.sessionId;
    final main =
        tiles.where((t) => t.sessionId == focusId).firstOrNull ?? tiles.first;
    return Column(
      children: [
        Expanded(
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12),
            child: _tile(main),
          ),
        ),
        const SizedBox(height: 10),
        _strip(tiles.where((t) => t != main).toList()),
        const SizedBox(height: 12),
      ],
    );
  }

  /// Everyone in the call, two per row (one column when only two people).
  Widget _grid() {
    final tiles = _tiles();
    return LayoutBuilder(
      builder: (context, box) {
        final columns = box.maxWidth >= 900
            ? 4
            : box.maxWidth >= 600
            ? 3
            : tiles.length <= 2
            ? 1
            : 2;
        final rows = (tiles.length / columns).ceil().clamp(1, 99);
        final height = ((box.maxHeight - 8 * (rows - 1)) / rows).clamp(
          120.0,
          420.0,
        );
        final width = (box.maxWidth - 24 - 8 * (columns - 1)) / columns;
        return SingleChildScrollView(
          padding: const EdgeInsets.symmetric(horizontal: 12),
          child: Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final t in tiles)
                SizedBox(width: width, height: height, child: _tile(t)),
            ],
          ),
        );
      },
    );
  }

  /// One tile per person: the others (from the server's list, connected or
  /// not yet), then you.
  List<_Tile> _tiles() {
    final tiles = <_Tile>[];
    for (final m in _call.others) {
      final peer = _call.peers[m.sessionId];
      final video = peer != null && peer.cameraOn && peer.stream != null;
      tiles.add(
        _Tile(
          sessionId: m.sessionId,
          name: m.name,
          video: video
              ? RTCVideoView(
                  peer.renderer,
                  objectFit: RTCVideoViewObjectFit.RTCVideoViewObjectFitCover,
                )
              : null,
          muted: peer?.muted ?? m.muted,
          talking: peer?.talking ?? false,
          hand: peer?.handRaised ?? false,
          connecting: peer == null,
          // Their link dropped (their network, usually): say so on their tile
          // rather than showing a frozen picture.
          reconnecting:
              peer != null &&
              (peer.iceState ==
                      RTCIceConnectionState.RTCIceConnectionStateDisconnected ||
                  peer.iceState ==
                      RTCIceConnectionState.RTCIceConnectionStateFailed),
        ),
      );
    }
    tiles.add(
      _Tile(
        sessionId: _call.mySessionId,
        name: 'You',
        avatarName: _myName,
        video: _call.cameraOn && _call.localStream != null
            ? RTCVideoView(
                _call.localRenderer,
                mirror: _call.frontCamera,
                objectFit: RTCVideoViewObjectFit.RTCVideoViewObjectFitCover,
              )
            : null,
        muted: _call.muted,
        talking: _call.selfTalking,
        hand: _call.handRaised,
        connecting: false,
        self: true,
      ),
    );
    return tiles;
  }

  Widget _tile(_Tile t, {bool compact = false}) {
    return GestureDetector(
      onTap: t.self || !_call.isGroup
          ? null
          : () => setState(() {
              _pinned = _pinned == t.sessionId ? null : t.sessionId;
              if (_pinned != null) _speakerLayout = true;
            }),
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 180),
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(16),
          border: Border.all(
            color: t.talking ? const Color(0xFF22C55E) : Colors.transparent,
            width: compact ? 2.5 : 3.5,
          ),
          boxShadow: t.talking
              ? [
                  BoxShadow(
                    color: const Color(0xFF22C55E).withValues(alpha: 0.45),
                    blurRadius: 14,
                    spreadRadius: 1,
                  ),
                ]
              : const [],
        ),
        child: ClipRRect(
          borderRadius: BorderRadius.circular(13),
          child: Container(
            color: const Color(0xFF1D3047),
            child: Stack(
              fit: StackFit.expand,
              children: [
                t.video ??
                    Center(
                      child: _SpeakingRing(
                        talking: t.talking,
                        child: ChatAvatar(
                          name: t.avatarName ?? t.name,
                          size: compact ? 40 : 64,
                        ),
                      ),
                    ),
                Positioned(
                  left: 6,
                  bottom: 6,
                  right: 6,
                  child: Row(
                    children: [
                      Flexible(
                        child: _label(
                          t.connecting
                              ? '${t.name} · connecting…'
                              : t.reconnecting
                              ? '${t.name} · reconnecting…'
                              : t.name,
                        ),
                      ),
                      const SizedBox(width: 4),
                      _MicBadge(muted: t.muted, talking: t.talking),
                    ],
                  ),
                ),
                if (t.hand)
                  const Positioned(
                    left: 6,
                    top: 6,
                    child: Text('✋', style: TextStyle(fontSize: 22)),
                  ),
                if (t.self && _call.cameraOn && !compact)
                  Positioned(
                    right: 4,
                    top: 4,
                    child: IconButton.filledTonal(
                      visualDensity: VisualDensity.compact,
                      tooltip: 'Flip camera',
                      icon: const Icon(Icons.cameraswitch_rounded, size: 18),
                      onPressed: _call.switchCamera,
                    ),
                  ),
                if (_pinned != null && t.sessionId == _pinned && !compact)
                  const Positioned(
                    right: 8,
                    top: 8,
                    child: Icon(
                      Icons.push_pin_rounded,
                      color: Colors.white70,
                      size: 18,
                    ),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _label(String text) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
    decoration: BoxDecoration(
      color: Colors.black54,
      borderRadius: BorderRadius.circular(8),
    ),
    child: Text(
      text,
      maxLines: 1,
      overflow: TextOverflow.ellipsis,
      style: const TextStyle(color: Colors.white, fontSize: 12),
    ),
  );

  Widget _selfPreview() => AnimatedContainer(
    duration: const Duration(milliseconds: 180),
    decoration: BoxDecoration(
      borderRadius: BorderRadius.circular(16),
      border: Border.all(
        color: _call.selfTalking ? const Color(0xFF22C55E) : Colors.transparent,
        width: 3,
      ),
    ),
    child: ClipRRect(
      borderRadius: BorderRadius.circular(13),
      child: Stack(
        fit: StackFit.expand,
        children: [
          RTCVideoView(
            _call.localRenderer,
            mirror: _call.frontCamera,
            objectFit: RTCVideoViewObjectFit.RTCVideoViewObjectFitCover,
          ),
          Positioned(
            right: 4,
            bottom: 4,
            child: IconButton.filledTonal(
              visualDensity: VisualDensity.compact,
              tooltip: 'Flip camera',
              icon: const Icon(Icons.cameraswitch_rounded, size: 18),
              onPressed: _call.switchCamera,
            ),
          ),
        ],
      ),
    ),
  );

  Widget _controls() {
    return Container(
      margin: const EdgeInsets.fromLTRB(12, 12, 12, 0),
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 16),
      decoration: BoxDecoration(
        color: const Color(0xF018263A),
        borderRadius: BorderRadius.circular(28),
        border: Border.all(color: Colors.white.withValues(alpha: 0.10)),
      ),
      child: Wrap(
        alignment: WrapAlignment.center,
        spacing: 4,
        runSpacing: 14,
        children: [
          KormiCallAction(
            icon: _call.deafened
                ? Icons.hearing_disabled_rounded
                : (_call.speakerOn
                      ? Icons.volume_up_rounded
                      : Icons.volume_down_rounded),
            label: _call.deafened ? 'Deafened' : 'Audio',
            active: _call.speakerOn,
            onTap: _pickOutput,
          ),
          KormiCallAction(
            icon: _call.cameraOn
                ? Icons.videocam_rounded
                : Icons.videocam_off_rounded,
            label: _call.cameraOn ? 'Camera off' : 'Video',
            active: _call.cameraOn,
            onTap: _call.toggleCamera,
          ),
          KormiCallAction(
            icon: _call.muted ? Icons.mic_off_rounded : Icons.mic_rounded,
            label: _call.muted ? 'Unmute' : 'Mute',
            active: _call.muted,
            pulse: _call.selfTalking && !_call.muted,
            onTap: _call.toggleMute,
          ),
          KormiCallAction(
            icon: Icons.more_horiz_rounded,
            label: _call.handRaised ? 'More ✋' : 'More',
            active: _call.screenSharing || _call.handRaised || _call.deafened,
            onTap: _more,
          ),
          KormiCallAction(
            icon: Icons.call_end_rounded,
            label: _call.isGroup ? 'Leave' : 'End call',
            color: const Color(0xFFEF4444),
            onTap: _call.hangUp,
          ),
        ],
      ),
    );
  }
}

class _Tile {
  const _Tile({
    required this.sessionId,
    required this.name,
    required this.video,
    required this.muted,
    required this.talking,
    required this.hand,
    required this.connecting,
    this.reconnecting = false,
    this.avatarName,
    this.self = false,
  });

  final int? sessionId;
  final String name;
  final String? avatarName;
  final Widget? video;
  final bool muted;
  final bool talking;
  final bool hand;
  final bool connecting;
  final bool reconnecting;
  final bool self;
}

/// A ring around an avatar that breathes while the person speaks.
class _SpeakingRing extends StatefulWidget {
  const _SpeakingRing({required this.talking, required this.child});
  final bool talking;
  final Widget child;

  @override
  State<_SpeakingRing> createState() => _SpeakingRingState();
}

class _SpeakingRingState extends State<_SpeakingRing>
    with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 900),
  );

  @override
  void initState() {
    super.initState();
    if (widget.talking) _c.repeat(reverse: true);
  }

  @override
  void didUpdateWidget(covariant _SpeakingRing old) {
    super.didUpdateWidget(old);
    if (widget.talking && !_c.isAnimating) {
      _c.repeat(reverse: true);
    } else if (!widget.talking && _c.isAnimating) {
      _c.animateTo(0, duration: const Duration(milliseconds: 200));
    }
  }

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (MediaQuery.disableAnimationsOf(context)) return widget.child;
    return AnimatedBuilder(
      animation: _c,
      builder: (context, child) {
        final v = _c.value;
        return Container(
          padding: EdgeInsets.all(3 + 5 * v),
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: const Color(
              0xFF22C55E,
            ).withValues(alpha: widget.talking ? 0.18 + 0.22 * v : 0),
            border: Border.all(
              color: widget.talking
                  ? const Color(0xFF22C55E)
                  : Colors.transparent,
              width: 2.5,
            ),
          ),
          child: child,
        );
      },
      child: widget.child,
    );
  }
}

/// The small mic on a tile: red when muted, green and animated when speaking.
class _MicBadge extends StatelessWidget {
  const _MicBadge({required this.muted, required this.talking});
  final bool muted;
  final bool talking;

  @override
  Widget build(BuildContext context) {
    final bg = muted
        ? const Color(0xCCDC2626)
        : (talking ? const Color(0xFF22C55E) : Colors.black54);
    return AnimatedScale(
      scale: talking ? 1.18 : 1,
      duration: const Duration(milliseconds: 160),
      child: CircleAvatar(
        radius: 11,
        backgroundColor: bg,
        child: talking && !muted
            ? const _Bars()
            : Icon(
                muted ? Icons.mic_off_rounded : Icons.mic_rounded,
                color: Colors.white,
                size: 13,
              ),
      ),
    );
  }
}

/// Three bouncing bars: "this person is speaking".
class _Bars extends StatefulWidget {
  const _Bars();

  @override
  State<_Bars> createState() => _BarsState();
}

class _BarsState extends State<_Bars> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 600),
  )..repeat();

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AnimatedBuilder(
    animation: _c,
    builder: (context, _) => Row(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.end,
      children: [
        for (var i = 0; i < 3; i++)
          Container(
            margin: const EdgeInsets.symmetric(horizontal: 0.8),
            width: 2.6,
            height: 4 + 7 * (0.5 + 0.5 * _wave(_c.value + i * 0.3)),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(2),
            ),
          ),
      ],
    ),
  );

  double _wave(double t) {
    final x = (t % 1.0) * 2 - 1; // -1..1
    return 1 - 2 * x.abs(); // triangle wave -1..1
  }
}

class _RecBadge extends StatelessWidget {
  const _RecBadge({this.by = '', this.compact = false});
  final String by;
  final bool compact;

  @override
  Widget build(BuildContext context) => Container(
    padding: EdgeInsets.symmetric(
      horizontal: compact ? 6 : 10,
      vertical: compact ? 2 : 4,
    ),
    decoration: BoxDecoration(
      color: const Color(0xFFDC2626),
      borderRadius: BorderRadius.circular(999),
    ),
    child: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        const _Blink(
          child: CircleAvatar(radius: 4, backgroundColor: Colors.white),
        ),
        const SizedBox(width: 6),
        Text(
          compact || by.isEmpty ? 'REC' : 'REC · $by is recording',
          style: const TextStyle(
            color: Colors.white,
            fontWeight: FontWeight.w700,
            fontSize: 12,
          ),
        ),
      ],
    ),
  );
}

class _Blink extends StatefulWidget {
  const _Blink({required this.child});
  final Widget child;

  @override
  State<_Blink> createState() => _BlinkState();
}

class _BlinkState extends State<_Blink> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 700),
  )..repeat(reverse: true);

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => MediaQuery.disableAnimationsOf(context)
      ? widget.child
      : FadeTransition(
          opacity: Tween(begin: 0.25, end: 1.0).animate(_c),
          child: widget.child,
        );
}

/// Connection quality: three bars, plus a word when it is not good.
class _SignalBars extends StatelessWidget {
  const _SignalBars({required this.quality});

  final CallQuality quality;

  @override
  Widget build(BuildContext context) {
    final lit = switch (quality) {
      CallQuality.good => 3,
      CallQuality.fair => 2,
      CallQuality.poor => 1,
    };
    final color = switch (quality) {
      CallQuality.good => const Color(0xFF4ADE80),
      CallQuality.fair => const Color(0xFFFACC15),
      CallQuality.poor => const Color(0xFFF87171),
    };
    return Semantics(
      excludeSemantics: true,
      label: switch (quality) {
        CallQuality.good => 'Good connection',
        CallQuality.fair => 'Fair connection',
        CallQuality.poor => 'Weak connection',
      },
      child: Row(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          for (var i = 0; i < 3; i++)
            Container(
              width: 4,
              height: 6.0 + i * 4,
              margin: const EdgeInsets.symmetric(horizontal: 1.5),
              decoration: BoxDecoration(
                color: i < lit ? color : Colors.white24,
                borderRadius: BorderRadius.circular(1.5),
              ),
            ),
          if (quality != CallQuality.good) ...[
            const SizedBox(width: 6),
            Text(
              quality == CallQuality.poor
                  ? 'Weak connection'
                  : 'Fair connection',
              style: TextStyle(
                color: color,
                fontSize: 12,
                fontWeight: FontWeight.w600,
              ),
            ),
          ],
        ],
      ),
    );
  }
}
