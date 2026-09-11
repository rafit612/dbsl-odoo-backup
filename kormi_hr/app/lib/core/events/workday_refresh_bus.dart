import 'dart:async';

/// Fired after a check-in or check-out succeeds, so live working-time cards
/// reload at once instead of showing "Not checked in" until their next
/// 30-second poll.
class WorkdayRefreshBus {
  static final _controller = StreamController<void>.broadcast();

  static Stream<void> get stream => _controller.stream;

  static void notify() => _controller.add(null);
}
