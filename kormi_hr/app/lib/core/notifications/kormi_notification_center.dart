import 'package:material_ui/material_ui.dart';

import '../../features/notifications/notifications_page.dart';
import '../const/keys/global_keys.dart';

/// What the rest of the app needs to know about notifications: how many are
/// unread (for the bell) and how to get to the list.
///
/// The count is filled in by the notification host every time it polls the
/// feed, and by the notifications page as things are read, so the badge and
/// the list never disagree for long.
class KormiNotificationCenter {
  KormiNotificationCenter._();

  static final ValueNotifier<int> unread = ValueNotifier<int>(0);

  /// True while a home shell (manager or employee) is on screen. Pop-ups
  /// wait for it: shown earlier, over the splash or the login screen, a
  /// dialog is swept away when that screen hands over to home, and the
  /// person never sees it.
  static final ValueNotifier<bool> homeReady = ValueNotifier<bool>(false);

  static bool _open = false;

  /// True while the notifications page is on screen; pop-ups hold back.
  static bool get isOpen => _open;

  /// Show the notifications page, unless it is already the one on screen —
  /// tapping three notifications in the tray must not stack three copies.
  static Future<void> openPage() async {
    final navigator = navigatorKey.currentState;
    if (navigator == null || _open) return;
    _open = true;
    try {
      await navigator.push(
        MaterialPageRoute(builder: (_) => const NotificationsPage()),
      );
    } finally {
      _open = false;
    }
  }
}

/// The bell in the app bar, with the unread count on it.
class KormiNotificationBell extends StatelessWidget {
  const KormiNotificationBell({super.key});

  @override
  Widget build(BuildContext context) {
    return ValueListenableBuilder<int>(
      valueListenable: KormiNotificationCenter.unread,
      builder: (context, count, _) {
        final label = count > 99 ? '99+' : '$count';
        return IconButton(
          tooltip: count == 0 ? 'Notifications' : '$count unread notifications',
          onPressed: KormiNotificationCenter.openPage,
          icon: Badge(
            isLabelVisible: count > 0,
            label: Text(label),
            child: const Icon(Icons.notifications_none_rounded),
          ),
        );
      },
    );
  }
}
