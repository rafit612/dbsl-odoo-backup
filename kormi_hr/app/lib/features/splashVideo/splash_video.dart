import 'package:material_ui/material_ui.dart';
import 'package:kormi_hr/app/app_entry.dart';
import '../../core/design/kormi_brand.dart';

/// Gives Flutter one painted brand frame, then lets real session checks proceed.
class SplashScreen extends StatefulWidget {
  const SplashScreen({super.key});
  @override
  State<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState extends State<SplashScreen> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      Navigator.pushAndRemoveUntil(
        context,
        MaterialPageRoute(builder: (_) => const AppEntry()),
        (_) => false,
      );
    });
  }

  @override
  Widget build(BuildContext context) => const KormiLaunchCover();
}

class KormiLaunchCover extends StatelessWidget {
  const KormiLaunchCover({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: Column(
        children: [
          const Expanded(
            child: Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  KormiMark(size: 88),
                  SizedBox(height: 24),
                  KormiWordmark(size: 32, showMark: false),
                  SizedBox(height: 32),
                  SizedBox(
                    width: 32,
                    height: 3,
                    child: LinearProgressIndicator(),
                  ),
                ],
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(28),
            child: Text(
              'DOT BD SOLUTIONS LIMITED',
              style: Theme.of(
                context,
              ).textTheme.bodySmall?.copyWith(letterSpacing: 1.8, fontSize: 10),
            ),
          ),
        ],
      ),
    ),
  );
}
