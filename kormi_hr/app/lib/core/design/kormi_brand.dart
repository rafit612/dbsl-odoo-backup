import 'package:flutter/material.dart';
import 'kormi_tokens.dart';

/// Original Kormi mark: a strong K stem and two check-shaped strokes.
class KormiMark extends StatelessWidget {
  const KormiMark({super.key, this.size = 44, this.dark = false});
  final double size;
  final bool dark;
  @override
  Widget build(BuildContext context) => Semantics(
    label: 'kormiDotHRM',
    image: true,
    child: SizedBox.square(
      dimension: size,
      child: CustomPaint(painter: _MarkPainter(dark)),
    ),
  );
}

class _MarkPainter extends CustomPainter {
  const _MarkPainter(this.dark);
  final bool dark;
  @override
  void paint(Canvas canvas, Size size) {
    canvas.scale(size.width / 64, size.height / 64);
    final paint = Paint()..isAntiAlias = true;
    canvas.drawRRect(
      RRect.fromRectAndRadius(
        const Rect.fromLTWH(0, 0, 64, 64),
        const Radius.circular(19),
      ),
      paint
        ..color = dark
            ? Colors.white.withValues(alpha: .09)
            : KormiColors.inkStrong,
    );
    // A person-shaped k: white stem, red motion arms, and a green Dot.
    canvas.drawRRect(
      RRect.fromRectAndRadius(
        const Rect.fromLTWH(16, 17, 8, 32),
        const Radius.circular(4),
      ),
      paint..color = Colors.white,
    );
    canvas.drawPath(
      Path()
        ..moveTo(28, 33)
        ..lineTo(42, 21)
        ..lineTo(48, 28)
        ..lineTo(34, 40)
        ..close(),
      paint..color = KormiColors.brand,
    );
    canvas.drawPath(
      Path()
        ..moveTo(28, 35)
        ..lineTo(36, 30)
        ..lineTo(52, 49)
        ..lineTo(40, 49)
        ..close(),
      paint..color = KormiColors.brand,
    );
    canvas.drawCircle(
      const Offset(47, 15),
      6,
      paint..color = KormiColors.accent,
    );
  }

  @override
  bool shouldRepaint(_MarkPainter old) => dark != old.dark;
}

class KormiWordmark extends StatelessWidget {
  const KormiWordmark({
    super.key,
    this.onDark = false,
    this.size = 40,
    this.showMark = true,
  });
  final bool onDark;
  final double size;

  /// Off when a larger KormiMark already sits above it, so one screen does
  /// not show the logo twice.
  final bool showMark;
  @override
  Widget build(BuildContext context) => FittedBox(
    fit: BoxFit.scaleDown,
    alignment: Alignment.centerLeft,
    child: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        if (showMark) ...[
          KormiMark(size: size, dark: onDark),
          const SizedBox(width: 12),
        ],
        Text.rich(
          TextSpan(
            children: [
              TextSpan(
                text: 'kormi',
                style: TextStyle(
                  color: onDark
                      ? Colors.white
                      : Theme.of(context).colorScheme.onSurface,
                ),
              ),
              const TextSpan(
                text: 'Dot',
                style: TextStyle(color: KormiColors.brand),
              ),
              TextSpan(
                text: 'HRM',
                style: TextStyle(
                  color: onDark ? KormiColors.accent : KormiColors.success,
                ),
              ),
            ],
          ),
          semanticsLabel: 'kormiDotHRM',
          style: TextStyle(
            fontFamily: 'Inter',
            fontSize: size * .52,
            fontWeight: FontWeight.w800,
            letterSpacing: -.7,
          ),
        ),
      ],
    ),
  );
}

/// Abstract clock motif shared by welcome and large-screen auth. No fake metrics.
class KormiOrbit extends StatelessWidget {
  const KormiOrbit({super.key, this.size = 240});
  final double size;
  @override
  Widget build(BuildContext context) => SizedBox.square(
    dimension: size,
    child: CustomPaint(
      painter: _OrbitPainter(),
      child: Center(child: KormiMark(size: size * .34)),
    ),
  );
}

class _OrbitPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final center = size.center(Offset.zero);
    final radius = size.shortestSide * .40;
    final paint = Paint()
      ..isAntiAlias = true
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1;
    for (final scale in [.75, 1.0, 1.22]) {
      canvas.drawCircle(
        center,
        radius * scale,
        paint..color = Colors.white.withValues(alpha: .09),
      );
    }
    canvas.drawArc(
      Rect.fromCircle(center: center, radius: radius),
      -.9,
      1.2,
      false,
      paint
        ..color = KormiColors.accent
        ..strokeWidth = 5
        ..strokeCap = StrokeCap.round,
    );
    canvas.drawArc(
      Rect.fromCircle(center: center, radius: radius * 1.22),
      2,
      .7,
      false,
      paint
        ..color = KormiColors.brand
        ..strokeWidth = 5,
    );
    paint
      ..style = PaintingStyle.fill
      ..color = KormiColors.accent;
    canvas.drawCircle(center + Offset(-radius * .7, -radius * .7), 5, paint);
  }

  @override
  bool shouldRepaint(_OrbitPainter old) => false;
}

class KormiGreeting extends StatelessWidget {
  const KormiGreeting({
    super.key,
    required this.title,
    required this.subtitle,
    this.trailing,
    this.label = 'YOUR WORKDAY',
  });
  final String title, subtitle, label;
  final Widget? trailing;
  @override
  Widget build(BuildContext context) => Container(
    width: double.infinity,
    padding: const EdgeInsets.all(24),
    decoration: BoxDecoration(
      color: KormiColors.inkStrong,
      borderRadius: BorderRadius.circular(24),
    ),
    child: Row(
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                label,
                style: const TextStyle(
                  color: KormiColors.accent,
                  fontSize: 11,
                  fontWeight: FontWeight.w700,
                  letterSpacing: 1.8,
                ),
              ),
              const SizedBox(height: 12),
              Text(
                title,
                style: const TextStyle(
                  color: Colors.white,
                  fontSize: 24,
                  height: 1.25,
                  fontWeight: FontWeight.w700,
                  letterSpacing: -.6,
                ),
              ),
              const SizedBox(height: 8),
              Text(
                subtitle,
                style: const TextStyle(
                  color: Color(0xFFC3D1C8),
                  fontSize: 13,
                  height: 1.5,
                ),
              ),
            ],
          ),
        ),
        if (trailing != null) ...[const SizedBox(width: 16), trailing!],
      ],
    ),
  );
}
