import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:material_ui/material_ui.dart';

class CustomDropdownField extends StatelessWidget {
  final String? value;
  final String labelText;
  final String? hintText;
  final ValueChanged<String?>? onChanged;
  final String? Function(String?)? validator;
  final bool isDark;
  final List<DropdownMenuItem<String>> items;
  final bool showBorder;

  const CustomDropdownField({
    required this.value,
    required this.labelText,
    required this.onChanged,
    this.validator,
    required this.items,
    this.hintText,
    this.isDark = false,
    this.showBorder = false,
    super.key,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          labelText,
          style: TextStyle(
            fontFamily: TextStyle(fontWeight: FontWeight.w400).fontFamily,
            color: isDark ? Colors.white70 : KormiColors.inkMuted,
          ),
        ),
        const SizedBox(height: 8),
        DropdownButtonFormField<String>(
          value: value,
          isExpanded: true,
          hint: hintText != null
              ? Text(
                  hintText!,
                  style: TextStyle(
                    fontFamily: TextStyle(
                      fontWeight: FontWeight.w400,
                    ).fontFamily,
                    color: isDark ? Colors.white54 : KormiColors.inkMuted,
                    fontStyle: FontStyle.italic,
                  ),
                  overflow: TextOverflow.ellipsis,
                )
              : null,
          decoration: InputDecoration(
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
              borderSide: BorderSide(
                color: showBorder ? _getBorderColor() : Colors.transparent,
                width: showBorder ? 2 : 0,
              ),
            ),
            focusedBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
              borderSide: BorderSide(
                color: Theme.of(context).primaryColor,
                width: showBorder ? 2 : 0,
              ),
            ),
            enabledBorder: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
              borderSide: BorderSide(
                color: showBorder ? _getBorderColor() : Colors.transparent,
                width: showBorder ? 2 : 0,
              ),
            ),
            filled: true,
            fillColor: isDark
                ? KormiColors.surfaceRaisedDark
                : KormiColors.surface,
            labelStyle: TextStyle(
              fontFamily: TextStyle(fontWeight: FontWeight.w400).fontFamily,
              color: isDark ? Colors.white70 : KormiColors.inkMuted,
            ),
          ),
          style: TextStyle(
            fontFamily: TextStyle(fontWeight: FontWeight.w600).fontFamily,
            color: isDark ? Colors.white70 : KormiColors.surfaceDark,
          ),
          dropdownColor: Theme.of(context).colorScheme.surface,
          items: items,
          onChanged: onChanged,
          validator: validator,
        ),
      ],
    );
  }

  Color _getBorderColor() {
    return isDark ? KormiColors.inkBodyLight : KormiColors.borderStrong;
  }
}
