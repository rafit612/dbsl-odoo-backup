import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';

import 'kormi_tokens.dart';
import 'kormi_type.dart';

/// Surface pieces the redesigned screens are built from.
///
/// The reference kits (Figma community HR apps) are flat purple cards on
/// white. Ours keeps their bones — 8/12/16 spacing, a tinted icon square per
/// tile, one pill per status, 64px list rows — but wears the Kormi banner:
/// an ink hero with a green lift and a red glow, red as the single action
/// colour, green for "good", and Odoo aubergine reserved for "this came from
/// your Odoo". That mix is not in either kit, so screens look like us.
class KormiHeroStat {
  const KormiHeroStat({required this.value, required this.label, this.tone});

  final String value;
  final String label;

  /// Tints the value only — the label stays quiet so the row reads as data,
  /// not as four competing buttons.
  final Color? tone;
}

/// The dark panel at the top of a main screen: who you are, how the day
/// looks, and at most three numbers worth glancing at.
class KormiHeroPanel extends StatelessWidget {
  const KormiHeroPanel({
    super.key,
    required this.title,
    this.label,
    this.subtitle,
    this.trailing,
    this.stats = const [],
    this.action,
  });

  final String title;
  final String? label;
  final String? subtitle;
  final Widget? trailing;
  final List<KormiHeroStat> stats;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: KormiRadius.allXl,
      child: DecoratedBox(
        decoration: const BoxDecoration(gradient: KormiGradient.hero),
        child: DecoratedBox(
          decoration: BoxDecoration(gradient: KormiGradient.heroLift),
          child: DecoratedBox(
            decoration: BoxDecoration(gradient: KormiGradient.heroGlow),
            child: Padding(
              padding: const EdgeInsets.all(KormiSpace.lg),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            if (label != null) ...[
                              Text(
                                label!.toUpperCase(),
                                style:
                                    KormiType.caption(
                                      color: KormiColors.accent,
                                    ).copyWith(
                                      fontWeight: KormiType.semibold,
                                      letterSpacing: 1.4,
                                      fontSize: 11,
                                    ),
                              ),
                              const SizedBox(height: KormiSpace.xs),
                            ],
                            Text(
                              title,
                              style: KormiType.title(color: Colors.white),
                            ),
                            if (subtitle != null) ...[
                              const SizedBox(height: KormiSpace.xxs),
                              Text(
                                subtitle!,
                                style: KormiType.caption(
                                  color: Colors.white.withValues(alpha: 0.72),
                                ),
                              ),
                            ],
                          ],
                        ),
                      ),
                      if (trailing != null) ...[
                        const SizedBox(width: KormiSpace.sm),
                        trailing!,
                      ],
                    ],
                  ),
                  if (stats.isNotEmpty) ...[
                    const SizedBox(height: KormiSpace.lg),
                    Container(
                      padding: const EdgeInsets.symmetric(
                        vertical: KormiSpace.sm,
                        horizontal: KormiSpace.xs,
                      ),
                      decoration: BoxDecoration(
                        color: Colors.white.withValues(alpha: 0.07),
                        borderRadius: KormiRadius.allLg,
                        border: Border.all(
                          color: Colors.white.withValues(alpha: 0.10),
                        ),
                      ),
                      child: Row(
                        children: [
                          for (var i = 0; i < stats.length; i++) ...[
                            if (i > 0)
                              Container(
                                width: 1,
                                height: 28,
                                color: Colors.white.withValues(alpha: 0.12),
                              ),
                            Expanded(
                              child: Column(
                                children: [
                                  Text(
                                    stats[i].value,
                                    style: KormiType.numeric(
                                      20,
                                      color: stats[i].tone ?? Colors.white,
                                    ),
                                  ),
                                  const SizedBox(height: 2),
                                  Text(
                                    stats[i].label,
                                    textAlign: TextAlign.center,
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: KormiType.caption(
                                      color: Colors.white.withValues(
                                        alpha: 0.65,
                                      ),
                                    ).copyWith(fontSize: 11),
                                  ),
                                ],
                              ),
                            ),
                          ],
                        ],
                      ),
                    ),
                  ],
                  if (action != null) ...[
                    const SizedBox(height: KormiSpace.md),
                    action!,
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// One number with its icon. Four of these make the "at a glance" grid.
class KormiStatTile extends StatelessWidget {
  const KormiStatTile({
    super.key,
    required this.icon,
    required this.value,
    required this.label,
    this.caption,
    this.tone,
    this.onTap,
  });

  final IconData icon;
  final String value;
  final String label;
  final String? caption;

  /// Tints the icon square only. The number itself stays ink, so a wall of
  /// tiles does not turn into a colour chart.
  final Color? tone;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final accent = tone ?? KormiColors.brand;
    // The shadow lives on an outer box, not in the Ink: Ink paints onto the
    // tile's own Material, so a blurred brand shadow there shows up as a pink
    // haze inside the card instead of depth around it.
    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: KormiRadius.allLg,
        boxShadow: KormiShadow.subtle,
      ),
      child: Material(
        color: scheme.surface,
        borderRadius: KormiRadius.allLg,
        child: InkWell(
          onTap: onTap,
          borderRadius: KormiRadius.allLg,
          child: Ink(
            // A tile that goes somewhere wears its tone on the border and a
            // chevron, so it reads as a button and not just a number.
            decoration: BoxDecoration(
              borderRadius: KormiRadius.allLg,
              border: onTap == null
                  ? Border.all(color: scheme.outlineVariant)
                  : Border.all(
                      color: accent.withValues(alpha: 0.55),
                      width: 1.5,
                    ),
            ),
            child: Padding(
              padding: const EdgeInsets.all(KormiSpace.md),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Row(
                    children: [
                      Container(
                        width: 40,
                        height: 40,
                        decoration: BoxDecoration(
                          color: accent.withValues(alpha: 0.12),
                          borderRadius: KormiRadius.allMd,
                        ),
                        child: Icon(icon, size: 20, color: accent),
                      ),
                      const Spacer(),
                      if (onTap != null)
                        Icon(
                          Icons.arrow_forward_rounded,
                          size: 20,
                          color: accent,
                        ),
                    ],
                  ),
                  const SizedBox(height: KormiSpace.sm),
                  Text(
                    value,
                    style: KormiType.numeric(26, color: scheme.onSurface),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    label,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: KormiType.bodyStrong(color: scheme.onSurface),
                  ),
                  if (caption != null)
                    Text(
                      caption!,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: KormiType.caption(color: scheme.onSurfaceVariant),
                    ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Heading above a group, with an optional quiet action on the right.
class KormiSectionHeader extends StatelessWidget {
  const KormiSectionHeader({
    super.key,
    required this.title,
    this.actionLabel,
    this.onAction,
  });

  final String title;
  final String? actionLabel;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.only(bottom: KormiSpace.sm),
      child: Row(
        children: [
          Expanded(
            child: Text(
              title,
              style: KormiType.bodyStrong(color: scheme.onSurface),
            ),
          ),
          if (actionLabel != null && onAction != null)
            TextButton(
              onPressed: onAction,
              style: TextButton.styleFrom(
                padding: const EdgeInsets.symmetric(horizontal: KormiSpace.xs),
                minimumSize: const Size(0, 32),
                tapTargetSize: MaterialTapTargetSize.shrinkWrap,
              ),
              child: Text(
                actionLabel!,
                style: KormiType.captionStrong(color: KormiColors.brand),
              ),
            ),
        ],
      ),
    );
  }
}

/// A 64px row: tinted icon, title, one line under it, something on the right.
/// The list shape for reports, devices, requests — anything countable.
class KormiInsightRow extends StatelessWidget {
  const KormiInsightRow({
    super.key,
    required this.icon,
    required this.title,
    this.subtitle,
    this.tone,
    this.trailing,
    this.onTap,
  });

  final IconData icon;
  final String title;
  final String? subtitle;
  final Color? tone;
  final Widget? trailing;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final accent = tone ?? KormiColors.brand;
    return Material(
      color: scheme.surface,
      borderRadius: KormiRadius.allLg,
      child: InkWell(
        onTap: onTap,
        borderRadius: KormiRadius.allLg,
        child: Ink(
          decoration: BoxDecoration(
            borderRadius: KormiRadius.allLg,
            border: Border.all(color: scheme.outlineVariant),
          ),
          child: Padding(
            padding: const EdgeInsets.symmetric(
              horizontal: KormiSpace.md,
              vertical: KormiSpace.sm,
            ),
            child: Row(
              children: [
                Container(
                  width: 40,
                  height: 40,
                  decoration: BoxDecoration(
                    color: accent.withValues(alpha: 0.12),
                    borderRadius: KormiRadius.allMd,
                  ),
                  child: Icon(icon, size: 20, color: accent),
                ),
                const SizedBox(width: KormiSpace.sm),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(
                        title,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: KormiType.bodyStrong(color: scheme.onSurface),
                      ),
                      if (subtitle != null)
                        Text(
                          subtitle!,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: KormiType.caption(
                            color: scheme.onSurfaceVariant,
                          ),
                        ),
                    ],
                  ),
                ),
                if (trailing != null) ...[
                  const SizedBox(width: KormiSpace.xs),
                  trailing!,
                ] else if (onTap != null)
                  Icon(
                    Icons.chevron_right_rounded,
                    color: scheme.onSurfaceVariant,
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Label, bar, value. For "present today 46/61" style facts, where the share
/// matters as much as the number.
class KormiMeter extends StatelessWidget {
  const KormiMeter({
    super.key,
    required this.label,
    required this.value,
    required this.valueLabel,
    this.tone,
  });

  final String label;

  /// 0..1. Clamped, because a server that reports 7 of 5 present should not
  /// paint a bar out past the card edge.
  final double value;
  final String valueLabel;
  final Color? tone;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final accent = tone ?? KormiColors.success;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                label,
                style: KormiType.caption(color: scheme.onSurfaceVariant),
              ),
            ),
            Text(
              valueLabel,
              style: KormiType.captionStrong(color: scheme.onSurface),
            ),
          ],
        ),
        const SizedBox(height: KormiSpace.xs),
        ClipRRect(
          borderRadius: KormiRadius.allPill,
          child: LinearProgressIndicator(
            value: value.clamp(0, 1),
            minHeight: 8,
            backgroundColor: accent.withValues(alpha: 0.14),
            valueColor: AlwaysStoppedAnimation<Color>(accent),
          ),
        ),
      ],
    );
  }
}

/// "Odoo" in Odoo's own aubergine — the one place that colour appears.
class KormiOdooTag extends StatelessWidget {
  const KormiOdooTag({super.key, this.label = 'Odoo'});

  final String label;

  @override
  Widget build(BuildContext context) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: dark
            ? KormiColors.odooLight.withValues(alpha: 0.22)
            : KormiColors.odooSoft,
        borderRadius: KormiRadius.allPill,
      ),
      child: Text(
        label,
        style: KormiType.caption(
          color: dark ? KormiColors.odooDark : KormiColors.odoo,
        ).copyWith(fontWeight: KormiType.semibold, fontSize: 11),
      ),
    );
  }
}

/// Tiles two per row on a phone, four on a tablet, every tile in a row the
/// same height.
///
/// Each row is an IntrinsicHeight around a stretch Row. `stretch` alone is
/// the trap: inside a ListView the incoming height is infinite, stretch hands
/// that down as a tight infinite constraint, layout fails, and the whole list
/// paints nothing — no red screen, just an empty page (this is what blanked
/// the first cut of the redesigned Overview). IntrinsicHeight gives the row a
/// real height first, so stretch has something finite to match.
class KormiTileGrid extends StatelessWidget {
  const KormiTileGrid({super.key, required this.children, this.wide = false});

  final List<Widget> children;

  /// Four per row instead of two. Callers pass `width >= 800`.
  final bool wide;

  @override
  Widget build(BuildContext context) {
    final perRow = wide ? 4 : 2;
    final rows = <Widget>[];
    for (var i = 0; i < children.length; i += perRow) {
      final slice = children.skip(i).take(perRow).toList();
      rows.add(
        IntrinsicHeight(
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              for (var j = 0; j < perRow; j++) ...[
                if (j > 0) const SizedBox(width: KormiSpace.xs),
                Expanded(
                  child: j < slice.length ? slice[j] : const SizedBox.shrink(),
                ),
              ],
            ],
          ),
        ),
      );
      if (i + perRow < children.length) {
        rows.add(const SizedBox(height: KormiSpace.xs));
      }
    }
    return Column(mainAxisSize: MainAxisSize.min, children: rows);
  }
}

/// Caption above a [KormiGroup], upper-case and tracked.
class KormiGroupLabel extends StatelessWidget {
  const KormiGroupLabel(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(left: 4, bottom: 8),
    child: Text(
      text.toUpperCase(),
      style: KormiType.caption(
        color: Theme.of(context).colorScheme.onSurfaceVariant,
      ).copyWith(fontWeight: KormiType.semibold, letterSpacing: 1.1),
    ),
  );
}

/// A bordered tray of rows divided by hairlines — the kits' grouped
/// settings list. Pair with [KormiGroupLabel] above and [KormiGroupRow] rows.
class KormiGroup extends StatelessWidget {
  const KormiGroup({required this.children});

  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      decoration: BoxDecoration(
        color: scheme.surface,
        borderRadius: KormiRadius.allLg,
        border: Border.all(color: scheme.outlineVariant),
      ),
      clipBehavior: Clip.antiAlias,
      child: Column(
        children: [
          for (var i = 0; i < children.length; i++) ...[
            if (i > 0)
              Divider(height: 1, indent: 64, color: scheme.outlineVariant),
            children[i],
          ],
        ],
      ),
    );
  }
}

class KormiGroupRow extends StatelessWidget {
  const KormiGroupRow({
    required this.icon,
    required this.tone,
    required this.title,
    required this.subtitle,
    required this.onTap,
    this.destructive = false,
  });

  final IconData icon;
  final Color tone;
  final String title;
  final String subtitle;
  final VoidCallback onTap;
  final bool destructive;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        child: Row(
          children: [
            Container(
              width: 36,
              height: 36,
              decoration: BoxDecoration(
                color: tone.withValues(alpha: .12),
                borderRadius: KormiRadius.allMd,
              ),
              child: Icon(icon, size: 19, color: tone),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    style: KormiType.bodyStrong(
                      color: destructive
                          ? KormiColors.danger
                          : scheme.onSurface,
                    ),
                  ),
                  Text(
                    subtitle,
                    style: KormiType.caption(color: scheme.onSurfaceVariant),
                  ),
                ],
              ),
            ),
            if (!destructive)
              Icon(Icons.chevron_right_rounded, color: scheme.onSurfaceVariant),
          ],
        ),
      ),
    );
  }
}

/// A six-box one-time-code entry, as in the kits' verification sheet.
///
/// The boxes are only a picture: one real (invisible) text field sits on top
/// and owns input, so one-time-code autofill, paste, the validator and the
/// submit key all behave exactly like a normal field.
class KormiOtpField extends StatefulWidget {
  const KormiOtpField({
    super.key,
    required this.controller,
    this.length = 6,
    this.enabled = true,
    this.onChanged,
    this.onSubmitted,
    this.validator,
    this.semanticLabel = 'Authentication code',
  });

  final TextEditingController controller;
  final int length;
  final bool enabled;
  final ValueChanged<String>? onChanged;
  final ValueChanged<String>? onSubmitted;
  final FormFieldValidator<String>? validator;
  final String semanticLabel;

  @override
  State<KormiOtpField> createState() => _KormiOtpFieldState();
}

class _KormiOtpFieldState extends State<KormiOtpField> {
  final _focus = FocusNode();

  @override
  void initState() {
    super.initState();
    widget.controller.addListener(_redraw);
    _focus.addListener(_redraw);
  }

  @override
  void dispose() {
    widget.controller.removeListener(_redraw);
    _focus.dispose();
    super.dispose();
  }

  void _redraw() => setState(() {});

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final text = widget.controller.text;
    return FormField<String>(
      validator: (_) => widget.validator?.call(widget.controller.text),
      builder: (state) => Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        mainAxisSize: MainAxisSize.min,
        children: [
          Stack(
            children: [
              Row(
                children: [
                  for (var i = 0; i < widget.length; i++) ...[
                    if (i > 0) const SizedBox(width: KormiSpace.xs),
                    Expanded(
                      child: AspectRatio(
                        aspectRatio: 0.82,
                        child: AnimatedContainer(
                          duration: const Duration(milliseconds: 120),
                          alignment: Alignment.center,
                          decoration: BoxDecoration(
                            color: widget.enabled
                                ? scheme.surface
                                : scheme.surfaceContainerLow,
                            borderRadius: KormiRadius.allMd,
                            border: Border.all(
                              width: 1.5,
                              color: state.hasError
                                  ? scheme.error
                                  : (_focus.hasFocus && i == text.length) ||
                                        (i < text.length)
                                  ? (i < text.length
                                        ? scheme.onSurface
                                        : KormiColors.brand)
                                  : scheme.outlineVariant,
                            ),
                          ),
                          child: Text(
                            i < text.length ? text[i] : '',
                            style: KormiType.numeric(
                              26,
                              color: scheme.onSurface,
                            ),
                          ),
                        ),
                      ),
                    ),
                  ],
                ],
              ),
              Positioned.fill(
                child: Semantics(
                  label: widget.semanticLabel,
                  child: Opacity(
                    opacity: 0,
                    child: TextField(
                      controller: widget.controller,
                      focusNode: _focus,
                      enabled: widget.enabled,
                      keyboardType: TextInputType.number,
                      autofillHints: const [AutofillHints.oneTimeCode],
                      inputFormatters: [
                        FilteringTextInputFormatter.digitsOnly,
                        LengthLimitingTextInputFormatter(widget.length),
                      ],
                      showCursor: false,
                      enableInteractiveSelection: false,
                      decoration: const InputDecoration(
                        border: InputBorder.none,
                        filled: false,
                      ),
                      textInputAction: TextInputAction.done,
                      onChanged: (v) {
                        state.didChange(v);
                        widget.onChanged?.call(v);
                      },
                      onSubmitted: widget.onSubmitted,
                    ),
                  ),
                ),
              ),
            ],
          ),
          if (state.hasError) ...[
            const SizedBox(height: KormiSpace.xs),
            Text(
              state.errorText!,
              style: KormiType.caption(color: scheme.error),
            ),
          ],
        ],
      ),
    );
  }
}
