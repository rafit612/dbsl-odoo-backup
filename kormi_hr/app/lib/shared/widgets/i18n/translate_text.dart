import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../../core/providers/language_provider.dart';

/// Renders [textValue] as English, or its cached on-device translation once
/// [LanguageProvider] has one, without ever blocking the frame on a network
/// or ML Kit call — it only ever reads whatever is already cached.
///
/// Ported from mobo_attendance's CommonWidgets/core/language/translate_widget.dart,
/// renamed from the free function `tr(...)` to a `TranslateText` widget class:
/// `tr` collides with the `tr()` extension several packages in this pubspec
/// already export (e.g. easy_localization-style helpers), and a widget class
/// is more idiomatic to kormi_hr's existing `shared/widgets/` structure than a
/// bare top-level function.
///
/// Usage:
/// ```dart
/// const TranslateText('Hello World')
/// TranslateText('Welcome', style: TextStyle(fontSize: 16))
/// ```
class TranslateText extends StatelessWidget {
  const TranslateText(
    this.textValue, {
    super.key,
    this.style,
    this.textAlign,
    this.overflow,
    this.softWrap = true,
    this.maxLines,
  });

  final String textValue;
  final TextStyle? style;
  final TextAlign? textAlign;
  final TextOverflow? overflow;
  final bool softWrap;
  final int? maxLines;

  @override
  Widget build(BuildContext context) {
    return Consumer<LanguageProvider>(
      builder: (context, service, child) {
        // Still loading a language model, or already on English: no
        // translation lookup needed, show the source text as-is.
        final display = (service.isInitializing || service.currentCode == 'en')
            ? textValue
            : service.getCached(textValue);
        return Text(
          display,
          style: style,
          textAlign: textAlign,
          overflow: overflow,
          softWrap: softWrap,
          maxLines: maxLines,
        );
      },
    );
  }
}
