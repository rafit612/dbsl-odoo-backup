import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';
import 'package:kormi_hr/features/manager/manager_dashboard/provider/manager_dashboard_provider.dart';
import 'package:provider/provider.dart';

class ManagerBottomNavbarProvider extends ChangeNotifier {
  int index = 0;

  screenIndex(int clickedIndex) {
    index = clickedIndex;
    notifyListeners();
  }

  Future<void> refreshAll(BuildContext context) async {
    await Future.wait([
      context.read<ManagerDashboardProvider>().refreshDashboard(),
    ]);
  }

  void clearOnLogout() {
    index = 0;
  }
}
