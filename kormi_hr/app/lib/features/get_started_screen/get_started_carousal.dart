import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../../core/design/kormi_brand.dart';
import '../../core/design/kormi_tokens.dart';
import '../login/pages/account_access_screen.dart';

class GetStartedScreen extends StatelessWidget {
  const GetStartedScreen({super.key});

  Future<void> _continue(BuildContext context) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool('hasSeenGetStarted', true);
    if (context.mounted)
      Navigator.pushReplacementNamed(context, '/server_setup');
  }

  @override
  Widget build(BuildContext context) {
    final wide = MediaQuery.sizeOf(context).width >= 850;

    final actions = Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        SizedBox(
          width: double.infinity,
          child: FilledButton.icon(
            onPressed: () => _continue(context),
            label: const Text('Connect your workplace'),
            icon: const Icon(Icons.arrow_forward_rounded, size: 20),
            iconAlignment: IconAlignment.end,
          ),
        ),
        const SizedBox(height: 4),
        TextButton(
          onPressed: () => Navigator.push(
            context,
            MaterialPageRoute(builder: (_) => const AccountAccessScreen()),
          ),
          child: const Text('Have an invitation? Activate your account'),
        ),
      ],
    );

    // The banner's ink gradient with its green lift and red glow — the same
    // surface as the dashboard hero and the sign-in band, so the first screen
    // a new user sees already looks like the rest of the app.
    final hero = DecoratedBox(
      position: DecorationPosition.foreground,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(32),
        gradient: KormiGradient.heroLift,
      ),
      child: DecoratedBox(
        position: DecorationPosition.foreground,
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(32),
          gradient: KormiGradient.heroGlow,
        ),
        child: Container(
          clipBehavior: Clip.antiAlias,
          decoration: BoxDecoration(
            gradient: KormiGradient.hero,
            borderRadius: BorderRadius.circular(32),
          ),
          padding: const EdgeInsets.all(28),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // The orbit already carries the K mark at its centre; the wordmark
              // shows the name only, so the logo appears once.
              const KormiWordmark(onDark: true, showMark: false),
              Center(child: KormiOrbit(size: wide ? 280 : 180)),
              const Text(
                'A little more balance.\nA better workday.',
                style: TextStyle(
                  color: Colors.white,
                  fontSize: 30,
                  fontWeight: FontWeight.w700,
                  height: 1.2,
                  letterSpacing: -.9,
                ),
              ),
              const SizedBox(height: 12),
              const Text(
                'Your people. Your time. One place.',
                style: TextStyle(color: KormiColors.borderStrong, fontSize: 14),
              ),
            ],
          ),
        ),
      ),
    );

    final content = Padding(
      padding: EdgeInsets.all(wide ? 40 : 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const SizedBox(height: 12),
          Text(
            'Welcome to kormiDotHRM',
            style: Theme.of(context).textTheme.headlineMedium,
          ),
          const SizedBox(height: 12),
          Text(
            'Stay connected to your workplace, wherever your day takes you.',
            style: Theme.of(context).textTheme.bodyLarge?.copyWith(
              color: Theme.of(context).colorScheme.onSurfaceVariant,
            ),
          ),
          const SizedBox(height: 24),
          const _Feature(
            icon: Icons.schedule_rounded,
            title: 'Make time count',
            body: 'Check attendance and follow your workday.',
          ),
          const _Feature(
            icon: Icons.event_available_rounded,
            title: 'Plan your time away',
            body: 'Request leave and keep track of approvals.',
          ),
          const _Feature(
            icon: Icons.people_alt_outlined,
            title: 'Bring your team closer',
            body: 'People and HR information, together.',
          ),
          if (wide) ...[const SizedBox(height: 24), actions],
          const SizedBox(height: 16),
          Center(
            child: Text(
              'DOT BD SOLUTIONS LIMITED',
              style: Theme.of(
                context,
              ).textTheme.bodySmall?.copyWith(fontSize: 10, letterSpacing: 1.8),
            ),
          ),
        ],
      ),
    );

    return Scaffold(
      body: SafeArea(
        child: SingleChildScrollView(
          padding: EdgeInsets.all(wide ? 40 : 20),
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 1120),
              child: wide
                  ? Row(
                      children: [
                        Expanded(child: hero),
                        Expanded(child: content),
                      ],
                    )
                  : Column(children: [hero, content]),
            ),
          ),
        ),
      ),
      // On a phone the story scrolls but the next step does not: the primary
      // action stays in the thumb zone instead of sitting below the fold.
      bottomNavigationBar: wide
          ? null
          : SafeArea(
              minimum: const EdgeInsets.fromLTRB(20, 8, 20, 12),
              child: actions,
            ),
    );
  }
}

class _Feature extends StatelessWidget {
  const _Feature({required this.icon, required this.title, required this.body});
  final IconData icon;
  final String title, body;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 9),
    child: Row(
      children: [
        Container(
          padding: const EdgeInsets.all(11),
          decoration: BoxDecoration(
            color: Theme.of(context).colorScheme.secondaryContainer,
            borderRadius: BorderRadius.circular(14),
          ),
          child: Icon(
            icon,
            size: 21,
            color: Theme.of(context).colorScheme.onSecondaryContainer,
          ),
        ),
        const SizedBox(width: 14),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title, style: Theme.of(context).textTheme.titleMedium),
              const SizedBox(height: 3),
              Text(body, style: Theme.of(context).textTheme.bodySmall),
            ],
          ),
        ),
      ],
    ),
  );
}
