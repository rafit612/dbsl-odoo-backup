import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../design/kormi_tokens.dart';

/// One theme for entry screens, employee and manager features.
class AppTheme {
  static const primaryColor = KormiColors.brand;
  static const secondaryColor = KormiColors.accent;
  static final lightTheme = _build(Brightness.light);
  static final darkTheme = _build(Brightness.dark);

  static ThemeData _build(Brightness brightness) {
    final dark = brightness == Brightness.dark;
    final ink = dark ? KormiColors.inkStrongDark : KormiColors.inkStrong;
    final muted = dark ? KormiColors.inkBodyDark : KormiColors.inkBody;
    final surface = dark
        ? KormiColors.surfaceRaisedDark
        : KormiColors.surfaceRaised;
    final page = dark ? KormiColors.surfaceDark : KormiColors.surface;
    final border = dark ? KormiColors.borderDark : KormiColors.border;
    final scheme = ColorScheme.fromSeed(
      seedColor: primaryColor,
      brightness: brightness,
      primary: dark ? KormiColors.brandLift : primaryColor,
      onPrimary: dark ? KormiColors.inkStrong : Colors.white,
      primaryContainer: dark ? const Color(0xFF47272B) : KormiColors.brandTint,
      onPrimaryContainer: dark
          ? const Color(0xFFFFCBCD)
          : KormiColors.brandDeep,
      secondary: dark ? KormiColors.accent : KormiColors.success,
      onSecondary: dark ? KormiColors.inkStrong : Colors.white,
      secondaryContainer: dark
          ? const Color(0xFF29432B)
          : KormiColors.successSoft,
      onSecondaryContainer: dark
          ? const Color(0xFFCBEEB3)
          : KormiColors.success,
      surface: surface,
      onSurface: ink,
      onSurfaceVariant: muted,
      surfaceContainerLowest: page,
      surfaceContainerLow: dark
          ? const Color(0xFF23332B)
          : const Color(0xFFEEF3F0),
      outline: dark ? KormiColors.inkMutedDark : KormiColors.inkMuted,
      outlineVariant: border,
      error: dark ? const Color(0xFFFFA6AE) : KormiColors.danger,
    );
    final base = ThemeData(
      useMaterial3: true,
      brightness: brightness,
      colorScheme: scheme,
      fontFamily: 'Inter',
      fontFamilyFallback: const ['NotoSansBengali'],
    );
    final text = base.textTheme
        .apply(bodyColor: ink, displayColor: ink)
        .copyWith(
          headlineLarge: TextStyle(
            fontSize: 32,
            fontWeight: FontWeight.w700,
            height: 1.2,
            letterSpacing: -1,
            color: ink,
          ),
          headlineMedium: TextStyle(
            fontSize: 28,
            fontWeight: FontWeight.w700,
            height: 1.2,
            letterSpacing: -0.8,
            color: ink,
          ),
          titleLarge: TextStyle(
            fontSize: 22,
            fontWeight: FontWeight.w700,
            height: 1.25,
            letterSpacing: -0.5,
            color: ink,
          ),
          titleMedium: TextStyle(
            fontSize: 16,
            fontWeight: FontWeight.w600,
            height: 1.35,
            color: ink,
          ),
          bodyLarge: TextStyle(fontSize: 16, height: 1.5, color: ink),
          bodyMedium: TextStyle(fontSize: 14, height: 1.5, color: ink),
          bodySmall: TextStyle(fontSize: 12, height: 1.45, color: muted),
          // Keep the ink colour: copyWith replaces the whole style, and a
          // colourless labelLarge rendered plain Text invisibly (About's
          // benefits heading). Buttons still set their own foreground.
          labelLarge: TextStyle(
            fontSize: 14,
            fontWeight: FontWeight.w600,
            color: ink,
          ),
        );
    final shape = RoundedRectangleBorder(
      borderRadius: BorderRadius.circular(16),
    );
    OutlineInputBorder inputBorder(Color c) => OutlineInputBorder(
      borderRadius: BorderRadius.circular(14),
      borderSide: BorderSide(color: c),
    );
    return base.copyWith(
      textTheme: text,
      primaryTextTheme: text,
      primaryColor: primaryColor,
      scaffoldBackgroundColor: page,
      dividerColor: border,
      appBarTheme: AppBarTheme(
        backgroundColor: page,
        foregroundColor: ink,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        centerTitle: false,
        titleSpacing: 20,
        toolbarHeight: 68,
        titleTextStyle: text.titleLarge,
        systemOverlayStyle: dark
            ? SystemUiOverlayStyle.light
            : SystemUiOverlayStyle.dark,
      ),
      cardTheme: CardThemeData(
        color: surface,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(20),
          side: BorderSide(color: border),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: surface,
        isDense: false,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 16,
          vertical: 17,
        ),
        border: inputBorder(border),
        enabledBorder: inputBorder(border),
        // Brand red is also the error colour, so a red focus ring made a
        // perfectly valid field look rejected. Focus uses ink; red stays
        // reserved for errors.
        focusedBorder: inputBorder(scheme.onSurface),
        errorBorder: inputBorder(scheme.error),
        focusedErrorBorder: inputBorder(scheme.error),
        hintStyle: TextStyle(color: muted, fontSize: 14),
        labelStyle: TextStyle(color: muted, fontSize: 14),
        errorMaxLines: 3,
        prefixIconColor: muted,
        suffixIconColor: muted,
      ),
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          backgroundColor: primaryColor,
          foregroundColor: Colors.white,
          minimumSize: const Size(48, 52),
          elevation: 0,
          shape: shape,
          padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
          textStyle: text.labelLarge,
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: primaryColor,
          foregroundColor: Colors.white,
          minimumSize: const Size(48, 52),
          shape: shape,
          padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: ink,
          side: BorderSide(color: border),
          minimumSize: const Size(48, 52),
          shape: shape,
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          minimumSize: const Size(48, 48),
          foregroundColor: scheme.primary,
        ),
      ),
      floatingActionButtonTheme: const FloatingActionButtonThemeData(
        backgroundColor: primaryColor,
        foregroundColor: Colors.white,
        elevation: 2,
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: surface,
        indicatorColor: scheme.primaryContainer,
        elevation: 0,
        height: 76,
        // Without this the selected icon falls back to onSecondaryContainer —
        // leaf green — sitting on a pink primaryContainer pill beside a red
        // label: three colours in one control. Selected is one hue.
        iconTheme: WidgetStateProperty.resolveWith(
          (s) => IconThemeData(
            size: 24,
            color: s.contains(WidgetState.selected) ? scheme.primary : muted,
          ),
        ),
        labelTextStyle: WidgetStateProperty.resolveWith(
          (s) => TextStyle(
            fontSize: 12,
            fontWeight: s.contains(WidgetState.selected)
                ? FontWeight.w700
                : FontWeight.w500,
            color: s.contains(WidgetState.selected) ? scheme.primary : muted,
          ),
        ),
      ),
      bottomSheetTheme: BottomSheetThemeData(
        backgroundColor: surface,
        surfaceTintColor: Colors.transparent,
        showDragHandle: true,
        shape: const RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: Radius.circular(28)),
        ),
      ),
      dialogTheme: DialogThemeData(
        backgroundColor: surface,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
        titleTextStyle: text.titleLarge,
      ),
      chipTheme: base.chipTheme.copyWith(
        backgroundColor: page,
        selectedColor: scheme.primaryContainer,
        // Same fix as the navigation bar: left unset, the checkmark and the
        // selected label default to onSecondaryContainer (leaf green) on a
        // pink selected chip. Selected is one hue.
        checkmarkColor: scheme.primary,
        secondaryLabelStyle: text.labelLarge?.copyWith(
          color: scheme.primary,
          fontWeight: FontWeight.w700,
        ),
        side: BorderSide(color: border),
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
      ),
      tabBarTheme: TabBarThemeData(
        labelColor: scheme.primary,
        unselectedLabelColor: muted,
        indicatorColor: scheme.primary,
        dividerColor: border,
        labelStyle: text.labelLarge,
        unselectedLabelStyle: text.labelLarge,
      ),
      listTileTheme: ListTileThemeData(
        iconColor: muted,
        textColor: ink,
        contentPadding: const EdgeInsets.symmetric(horizontal: 20, vertical: 4),
        shape: shape,
      ),
      snackBarTheme: SnackBarThemeData(
        behavior: SnackBarBehavior.floating,
        backgroundColor: dark ? const Color(0xFFDAE6DE) : KormiColors.inkStrong,
        contentTextStyle: TextStyle(
          color: dark ? KormiColors.inkStrong : Colors.white,
        ),
        shape: shape,
      ),
      progressIndicatorTheme: ProgressIndicatorThemeData(color: scheme.primary),
    );
  }
}
