import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../services/connectivity_service.dart';
import '../services/offline_cache.dart';
import 'kormi_tokens.dart';

/// App-wide strip above every screen: red "No internet" while the Odoo server
/// cannot be reached (saying how old the shown data is, when saved copies are
/// in use), then green "Back online" for a moment, then gone.
///
/// Mounted once in `MaterialApp.builder`, so no screen has to remember it.
class KormiConnectionBanner extends StatefulWidget {
  const KormiConnectionBanner({super.key, required this.child});

  final Widget child;

  @override
  State<KormiConnectionBanner> createState() => _KormiConnectionBannerState();
}

enum _Mode { hidden, offline, restored }

class _KormiConnectionBannerState extends State<KormiConnectionBanner> {
  static const _restoredFor = Duration(milliseconds: 2500);

  _Mode _mode = _Mode.hidden;
  Timer? _hideTimer;
  final _service = ConnectivityService.instance;

  @override
  void initState() {
    super.initState();
    _service.online.addListener(_onlineChanged);
    OfflineCache.servedFrom.addListener(_refresh);
    if (!_service.online.value) _mode = _Mode.offline;
  }

  void _onlineChanged() {
    _hideTimer?.cancel();
    if (!_service.online.value) {
      setState(() => _mode = _Mode.offline);
      return;
    }
    if (_mode == _Mode.hidden) return;
    OfflineCache.markLive();
    setState(() => _mode = _Mode.restored);
    _hideTimer = Timer(_restoredFor, () {
      if (mounted) setState(() => _mode = _Mode.hidden);
    });
  }

  void _refresh() {
    if (mounted) setState(() {});
  }

  @override
  void dispose() {
    _hideTimer?.cancel();
    _service.online.removeListener(_onlineChanged);
    OfflineCache.servedFrom.removeListener(_refresh);
    super.dispose();
  }

  static String _age(DateTime at) {
    final minutes = DateTime.now().difference(at).inMinutes;
    if (minutes < 1) return 'just now';
    if (minutes < 60) return '$minutes min ago';
    final hours = minutes ~/ 60;
    if (hours < 24) return '$hours h ago';
    final days = hours ~/ 24;
    return days == 1 ? '1 day ago' : '$days days ago';
  }

  @override
  Widget build(BuildContext context) {
    final showing = _mode != _Mode.hidden;
    final offline = _mode == _Mode.offline;
    final savedAt = OfflineCache.servedFrom.value;
    final message = offline
        ? (savedAt == null
              ? 'No internet connection'
              : 'No internet · showing data saved ${_age(savedAt)}')
        : 'Back online';

    return Column(
      children: [
        AnimatedSize(
          duration: const Duration(milliseconds: 250),
          curve: Curves.easeOut,
          child: !showing
              ? const SizedBox(width: double.infinity)
              : Semantics(
                  liveRegion: true,
                  child: Material(
                    color: offline ? KormiColors.danger : KormiColors.success,
                    child: SafeArea(
                      bottom: false,
                      child: Padding(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 16,
                          vertical: 8,
                        ),
                        child: Row(
                          children: [
                            Icon(
                              offline
                                  ? Icons.wifi_off_rounded
                                  : Icons.wifi_rounded,
                              size: 18,
                              color: KormiColors.onBrand,
                            ),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Text(
                                message,
                                style: Theme.of(context).textTheme.labelLarge
                                    ?.copyWith(color: KormiColors.onBrand),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ),
        ),
        Expanded(
          // Always the same widget above the app's Navigator, only its
          // setting changes. Swapping `MediaQuery` in and out here rebuilt
          // the whole Navigator on every offline/online flip — the app
          // restarted from the splash screen and lost what was on screen.
          // The strip covers the status-bar inset while it shows, so the
          // screen below must not pad for it a second time.
          child: MediaQuery.removePadding(
            context: context,
            removeTop: showing,
            child: widget.child,
          ),
        ),
      ],
    );
  }
}
