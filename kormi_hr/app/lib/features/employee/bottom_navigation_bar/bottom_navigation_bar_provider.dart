import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';
import 'package:kormi_hr/features/employee/dashboard/provider/dashboard_provider.dart';
import 'package:provider/provider.dart';

class BottomNavProvider extends ChangeNotifier {
  int index = 0;

  screenIndex(int clickedIndex) {
    index = clickedIndex;
    notifyListeners();
  }

  Future<void> refreshAll(BuildContext context) async {
    await Future.wait([context.read<DashboardProvider>().refreshDashboard()]);
  }

  void clearOnLogout() {
    index = 0;
  }
}
