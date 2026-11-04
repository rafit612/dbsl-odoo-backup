import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:material_ui/material_ui.dart';
import 'package:shimmer/shimmer.dart';

class WidgetEmployeeCardShimmer extends StatelessWidget {
  const WidgetEmployeeCardShimmer({super.key});

  @override
  Widget build(BuildContext context) {
    return Shimmer.fromColors(
      baseColor: KormiColors.border,
      highlightColor: KormiColors.surfaceSunk,
      child: Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(14),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            /// Avatar shimmer
            Container(
              height: 56,
              width: 56,
              decoration: BoxDecoration(
                color: KormiColors.inkFaint,
                borderRadius: BorderRadius.circular(10),
              ),
            ),

            const SizedBox(width: 12),

            /// Text shimmer
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Container(
                    height: 14,
                    width: 140,
                    color: KormiColors.inkFaint,
                  ),
                  const SizedBox(height: 8),
                  Container(height: 10, width: 90, color: KormiColors.inkFaint),
                  const SizedBox(height: 10),
                  Container(
                    height: 10,
                    width: double.infinity,
                    color: KormiColors.inkFaint,
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
