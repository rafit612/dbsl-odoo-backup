import 'dart:ui';

import 'package:material_ui/material_ui.dart';

import 'kormi_tokens.dart';

/// One family, four sizes, two weights.
///
/// The app inherited 7 families and 19 sizes, which is why nothing looked like
/// it belonged together. Inter is the single family: it was designed for UI at
/// small sizes, and it ships true tabular figures — which matters more here
/// than it sounds, because this app is mostly columns of times and hour
/// totals, and proportional digits make those columns visibly ragged.
class KormiType {
  const KormiType._();

  static const double _display = 28;
  static const double _title = 20;
  static const double _body = 16;
  static const double _caption = 13;

  static const FontWeight regular = FontWeight.w400;
  static const FontWeight semibold = FontWeight.w600;

  static TextStyle _base(double size, FontWeight weight, Color color) =>
      TextStyle(
        fontFamily: 'Inter',
        fontFamilyFallback: const ['NotoSansBengali'],
        fontSize: size,
        fontWeight: weight,
        color: color,
        height: size >= _title ? 1.25 : 1.45,
        letterSpacing: size >= _display ? -0.5 : 0,
      );

  /// Screen title, or a single hero number.
  static TextStyle display({Color? color}) =>
      _base(_display, semibold, color ?? KormiColors.inkStrong);

  /// Section heading, card heading.
  static TextStyle title({Color? color}) =>
      _base(_title, semibold, color ?? KormiColors.inkStrong);

  /// Default text.
  static TextStyle body({Color? color}) =>
      _base(_body, regular, color ?? KormiColors.inkBody);

  /// Emphasised body — a value next to its label.
  static TextStyle bodyStrong({Color? color}) =>
      _base(_body, semibold, color ?? KormiColors.inkStrong);

  /// Labels, metadata, timestamps.
  static TextStyle caption({Color? color}) =>
      _base(_caption, regular, color ?? KormiColors.inkMuted);

  static TextStyle captionStrong({Color? color}) =>
      _base(_caption, semibold, color ?? KormiColors.inkBody);

  /// Times, durations, counts. Tabular figures so digits line up in a column
  /// and a ticking clock does not shuffle its own width.
  static TextStyle numeric(double size, {Color? color, FontWeight? weight}) =>
      TextStyle(
        fontFamily: 'Inter',
        fontFamilyFallback: const ['NotoSansBengali'],
        fontSize: size,
        fontWeight: weight ?? semibold,
        color: color ?? KormiColors.inkStrong,
        height: 1.1,
        fontFeatures: const [FontFeature.tabularFigures()],
        letterSpacing: -0.5,
      );
}
