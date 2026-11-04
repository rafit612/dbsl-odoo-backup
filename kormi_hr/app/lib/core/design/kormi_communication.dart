import 'package:material_ui/material_ui.dart';
import 'kormi_tokens.dart';

/// A quiet introduction shared by collaboration and account screens.
class KormiSectionIntro extends StatelessWidget {
  const KormiSectionIntro({
    super.key,
    required this.title,
    required this.subtitle,
    this.icon = Icons.forum_rounded,
  });
  final String title;
  final String subtitle;
  final IconData icon;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.all(20),
      margin: const EdgeInsets.only(bottom: 20),
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(24),
        border: Border.all(color: theme.colorScheme.outlineVariant),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: theme.colorScheme.primaryContainer,
              borderRadius: BorderRadius.circular(16),
            ),
            child: Icon(icon, color: theme.colorScheme.primary),
          ),
          const SizedBox(width: 16),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: theme.textTheme.titleLarge),
                const SizedBox(height: 6),
                Text(
                  subtitle,
                  style: theme.textTheme.bodyMedium?.copyWith(
                    color: theme.colorScheme.onSurfaceVariant,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// Call actions keep their labels, focus feedback and selection semantics.
class KormiCallAction extends StatelessWidget {
  const KormiCallAction({
    super.key,
    required this.icon,
    required this.label,
    required this.onTap,
    this.active = false,
    this.pulse = false,
    this.color,
  });
  final IconData icon;
  final String label;
  final VoidCallback onTap;
  final bool active;
  final bool pulse;
  final Color? color;

  @override
  Widget build(BuildContext context) {
    final fill = color ?? (active ? Colors.white : const Color(0xFF263449));
    final foreground = active && color == null
        ? const Color(0xFF142237)
        : Colors.white;
    final slot = ((MediaQuery.sizeOf(context).width - 60) / 5).clamp(
      48.0,
      64.0,
    );
    // The circle fits its slot (a 320 px phone gives 52 px, the circle was
    // 56 and overflowed).
    final circle = slot < 56 ? slot - 4 : 56.0;
    return Semantics(
      button: true,
      selected: active,
      label: label,
      child: Tooltip(
        message: label,
        // The caption is part of the button: a tap on "Mute" under the
        // circle did nothing.
        child: GestureDetector(
          behavior: HitTestBehavior.opaque,
          onTap: onTap,
          child: SizedBox(
            width: slot,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                AnimatedContainer(
                  duration: MediaQuery.disableAnimationsOf(context)
                      ? Duration.zero
                      : KormiMotion.fast,
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(22),
                    boxShadow: pulse
                        ? KormiShadow.glow(const Color(0xFF43D9AD))
                        : const [],
                  ),
                  child: Material(
                    color: fill,
                    borderRadius: BorderRadius.circular(22),
                    clipBehavior: Clip.antiAlias,
                    child: InkWell(
                      onTap: onTap,
                      child: SizedBox(
                        width: circle,
                        height: circle,
                        child: Icon(
                          icon,
                          color: foreground,
                          size: circle < 56 ? 22 : 25,
                        ),
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: 8),
                ExcludeSemantics(
                  child: Text(
                    label,
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      color: Color(0xFFD4DEEB),
                      fontSize: 12,
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
