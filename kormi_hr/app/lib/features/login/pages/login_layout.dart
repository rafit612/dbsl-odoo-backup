import '../../../core/design/kormi_brand.dart';
import '../../../core/design/kormi_tokens.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:flutter_svg/flutter_svg.dart';
import 'dart:async';
import 'dart:math' as math;

import 'package:hugeicons/hugeicons.dart';
import 'package:kormi_hr/core/const/all_design.dart';
import 'package:kormi_hr/core/const/app_colors.dart';

class LoginLayout extends StatelessWidget {
  final String title;
  final String subtitle;
  final Widget child;
  final Widget? backButton;
  const LoginLayout({
    super.key,
    required this.title,
    required this.subtitle,
    required this.child,
    this.backButton,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      body: SafeArea(
        child: LayoutBuilder(
          builder: (context, constraints) {
            final wide = constraints.maxWidth >= 900;
            final form = ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 460),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (wide) ...[
                    Text(title, style: theme.textTheme.headlineLarge),
                    const SizedBox(height: 12),
                    Text(
                      subtitle,
                      style: theme.textTheme.bodyLarge?.copyWith(
                        color: theme.colorScheme.onSurfaceVariant,
                      ),
                    ),
                    const SizedBox(height: 28),
                  ],
                  Container(
                    padding: const EdgeInsets.all(24),
                    decoration: BoxDecoration(
                      color: theme.colorScheme.surface,
                      border: Border.all(
                        color: theme.colorScheme.outlineVariant,
                      ),
                      borderRadius: BorderRadius.circular(24),
                      boxShadow: KormiShadow.card,
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        if (!wide) ...[
                          Text(title, style: theme.textTheme.titleLarge),
                          const SizedBox(height: 6),
                          Text(
                            subtitle,
                            style: theme.textTheme.bodyMedium?.copyWith(
                              color: theme.colorScheme.onSurfaceVariant,
                            ),
                          ),
                          const SizedBox(height: 20),
                        ],
                        child,
                      ],
                    ),
                  ),
                  const SizedBox(height: 24),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Icon(
                        Icons.lock_outline_rounded,
                        size: 14,
                        color: theme.colorScheme.onSurfaceVariant,
                      ),
                      const SizedBox(width: 8),
                      Flexible(
                        child: Text(
                          'Your workplace. Your account. Your own Odoo.',
                          style: theme.textTheme.bodySmall,
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            );
            // Phones: the Kormi banner's ink band with the mark tile, and the
            // form card lifted over its edge — the kits' centred logo +
            // "register using your credentials" header, in our colours.
            if (!wide) {
              return SingleChildScrollView(
                child: ConstrainedBox(
                  constraints: BoxConstraints(minHeight: constraints.maxHeight),
                  child: Column(
                    children: [
                      _AuthBand(showBack: backButton != null),
                      Transform.translate(
                        offset: const Offset(0, -36),
                        child: Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 20),
                          child: Center(child: form),
                        ),
                      ),
                    ],
                  ),
                ),
              );
            }
            return Stack(
              children: [
                Positioned.fill(
                  child: SingleChildScrollView(
                    padding: EdgeInsets.fromLTRB(
                      wide ? 40 : 20,
                      backButton != null ? 68 : 32,
                      wide ? 40 : 20,
                      32,
                    ),
                    child: ConstrainedBox(
                      constraints: BoxConstraints(
                        minHeight: math.max(0, constraints.maxHeight - 100),
                      ),
                      child: Center(
                        child: ConstrainedBox(
                          constraints: const BoxConstraints(maxWidth: 1120),
                          child: wide
                              ? Row(
                                  children: [
                                    Expanded(
                                      child: Container(
                                        padding: const EdgeInsets.all(40),
                                        decoration: BoxDecoration(
                                          color: KormiColors.inkStrong,
                                          borderRadius: BorderRadius.circular(
                                            32,
                                          ),
                                        ),
                                        child: const Column(
                                          crossAxisAlignment:
                                              CrossAxisAlignment.start,
                                          children: [
                                            KormiWordmark(
                                              onDark: true,
                                              showMark: false,
                                            ),
                                            Center(
                                              child: KormiOrbit(size: 280),
                                            ),
                                            Text(
                                              'Good work starts\nwith connection.',
                                              style: TextStyle(
                                                color: Colors.white,
                                                fontSize: 36,
                                                fontWeight: FontWeight.w700,
                                                height: 1.2,
                                                letterSpacing: -1,
                                              ),
                                            ),
                                            SizedBox(height: 20),
                                            Text(
                                              'Attendance, time off and your people.\nTogether in kormiDotHRM.',
                                              style: TextStyle(
                                                color: KormiColors.borderStrong,
                                                fontSize: 16,
                                                height: 1.5,
                                              ),
                                            ),
                                          ],
                                        ),
                                      ),
                                    ),
                                    const SizedBox(width: 64),
                                    Expanded(child: form),
                                  ],
                                )
                              : form,
                        ),
                      ),
                    ),
                  ),
                ),
                if (backButton != null)
                  Positioned(
                    top: 12,
                    left: 12,
                    child: IconButton(
                      tooltip: 'Back',
                      onPressed: () => Navigator.maybePop(context),
                      icon: const BackButtonIcon(),
                    ),
                  ),
              ],
            );
          },
        ),
      ),
    );
  }
}

/// Common text field builder for login screens
class LoginTextField extends StatelessWidget {
  final TextEditingController controller;
  final String hint;
  final List<List<dynamic>> prefixIcon;
  final TextInputType? keyboardType;
  final bool obscureText;
  final bool enabled;
  final String? Function(String?)? validator;
  final Widget? suffixIcon;
  final bool hasError;
  final ValueChanged<String>? onChanged;
  final AutovalidateMode? autovalidateMode;
  final FocusNode? focusNode;
  final bool autofocus;
  final TextInputAction? textInputAction;
  final ValueChanged<String>? onFieldSubmitted;
  final List<String>? autofillHints;

  const LoginTextField({
    super.key,
    required this.controller,
    required this.hint,
    required this.prefixIcon,
    this.keyboardType,
    this.obscureText = false,
    this.enabled = true,
    this.validator,
    this.suffixIcon,
    this.hasError = false,
    this.onChanged,
    this.autovalidateMode,
    this.focusNode,
    this.autofocus = false,
    this.textInputAction,
    this.onFieldSubmitted,
    this.autofillHints,
  });

  @override
  Widget build(BuildContext context) {
    return TextFormField(
      autofillHints: autofillHints,
      cursorColor: Theme.of(context).colorScheme.primary,
      style: TextStyle(
        fontSize: 14,
        fontWeight: FontWeight.w400,
        color: Theme.of(context).colorScheme.onSurface,
      ),
      controller: controller,
      focusNode: focusNode,
      autofocus: autofocus,
      keyboardType: keyboardType,
      obscureText: obscureText,
      textInputAction: textInputAction,
      onFieldSubmitted: onFieldSubmitted,
      enabled: enabled,
      validator: validator,
      autovalidateMode: autovalidateMode,
      onChanged: onChanged,
      decoration: InputDecoration(
        labelText: hint,
        hintStyle: TextStyle(
          fontSize: 14,
          fontWeight: FontWeight.w400,
          color: Theme.of(context).colorScheme.onSurfaceVariant,
        ),
        prefixIcon: Padding(
          padding: const EdgeInsets.all(12.0),
          child: HugeIcon(icon: prefixIcon, size: 20),
        ),
        prefixIconColor: WidgetStateColor.resolveWith(
          (states) => states.contains(WidgetState.disabled)
              ? KormiColors.inkFaint
              : KormiColors.inkMuted,
        ),
        suffixIcon: hasError
            ? const Icon(
                Icons.error_outline,
                color: KormiColors.danger,
                size: 20,
              )
            : suffixIcon,
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: BorderSide(
            color: Theme.of(context).colorScheme.outlineVariant,
          ),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: BorderSide(
            color: Theme.of(context).colorScheme.outlineVariant,
          ),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: BorderSide(
            color: Theme.of(context).colorScheme.onSurface,
            width: 1.5,
          ),
        ),
        filled: true,
        fillColor: Theme.of(context).colorScheme.surface,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 16,
          vertical: 16,
        ),
      ),
    );
  }
}

/// Common dropdown field builder for login screens
class LoginDropdownField extends StatefulWidget {
  final String hint;
  final String? value;
  final List<String> items;
  final void Function(String?)? onChanged;
  final String? Function(String?)? validator;
  final bool hasError;
  final AutovalidateMode? autovalidateMode;

  const LoginDropdownField({
    super.key,
    required this.hint,
    required this.value,
    required this.items,
    required this.onChanged,
    required this.validator,
    this.hasError = false,
    this.autovalidateMode,
  });

  @override
  State<LoginDropdownField> createState() => _LoginDropdownFieldState();
}

class _LoginDropdownFieldState extends State<LoginDropdownField> {
  final LayerLink _layerLink = LayerLink();
  OverlayEntry? _overlayEntry;

  @override
  void dispose() {
    _removeOverlay();
    super.dispose();
  }

  Future<void> _handleMenuOpen(BuildContext context) async {
    /// Close keyboard immediately
    FocusScope.of(context).unfocus();

    /// Wait for keyboard to close, then open dropdown
    await Future.delayed(const Duration(milliseconds: 250));

    if (!mounted) return;
    _showDropdownOverlay();
  }

  void _showDropdownOverlay() {
    final uniqueItems = widget.items.toSet().toList();
    if (uniqueItems.isEmpty) return;
    if (_overlayEntry != null) return;

    /// already open

    /// Calculate field width
    final renderBox = context.findRenderObject() as RenderBox?;
    final fieldWidth =
        renderBox?.size.width ?? (MediaQuery.of(context).size.width - 48);

    /// Calculate dynamic height so the dropdown doesn't hit the bottom of the screen
    final fieldOffset = renderBox?.localToGlobal(Offset.zero) ?? Offset.zero;
    final screenHeight = MediaQuery.of(context).size.height;
    final fieldHeight = renderBox?.size.height ?? 0;
    final availableBelow = screenHeight - (fieldOffset.dy + fieldHeight) - 16;

    /// keep 16px margin
    /// Limit visible items to 5 rows (others scroll)
    const double itemHeight = 44.0;

    /// consistent row height
    const double listVerticalPadding = 16.0;

    /// 8 top + 8 bottom
    final double heightForFiveItems = itemHeight * 5 + listVerticalPadding;
    final double maxDropdownHeight = math.max(
      120.0,

      /// minimum sensible height (~2 items)
      math.min(availableBelow, heightForFiveItems),
    );
    final isDark = Theme.of(context).brightness == Brightness.dark;

    _overlayEntry = OverlayEntry(
      builder: (overlayContext) => Stack(
        children: [
          /// Tap outside to dismiss
          Positioned.fill(
            child: GestureDetector(
              behavior: HitTestBehavior.translucent,
              onTap: _hideDropdown,
            ),
          ),
          Positioned(
            width: fieldWidth,
            child: CompositedTransformFollower(
              link: _layerLink,
              showWhenUnlinked: false,
              offset: const Offset(0, 58),
              child: Material(
                elevation: 12.0,
                color: Colors.white,
                borderRadius: BorderRadius.circular(12),
                shadowColor: Colors.black.withOpacity(0.2),
                child: Container(
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(
                      color: isDark
                          ? Colors.white.withOpacity(0.1)
                          : Colors.black.withOpacity(0.1),
                      width: 1,
                    ),
                  ),
                  child: ConstrainedBox(
                    constraints: BoxConstraints(maxHeight: maxDropdownHeight),
                    child: ListView.builder(
                      padding: const EdgeInsets.symmetric(vertical: 8),
                      shrinkWrap: true,
                      itemExtent: itemHeight,
                      itemCount: uniqueItems.length,
                      itemBuilder: (context, index) {
                        final item = uniqueItems[index];
                        return InkWell(
                          onTap: () {
                            widget.onChanged?.call(item);
                            _hideDropdown();
                          },
                          child: Padding(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 12,
                              vertical: 12,
                            ),
                            child: Text(
                              item,
                              overflow: TextOverflow.ellipsis,
                              style: TextStyle(
                                fontSize: 14,
                                fontWeight: FontWeight.w400,
                                color: Theme.of(context).colorScheme.onSurface,
                              ),
                            ),
                          ),
                        );
                      },
                    ),
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    );

    /// Insert into overlay layer after build frame
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || _overlayEntry == null) return;
      final overlayState = Overlay.maybeOf(context);
      if (overlayState != null && overlayState.mounted) {
        overlayState.insert(_overlayEntry!);
      }
    });
  }

  void _hideDropdown() {
    _removeOverlay();
  }

  void _removeOverlay() {
    _overlayEntry?.remove();
    _overlayEntry = null;
  }

  @override
  Widget build(BuildContext context) {
    final uniqueItems = widget.items.toSet().toList();
    final safeValue = uniqueItems.contains(widget.value) ? widget.value : null;
    final bool isEnabled = widget.onChanged != null;

    return CompositedTransformTarget(
      link: _layerLink,
      child: FormField<String>(
        initialValue: safeValue,
        validator: widget.validator,
        autovalidateMode: widget.autovalidateMode,
        builder: (field) {
          /// Keep the FormField's internal value in sync with the external widget.value
          final externalValue = uniqueItems.contains(widget.value)
              ? widget.value
              : null;
          if (field.value != externalValue) {
            /// Schedule the change after build to avoid setState during build
            WidgetsBinding.instance.addPostFrameCallback((_) {
              field.didChange(externalValue);
            });
          }

          /// Always use the external (provider-backed) value for display
          final effectiveValue = externalValue;
          final showErrorIcon =
              widget.hasError &&
              (effectiveValue == null || effectiveValue.isEmpty);

          return Builder(
            builder: (rowCtx) {
              return InkWell(
                onTap: () => _handleMenuOpen(rowCtx),
                borderRadius: BorderRadius.circular(12),
                child: InputDecorator(
                  isEmpty: (effectiveValue == null || effectiveValue.isEmpty),
                  decoration: InputDecoration(
                    enabled: isEnabled,
                    prefixIcon: Icon(Icons.storage, size: 20),
                    prefixIconColor: WidgetStateColor.resolveWith(
                      (states) => states.contains(WidgetState.disabled)
                          ? Colors.black26
                          : Colors.black54,
                    ),
                    suffixIcon: showErrorIcon
                        ? Icon(Icons.error, color: KormiColors.danger, size: 20)
                        : InkWell(
                            borderRadius: BorderRadius.circular(20),
                            onTap: () {
                              if (_overlayEntry == null) {
                                _handleMenuOpen(rowCtx);
                              } else {
                                _hideDropdown();
                              }
                            },
                            child: Icon(
                              _overlayEntry == null
                                  ? Icons.keyboard_arrow_down
                                  : Icons.keyboard_arrow_up,
                              size: 20,
                              color: isEnabled
                                  ? Colors.black54
                                  : Colors.black26,
                            ),
                          ),
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12),
                      borderSide: BorderSide.none,
                    ),
                    filled: true,
                    fillColor: Theme.of(context).colorScheme.surface,
                    contentPadding: const EdgeInsets.symmetric(
                      horizontal: 20,
                      vertical: 16,
                    ),
                    errorText: field.errorText,
                    errorStyle: const TextStyle(color: Colors.white),
                  ),
                  child: Text(
                    effectiveValue ?? widget.hint,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.w400,
                      color: (effectiveValue == null || effectiveValue.isEmpty)
                          ? Colors.black.withOpacity(.4)
                          : Colors.black,
                    ),
                  ),
                ),
              );
            },
          );
        },
      ),
    );
  }
}

/// Common error display widget
class LoginErrorDisplay extends StatelessWidget {
  final String? error;

  const LoginErrorDisplay({super.key, required this.error});

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 40,
      child: AnimatedSwitcher(
        duration: const Duration(milliseconds: 320),
        switchInCurve: Curves.easeOut,
        switchOutCurve: Curves.easeIn,
        child: error != null
            ? Padding(
                padding: const EdgeInsets.only(bottom: 8.0),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.center,
                  children: [
                    Icon(Icons.error, color: Colors.white, size: 18),
                    const SizedBox(width: 6),
                    Expanded(
                      child: Text(
                        error!,
                        style: const TextStyle(
                          fontFamily: 'Montserrat',
                          color: Colors.white,
                          fontSize: 12,
                          fontWeight: FontWeight.w400,
                        ),
                      ),
                    ),
                  ],
                ),
              )
            : const SizedBox.shrink(),
      ),
    );
  }
}

/// URL text field with integrated protocol dropdown
class LoginUrlTextField extends StatefulWidget {
  final TextEditingController controller;
  final String hint;
  final IconData prefixIcon;
  final bool enabled;
  final String? Function(String?)? validator;
  final bool hasError;
  final ValueChanged<String>? onChanged;
  final AutovalidateMode? autovalidateMode;
  final FocusNode? focusNode;
  final bool autofocus;
  final String selectedProtocol;
  final ValueChanged<String>? onProtocolChanged;
  final bool isLoading;

  /// Notifies parent when user typed/pasted a full URL with protocol (http/https)
  final VoidCallback? onProtocolAutoDetected;

  const LoginUrlTextField({
    super.key,
    required this.controller,
    required this.hint,
    required this.prefixIcon,
    this.enabled = true,
    this.validator,
    this.hasError = false,
    this.onChanged,
    this.autovalidateMode,
    this.focusNode,
    this.autofocus = false,
    this.selectedProtocol = 'https://',
    this.onProtocolChanged,
    this.isLoading = false,
    this.onProtocolAutoDetected,
  });

  @override
  State<LoginUrlTextField> createState() => _LoginUrlTextFieldState();
}

class _LoginUrlTextFieldState extends State<LoginUrlTextField> {
  bool _isAdjustingText = false;

  @override
  void initState() {
    super.initState();

    /// Listen for user typing/pasting a full URL including protocol
    widget.controller.addListener(_handleTypedProtocolInField);
  }

  @override
  void dispose() {
    widget.controller.removeListener(_handleTypedProtocolInField);
    super.dispose();
  }

  void _handleTypedProtocolInField() {
    if (_isAdjustingText) return;
    final raw = widget.controller.text;
    final text = raw.trim();
    if (text.isEmpty) return;

    String? detectedProtocol;
    String domain = text;

    if (text.startsWith('http://')) {
      detectedProtocol = 'http://';
      domain = text.substring(7);
    } else if (text.startsWith('https://')) {
      detectedProtocol = 'https://';
      domain = text.substring(8);
    }

    if (detectedProtocol != null) {
      /// Inform parent that a full URL with protocol was entered
      widget.onProtocolAutoDetected?.call();
      _isAdjustingText = true;
      try {
        /// Update protocol selector if different
        if (widget.onProtocolChanged != null &&
            widget.selectedProtocol != detectedProtocol) {
          widget.onProtocolChanged!(detectedProtocol);
        }

        /// Strip protocol from the text field so only domain/host remains
        if (domain != raw) {
          widget.controller
            ..text = domain
            ..selection = TextSelection.collapsed(offset: domain.length);

          /// Propagate sanitized value to parent listeners
          widget.onChanged?.call(domain);
        }
      } finally {
        _isAdjustingText = false;
      }
    }
  }

  Future<void> _handleProtocolMenuOpen(BuildContext context) async {
    /// Close keyboard immediately
    FocusScope.of(context).unfocus();

    /// Wait for keyboard to close, then open dropdown
    await Future.delayed(const Duration(milliseconds: 250));

    if (!mounted) return;
    _openProtocolMenu(context);
  }

  Future<void> _openProtocolMenu(BuildContext context) async {
    final RenderBox? button = context.findRenderObject() as RenderBox?;
    if (button == null) return;

    final RenderBox overlay =
        Navigator.of(context).overlay!.context.findRenderObject() as RenderBox;
    final Offset offset = button.localToGlobal(Offset.zero, ancestor: overlay);
    final Size size = button.size;

    final selected = await showMenu<String>(
      context: context,
      color: Colors.white,
      position: RelativeRect.fromRect(
        Rect.fromLTWH(offset.dx, offset.dy + size.height, size.width, 0),
        Offset.zero & overlay.size,
      ),
      constraints: BoxConstraints(minWidth: size.width, maxWidth: size.width),
      items: ['http://', 'https://']
          .map(
            (p) => PopupMenuItem<String>(
              value: p,
              child: Text(
                p,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: 14,
                  fontWeight: FontWeight.w500,
                  color: Theme.of(context).colorScheme.onSurface,
                ),
              ),
            ),
          )
          .toList(),
    );

    if (selected != null && mounted) {
      widget.onProtocolChanged?.call(selected);
    }
  }

  @override
  Widget build(BuildContext context) {
    return TextFormField(
      cursorColor: Theme.of(context).colorScheme.primary,
      style: TextStyle(
        fontSize: 14,
        fontWeight: FontWeight.w400,
        color: Theme.of(context).colorScheme.onSurface,
      ),
      controller: widget.controller,
      focusNode: widget.focusNode,
      autofocus: widget.autofocus,
      enabled: widget.enabled,
      validator: widget.validator,
      autovalidateMode: widget.autovalidateMode,
      onChanged: widget.onChanged,
      decoration: InputDecoration(
        labelText: widget.hint,
        hintStyle: TextStyle(
          fontSize: 14,
          fontWeight: FontWeight.w400,
          color: Theme.of(context).colorScheme.onSurfaceVariant,
        ),
        prefixIcon: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            /// Server icon
            Padding(
              padding: const EdgeInsets.only(left: 12, right: 8),
              child: Icon(
                widget.prefixIcon,
                size: 20,
                color: widget.enabled ? Colors.black54 : Colors.black26,
              ),
            ),

            /// Protocol dropdown
            Container(
              decoration: BoxDecoration(
                border: Border(
                  right: BorderSide(
                    color: Colors.black.withOpacity(0.2),
                    width: 1,
                  ),
                ),
              ),
              child: Builder(
                builder: (ctx) {
                  return InkWell(
                    onTap: () => _handleProtocolMenuOpen(ctx),
                    child: Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 8,
                        vertical: 12,
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Text(
                            widget.selectedProtocol,
                            overflow: TextOverflow.ellipsis,
                            style: TextStyle(
                              fontSize: 14,
                              fontWeight: FontWeight.w600,
                              color: widget.enabled
                                  ? Colors.black
                                  : Colors.black26,
                            ),
                          ),
                          const SizedBox(width: 4),
                          Icon(
                            Icons.keyboard_arrow_down,
                            size: 16,
                            color: widget.enabled
                                ? Colors.black54
                                : Colors.black26,
                          ),
                        ],
                      ),
                    ),
                  );
                },
              ),
            ),
            const SizedBox(width: 8),
          ],
        ),
        prefixIconConstraints: const BoxConstraints(minWidth: 0, minHeight: 0),
        suffixIcon: widget.hasError
            ? Icon(Icons.error_outline, color: KormiColors.danger, size: 20)
            : widget.isLoading
            ? Padding(
                padding: const EdgeInsets.all(12.0),
                child: SizedBox(
                  width: 16,
                  height: 16,
                  child: CircularProgressIndicator(
                    strokeWidth: 2,
                    valueColor: AlwaysStoppedAnimation<Color>(Colors.black54),
                  ),
                ),
              )
            : null,
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: BorderSide.none,
        ),
        filled: true,
        fillColor: Theme.of(context).colorScheme.surface,
        contentPadding: const EdgeInsets.only(
          left: 0,
          right: 20,
          top: 16,
          bottom: 16,
        ),
      ),
    );
  }
}

class LoginButton extends StatelessWidget {
  final String text;
  final VoidCallback? onPressed;
  final bool isLoading;
  final Widget? loadingWidget;

  const LoginButton({
    super.key,
    required this.text,
    this.onPressed,
    this.isLoading = false,
    this.loadingWidget,
  });

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return SizedBox(
      height: 54,
      child: ElevatedButton(
        onPressed: isLoading ? null : onPressed,
        style: ElevatedButton.styleFrom(
          backgroundColor: primaryColor,
          foregroundColor: Colors.white,
          // A loading button is busy, not unavailable: it keeps the brand
          // fill so the white "Signing In" label and dots stay visible. The
          // grey disabled look is only for a button the user cannot use yet.
          disabledBackgroundColor: isLoading
              ? primaryColor
              : scheme.surfaceContainerLow,
          disabledForegroundColor: isLoading
              ? Colors.white
              : scheme.onSurfaceVariant,
          // The theme's vertical padding left 26 px inside this 54 px box;
          // the 28 px loading row overflowed it by 2 px (debug stripe on the
          // button during sign-in). Height is fixed by the SizedBox instead.
          padding: const EdgeInsets.symmetric(horizontal: 16),
          overlayColor: Colors.transparent,
          surfaceTintColor: Colors.transparent,
          elevation: 0,
          shape: const StadiumBorder(),
        ),
        child: isLoading
            ? FittedBox(
                fit: BoxFit.scaleDown,
                child:
                    loadingWidget ??
                    const SizedBox.square(
                      dimension: 20,
                      child: CircularProgressIndicator(
                        strokeWidth: 2,
                        color: Colors.white,
                      ),
                    ),
              )
            : Text(
                text,
                style: TextStyle(fontSize: 14, fontWeight: FontWeight.bold),
              ),
      ),
    );
  }
}

/// Ink band at the top of the entry screens: the gradient, green lift and red
/// glow from the module banner, the Kormi mark in a raised tile, and the
/// wordmark. Tall enough for the form card to overlap its lower edge.
class _AuthBand extends StatelessWidget {
  const _AuthBand({required this.showBack});

  final bool showBack;

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: const BorderRadius.vertical(bottom: Radius.circular(32)),
      child: DecoratedBox(
        decoration: const BoxDecoration(gradient: KormiGradient.hero),
        child: DecoratedBox(
          decoration: BoxDecoration(gradient: KormiGradient.heroLift),
          child: DecoratedBox(
            decoration: BoxDecoration(gradient: KormiGradient.heroGlow),
            child: SizedBox(
              width: double.infinity,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 12, 20, 60),
                child: Column(
                  children: [
                    Align(
                      alignment: Alignment.centerLeft,
                      child: showBack
                          ? IconButton(
                              tooltip: 'Back',
                              onPressed: () => Navigator.maybePop(context),
                              icon: Container(
                                width: 36,
                                height: 36,
                                decoration: BoxDecoration(
                                  borderRadius: BorderRadius.circular(12),
                                  border: Border.all(
                                    color: Colors.white.withValues(alpha: .24),
                                  ),
                                ),
                                child: const Icon(
                                  Icons.chevron_left_rounded,
                                  color: Colors.white,
                                ),
                              ),
                            )
                          : const SizedBox(height: 48),
                    ),
                    const SizedBox(height: 4),
                    Container(
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: Colors.white.withValues(alpha: .08),
                        borderRadius: BorderRadius.circular(24),
                        border: Border.all(
                          color: Colors.white.withValues(alpha: .14),
                        ),
                        boxShadow: [
                          BoxShadow(
                            color: KormiColors.brand.withValues(alpha: .35),
                            blurRadius: 28,
                            offset: const Offset(0, 10),
                          ),
                        ],
                      ),
                      child: const KormiMark(size: 56),
                    ),
                    const SizedBox(height: 16),
                    const KormiWordmark(
                      onDark: true,
                      showMark: false,
                      size: 30,
                    ),
                    const SizedBox(height: 6),
                    Text(
                      'Mobile HR for your own Odoo',
                      style: TextStyle(
                        color: Colors.white.withValues(alpha: .72),
                        fontSize: 14,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
