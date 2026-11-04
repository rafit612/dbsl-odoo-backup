import 'package:material_ui/material_ui.dart';

import 'kormi_tokens.dart';
import 'kormi_type.dart';

/// Button hierarchy. Three levels, because a screen with four equally loud
/// buttons has no primary action.
enum KormiButtonKind {
  /// Filled brand. One per screen — the thing you came here to do.
  primary,

  /// Brand at 8% with brand text. Present but yielding.
  secondary,

  /// Text only. For "not now" next to a primary.
  quiet,

  /// Filled danger. Destructive and irreversible only.
  danger,
}

class KormiButton extends StatelessWidget {
  const KormiButton({
    super.key,
    required this.label,
    this.onPressed,
    this.kind = KormiButtonKind.primary,
    this.icon,
    this.busy = false,
    this.fullWidth = true,
  });

  final String label;
  final VoidCallback? onPressed;
  final KormiButtonKind kind;
  final IconData? icon;
  final bool busy;
  final bool fullWidth;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final enabled = onPressed != null && !busy;
    final content = busy
        ? const SizedBox.square(
            dimension: 20,
            child: CircularProgressIndicator(
              strokeWidth: 2,
              color: Colors.white,
            ),
          )
        : Row(
            mainAxisSize: MainAxisSize.min,
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              if (icon != null) ...[
                Icon(icon, size: 20),
                const SizedBox(width: 8),
              ],
              Flexible(child: Text(label, textAlign: TextAlign.center)),
            ],
          );
    final button = switch (kind) {
      KormiButtonKind.primary => FilledButton(
        onPressed: enabled ? onPressed : null,
        child: content,
      ),
      KormiButtonKind.danger => FilledButton(
        onPressed: enabled ? onPressed : null,
        style: FilledButton.styleFrom(
          backgroundColor: scheme.error,
          foregroundColor: scheme.onError,
        ),
        child: content,
      ),
      KormiButtonKind.secondary => OutlinedButton(
        onPressed: enabled ? onPressed : null,
        child: content,
      ),
      KormiButtonKind.quiet => TextButton(
        onPressed: enabled ? onPressed : null,
        child: content,
      ),
    };
    return SizedBox(width: fullWidth ? double.infinity : null, child: button);
  }
}

/// The standard container. Everything that is "a thing" sits in one of these,
/// so the eye can tell content from chrome without reading it.
class KormiCard extends StatelessWidget {
  const KormiCard({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(KormiSpace.lg),
    this.onTap,
    this.accent,
  });

  final Widget child;
  final EdgeInsets padding;
  final VoidCallback? onTap;

  /// Draws a 3px bar down the leading edge. For status at a glance in a list.
  final Color? accent;

  @override
  Widget build(BuildContext context) {
    // The accent bar has to match the card's height, which means either
    // CrossAxisAlignment.stretch or IntrinsicHeight. `stretch` alone is a trap:
    // inside a scroll view the incoming max height is infinite, stretch passes
    // that straight down as a tight constraint, and the card silently lays out
    // wrong instead of failing loudly. IntrinsicHeight gives the Row a real
    // height first, so stretch has something finite to match — and when there
    // is no accent bar there is nothing to match, so skip the Row entirely
    // rather than pay for an intrinsic pass on every card in a list.
    final body = Padding(padding: padding, child: child);

    final card = Container(
      decoration: BoxDecoration(
        color: Theme.of(context).colorScheme.surface,
        borderRadius: KormiRadius.allXl,
        border: Border.all(color: Theme.of(context).colorScheme.outlineVariant),
        boxShadow: KormiShadow.card,
      ),
      clipBehavior: Clip.antiAlias,
      child: accent == null
          ? body
          : IntrinsicHeight(
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Container(width: 3, color: accent),
                  Expanded(child: body),
                ],
              ),
            ),
    );
    if (onTap == null) return card;
    return Material(
      color: Colors.transparent,
      child: InkWell(
        onTap: onTap,
        borderRadius: KormiRadius.allXl,
        child: card,
      ),
    );
  }
}

/// A short status word on a soft tinted background. Never a bare coloured dot:
/// colour alone fails for colour-blind users, so the word carries the meaning
/// and the colour only reinforces it.
class KormiStatusPill extends StatelessWidget {
  const KormiStatusPill({super.key, required this.label, required this.tone});

  final String label;
  final KormiTone tone;

  @override
  Widget build(BuildContext context) {
    final (fg, bg) = switch (tone) {
      KormiTone.success => (KormiColors.success, KormiColors.successSoft),
      KormiTone.warning => (KormiColors.warning, KormiColors.warningSoft),
      KormiTone.danger => (KormiColors.danger, KormiColors.dangerSoft),
      KormiTone.info => (KormiColors.info, KormiColors.infoSoft),
      KormiTone.neutral => (KormiColors.inkBody, KormiColors.surfaceSunk),
    };
    return Container(
      padding: const EdgeInsets.symmetric(
        horizontal: KormiSpace.sm,
        vertical: KormiSpace.xxs,
      ),
      decoration: BoxDecoration(color: bg, borderRadius: KormiRadius.allPill),
      child: Text(label, style: KormiType.captionStrong(color: fg)),
    );
  }
}

enum KormiTone { success, warning, danger, info, neutral }

/// Text field with the label outside the box.
///
/// Floating placeholder labels look tidy and then disappear exactly when a
/// user needs them — while typing, and when re-checking a filled form. A
/// persistent label above the field costs 20px and never does that.
class KormiField extends StatelessWidget {
  const KormiField({
    super.key,
    required this.label,
    required this.controller,
    this.hint,
    this.icon,
    this.keyboardType,
    this.obscure = false,
    this.autofillHints,
    this.helper,
    this.errorText,
    this.enabled = true,
    this.maxLines = 1,
  });

  final String label;
  final TextEditingController controller;
  final String? hint;
  final IconData? icon;
  final TextInputType? keyboardType;
  final bool obscure;
  final Iterable<String>? autofillHints;
  final String? helper;
  final String? errorText;
  final bool enabled;
  final int maxLines;

  @override
  Widget build(BuildContext context) {
    final hasError = errorText != null && errorText!.isNotEmpty;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: KormiType.captionStrong()),
        const SizedBox(height: KormiSpace.xs),
        TextField(
          controller: controller,
          enabled: enabled,
          obscureText: obscure,
          keyboardType: keyboardType,
          autofillHints: autofillHints,
          maxLines: maxLines,
          style: KormiType.body(color: KormiColors.inkStrong),
          decoration: InputDecoration(
            hintText: hint,
            hintStyle: KormiType.body(color: KormiColors.inkFaint),
            prefixIcon: icon == null
                ? null
                : Icon(icon, size: 20, color: KormiColors.inkMuted),
            filled: true,
            fillColor: enabled
                ? KormiColors.surfaceRaised
                : KormiColors.surfaceSunk,
            contentPadding: const EdgeInsets.symmetric(
              horizontal: KormiSpace.md,
              vertical: KormiSpace.sm,
            ),
            enabledBorder: OutlineInputBorder(
              borderRadius: KormiRadius.allLg,
              borderSide: BorderSide(
                color: hasError ? KormiColors.danger : KormiColors.border,
              ),
            ),
            focusedBorder: OutlineInputBorder(
              borderRadius: KormiRadius.allLg,
              borderSide: BorderSide(
                color: hasError ? KormiColors.danger : KormiColors.brand,
                width: 1.5,
              ),
            ),
            disabledBorder: OutlineInputBorder(
              borderRadius: KormiRadius.allLg,
              borderSide: BorderSide(
                color: Theme.of(context).colorScheme.outlineVariant,
              ),
            ),
          ),
        ),
        if (hasError || helper != null) ...[
          const SizedBox(height: KormiSpace.xxs),
          Text(
            hasError ? errorText! : helper!,
            style: KormiType.caption(
              color: hasError ? KormiColors.danger : KormiColors.inkMuted,
            ),
          ),
        ],
      ],
    );
  }
}

/// Avatar for a person.
///
/// Photo beats initials beats a generic glyph, so this degrades in that order
/// rather than jumping straight to an anonymous icon. Initials are tinted from
/// the name so the same person is the same colour every time — recognisable at
/// a glance in a list without needing to read it.
class KormiAvatar extends StatelessWidget {
  const KormiAvatar({
    super.key,
    required this.name,
    this.imageUrl,
    this.size = 44,
    this.ring = false,
  });

  final String name;
  final String? imageUrl;
  final double size;

  /// A brand ring, for the signed-in user's own avatar.
  final bool ring;

  static const _palette = [
    Color(0xFFD71920),
    Color(0xFF287A3D),
    Color(0xFF3F6F72),
    Color(0xFF8A5A3B),
    Color(0xFF5B6B8C),
    Color(0xFF7A4A5A),
  ];

  String get _initials {
    final parts = name.trim().split(RegExp(r'\s+')).where((p) => p.isNotEmpty);
    if (parts.isEmpty) return '?';
    if (parts.length == 1) return parts.first.characters.first.toUpperCase();
    return (parts.first.characters.first + parts.last.characters.first)
        .toUpperCase();
  }

  Color get _tint => _palette[name.hashCode.abs() % _palette.length];

  @override
  Widget build(BuildContext context) {
    final inner = imageUrl != null && imageUrl!.isNotEmpty
        ? Image.network(
            imageUrl!,
            width: size,
            height: size,
            fit: BoxFit.cover,
            errorBuilder: (_, _, _) => _initialsBox(),
          )
        : _initialsBox();

    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        border: ring ? Border.all(color: KormiColors.brand, width: 2) : null,
      ),
      child: ClipOval(child: inner),
    );
  }

  Widget _initialsBox() => Container(
    width: size,
    height: size,
    color: _tint.withValues(alpha: 0.14),
    alignment: Alignment.center,
    child: Text(_initials, style: KormiType.numeric(size * 0.36, color: _tint)),
  );
}

/// Empty state that offers a way forward instead of a shrug.
class KormiEmpty extends StatelessWidget {
  const KormiEmpty({
    super.key,
    required this.icon,
    required this.title,
    required this.body,
    this.action,
  });

  final IconData icon;
  final String title;
  final String body;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(KormiSpace.xl),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Container(
              padding: const EdgeInsets.all(KormiSpace.md),
              decoration: BoxDecoration(
                color: KormiColors.brandTint,
                shape: BoxShape.circle,
              ),
              child: Icon(icon, size: 28, color: KormiColors.brand),
            ),
            const SizedBox(height: KormiSpace.md),
            Text(
              title,
              style: Theme.of(context).textTheme.titleLarge,
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: KormiSpace.xs),
            Text(
              body,
              style: Theme.of(context).textTheme.bodyMedium,
              textAlign: TextAlign.center,
            ),
            if (action != null) ...[
              const SizedBox(height: KormiSpace.lg),
              action!,
            ],
          ],
        ),
      ),
    );
  }
}
