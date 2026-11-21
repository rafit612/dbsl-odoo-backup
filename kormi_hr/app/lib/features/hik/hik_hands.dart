import 'dart:math' as math;

import 'package:flutter/semantics.dart';
import 'package:material_ui/material_ui.dart';

/// Two hands, palm side, ten fingers: the same drawing as the TimeTrex and Odoo Hikvision pages.
/// Finger numbers follow the terminal: 1 left little … 5 left thumb, 6 right thumb … 10 right little.
/// Green = on the terminal, blue ring = chosen, amber pulse = the terminal waits for it,
/// a tick pops in when it was added, red shake when it went wrong.
class HikHands extends StatefulWidget {
  const HikHands({
    super.key,
    required this.have,
    required this.names,
    required this.onTap,
    this.selected,
    this.capturing,
    this.justAdded,
    this.failed,
  });

  final Set<int> have;
  final Map<int, String> names;
  final ValueChanged<int> onTap;
  final int? selected;
  final int? capturing;
  final int? justAdded;
  final int? failed;

  static const fingerNames = {
    1: 'Left little',
    2: 'Left ring',
    3: 'Left middle',
    4: 'Left index',
    5: 'Left thumb',
    6: 'Right thumb',
    7: 'Right index',
    8: 'Right middle',
    9: 'Right ring',
    10: 'Right little',
  };

  @override
  State<HikHands> createState() => _HikHandsState();
}

/// [no, centre x, top, width, base y, angle in degrees] of the left hand; the right hand is its mirror.
const _hand = [
  [1, 52, 92, 28, 178, -14],
  [2, 88, 46, 31, 166, -5],
  [3, 125, 30, 32, 162, 0],
  [4, 162, 48, 31, 166, 6],
  [5, 206, 150, 34, 240, 40],
];
const _mirror = {1: 10, 2: 9, 3: 8, 4: 7, 5: 6};
const _w = 600.0, _h = 352.0;

class _HikHandsState extends State<HikHands> with TickerProviderStateMixin {
  late final AnimationController _pulse = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1000),
  );
  late final AnimationController _once = AnimationController(vsync: this, duration: const Duration(milliseconds: 700));

  @override
  void initState() {
    super.initState();
    if (widget.capturing != null) _pulse.repeat(reverse: true);
    if (widget.justAdded != null || widget.failed != null) _once.forward(from: 0);
  }

  @override
  void didUpdateWidget(HikHands old) {
    super.didUpdateWidget(old);
    if (widget.capturing != null && !_pulse.isAnimating) _pulse.repeat(reverse: true);
    if (widget.capturing == null && _pulse.isAnimating) _pulse.stop();
    if ((widget.justAdded != null && widget.justAdded != old.justAdded) ||
        (widget.failed != null && widget.failed != old.failed)) {
      _once.forward(from: 0);
    }
  }

  @override
  void dispose() {
    _pulse.dispose();
    _once.dispose();
    super.dispose();
  }

  String _name(int n) => widget.names[n] ?? HikHands.fingerNames[n] ?? 'Finger $n';

  int? _hit(Offset p, Size size) {
    final s = size.width / _w;
    final v = Offset(p.dx / s, p.dy / s);
    int? best;
    var bestD = double.infinity;
    for (final side in [0, 1]) {
      final lx = side == 0 ? v.dx - 10 : 590 - v.dx;
      for (final f in _hand) {
        final cx = f[1].toDouble(), top = f[2].toDouble(), w = f[3].toDouble(), base = f[4].toDouble();
        final a = -f[5] * math.pi / 180;
        final dx = lx - cx, dy = v.dy - base;
        final rx = cx + dx * math.cos(a) - dy * math.sin(a);
        final ry = base + dx * math.sin(a) + dy * math.cos(a);
        const pad = 8.0;
        if (rx >= cx - w / 2 - pad && rx <= cx + w / 2 + pad && ry >= top - pad && ry <= base + pad) {
          final d = (rx - cx).abs();
          if (d < bestD) {
            bestD = d;
            best = side == 0 ? f[0] : _mirror[f[0]];
          }
        }
      }
    }
    return best;
  }

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, c) {
        final width = math.min(c.maxWidth, 520.0);
        final size = Size(width, width * _h / _w);
        return Center(
          child: GestureDetector(
            behavior: HitTestBehavior.opaque,
            onTapUp: (d) {
              final n = _hit(d.localPosition, size);
              if (n != null) widget.onTap(n);
            },
            child: AnimatedBuilder(
              animation: Listenable.merge([_pulse, _once]),
              builder: (context, _) => CustomPaint(
                size: size,
                painter: _HandsPainter(
                  have: widget.have,
                  selected: widget.selected,
                  capturing: widget.capturing,
                  justAdded: widget.justAdded,
                  failed: widget.failed,
                  pulse: _pulse.value,
                  once: _once.value,
                  label: (n) => '${_name(n)}${widget.have.contains(n) ? ', on the terminal' : ''}',
                  tap: widget.onTap,
                ),
              ),
            ),
          ),
        );
      },
    );
  }
}

class _HandsPainter extends CustomPainter {
  _HandsPainter({
    required this.have,
    required this.selected,
    required this.capturing,
    required this.justAdded,
    required this.failed,
    required this.pulse,
    required this.once,
    required this.label,
    required this.tap,
  });

  final Set<int> have;
  final int? selected, capturing, justAdded, failed;
  final double pulse, once;
  final String Function(int) label;
  final ValueChanged<int> tap;

  static const _green = Color(0xFF16A34A);
  static const _blue = Color(0xFF2563EB);
  static const _amber = Color(0xFFF59E0B);
  static const _red = Color(0xFFDC2626);

  /// Canvas set up for one hand: left as drawn, right mirrored.
  void _sideTransform(Canvas canvas, int side) {
    if (side == 0) {
      canvas.translate(10, 0);
    } else {
      canvas.translate(590, 0);
      canvas.scale(-1, 1);
    }
  }

  Path _skin() {
    var p = Path()
      ..moveTo(30, 168)
      ..quadraticBezierTo(24, 236, 64, 282)
      ..lineTo(76, 326)
      ..lineTo(196, 326)
      ..lineTo(204, 286)
      ..quadraticBezierTo(236, 262, 246, 226)
      ..lineTo(232, 196)
      ..quadraticBezierTo(214, 188, 196, 196)
      ..lineTo(192, 160)
      ..quadraticBezierTo(150, 146, 104, 150)
      ..quadraticBezierTo(58, 150, 30, 168)
      ..close();
    for (final f in _hand) {
      final cx = f[1].toDouble(), top = f[2].toDouble(), w = f[3].toDouble(), base = f[4].toDouble();
      final r = w / 2;
      final finger = Path()..addRRect(RRect.fromLTRBR(cx - r, top, cx + r, base + 18, Radius.circular(r)));
      final m = Matrix4.identity()
        ..translateByDouble(cx, base, 0, 1)
        ..rotateZ(f[5] * math.pi / 180)
        ..translateByDouble(-cx, -base, 0, 1);
      p = Path.combine(PathOperation.union, p, finger.transform(m.storage));
    }
    return p;
  }

  @override
  void paint(Canvas canvas, Size size) {
    final s = size.width / 600;
    canvas.save();
    canvas.scale(s);
    final skin = _skin();
    final skinFill = Paint()
      ..shader = const LinearGradient(
        begin: Alignment.topCenter,
        end: Alignment.bottomCenter,
        colors: [Color(0xFFFBE3D1), Color(0xFFF0C4A5)],
      ).createShader(const Rect.fromLTWH(0, 20, 600, 310));
    final outline = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 3.2
      ..strokeJoin = StrokeJoin.round
      ..color = const Color(0xFFC48A6A);
    final crease = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.4
      ..strokeCap = StrokeCap.round
      ..color = const Color(0xB3D9A184);

    for (final side in [0, 1]) {
      canvas.save();
      _sideTransform(canvas, side);
      canvas.drawPath(skin, outline);
      canvas.drawPath(skin, skinFill);
      for (final c in [
        [46.0, 214.0, 110.0, 196.0, 186.0, 210.0],
        [58.0, 238.0, 120.0, 226.0, 176.0, 250.0],
        [150.0, 300.0, 170.0, 258.0, 222.0, 236.0],
      ]) {
        canvas.drawPath(
          Path()
            ..moveTo(c[0], c[1])
            ..quadraticBezierTo(c[2], c[3], c[4], c[5]),
          crease,
        );
      }
      for (final f in _hand) {
        _finger(canvas, side, f, side == 0 ? f[0] : _mirror[f[0]]!);
      }
      canvas.restore();
    }

    final tp = TextPainter(textDirection: TextDirection.ltr);
    for (final t in [
      ['LEFT HAND', 135.0],
      ['RIGHT HAND', 465.0],
    ]) {
      tp.text = TextSpan(
        text: t[0] as String,
        style: const TextStyle(fontSize: 13, color: Color(0xFF94A3B8), letterSpacing: 3, fontWeight: FontWeight.w600),
      );
      tp.layout();
      tp.paint(canvas, Offset((t[1] as double) - tp.width / 2, 333));
    }
    canvas.restore();
  }

  void _finger(Canvas canvas, int side, List<int> f, int no) {
    final cx = f[1].toDouble(), top = f[2].toDouble(), w = f[3].toDouble(), base = f[4].toDouble();
    final r = w / 2, h = base - top;
    final on = have.contains(no);
    final sel = selected == no;
    final cap = capturing == no;
    final err = failed == no && !cap;
    final added = justAdded == no && !cap;

    canvas.save();
    // A short shake when it went wrong.
    if (err && once < 1) canvas.translate(math.sin(once * math.pi * 8) * 4 * (1 - once), 0);
    canvas.translate(cx, base);
    canvas.rotate(f[5] * math.pi / 180);
    canvas.translate(-cx, -base);

    final rect = RRect.fromLTRBR(cx - r, top, cx + r, base, Radius.circular(r));
    Color? fill, stroke;
    var strokeW = 3.0;
    if (on) {
      fill = _green.withValues(alpha: .30);
      stroke = _green;
    }
    if (sel) {
      stroke = _blue;
      strokeW = 4;
      canvas.drawRRect(
        rect.inflate(2),
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 6
          ..color = _blue.withValues(alpha: .35)
          ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 5),
      );
    }
    if (cap) {
      fill = _amber.withValues(alpha: .20 + .30 * pulse);
      stroke = _amber;
      canvas.drawRRect(
        rect.inflate(2 + 6 * pulse),
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 3
          ..color = _amber.withValues(alpha: .55 * (1 - pulse)),
      );
    }
    if (err) {
      fill = _red.withValues(alpha: .18);
      stroke = _red;
    }
    if (fill != null) canvas.drawRRect(rect, Paint()..color = fill);
    if (stroke != null) {
      canvas.drawRRect(
        rect,
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = strokeW
          ..color = stroke,
      );
    }

    // Knuckle lines.
    final knuckle = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.3
      ..strokeCap = StrokeCap.round
      ..color = const Color(0xFFD39B7D);
    for (final cy in [top + h * .36, top + h * .62]) {
      canvas.drawPath(
        Path()
          ..moveTo(cx - r + 5, cy)
          ..quadraticBezierTo(cx, cy + 4, cx + r - 5, cy),
        knuckle,
      );
    }

    // The print: three rings, rippling while the terminal waits.
    final ty = top + w * .72;
    final print = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1
      ..color = cap ? const Color(0xFFB45309) : (on ? const Color(0xFF15803D) : const Color(0xFFD7A386));
    for (final k in const [
      [.30, .40],
      [.19, .27],
      [.08, .13],
    ]) {
      final grow = cap ? 1 + .12 * pulse : 1.0;
      canvas.drawOval(
        Rect.fromCenter(center: Offset(cx, ty), width: w * k[0] * 2 * grow, height: w * k[1] * 2 * grow),
        print,
      );
    }

    // The tick: pops in when the finger was just added.
    if (on && !cap) {
      final pop = added ? Curves.elasticOut.transform(once.clamp(0.0, 1.0)) : 1.0;
      final cyc = top + h * .55;
      canvas.save();
      canvas.translate(cx, cyc);
      canvas.rotate(-f[5] * math.pi / 180);
      if (side == 1) canvas.scale(-1, 1);
      canvas.scale(pop);
      canvas.drawCircle(Offset.zero, 10, Paint()..color = _green);
      canvas.drawCircle(
        Offset.zero,
        10,
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2
          ..color = Colors.white,
      );
      canvas.drawPath(
        Path()
          ..moveTo(-5, 0)
          ..relativeLineTo(3.5, 3.5)
          ..relativeLineTo(6.5, -7),
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2.4
          ..strokeCap = StrokeCap.round
          ..strokeJoin = StrokeJoin.round
          ..color = Colors.white,
      );
      canvas.restore();
    }
    canvas.restore();
  }

  @override
  SemanticsBuilderCallback get semanticsBuilder => (Size size) {
    final s = size.width / 600;
    final out = <CustomPainterSemantics>[];
    for (final side in [0, 1]) {
      for (final f in _hand) {
        final no = side == 0 ? f[0] : _mirror[f[0]]!;
        final cx = f[1].toDouble(), top = f[2].toDouble(), w = f[3].toDouble(), base = f[4].toDouble();
        final a = f[5] * math.pi / 180;
        // The bounding box of the rotated finger.
        final pts =
            [Offset(cx - w / 2, top), Offset(cx + w / 2, top), Offset(cx - w / 2, base), Offset(cx + w / 2, base)].map((
              p,
            ) {
              final dx = p.dx - cx, dy = p.dy - base;
              final x = cx + dx * math.cos(a) - dy * math.sin(a);
              final y = base + dx * math.sin(a) + dy * math.cos(a);
              return Offset(side == 0 ? x + 10 : 590 - x, y);
            }).toList();
        final xs = pts.map((p) => p.dx), ys = pts.map((p) => p.dy);
        final rect = Rect.fromLTRB(xs.reduce(math.min), ys.reduce(math.min), xs.reduce(math.max), ys.reduce(math.max));
        out.add(
          CustomPainterSemantics(
            key: ValueKey('finger$no'),
            rect: Rect.fromLTRB(rect.left * s, rect.top * s, rect.right * s, rect.bottom * s),
            properties: SemanticsProperties(
              button: true,
              selected: selected == no,
              label: label(no),
              textDirection: TextDirection.ltr,
              onTap: () => tap(no),
            ),
          ),
        );
      }
    }
    return out;
  };

  @override
  bool shouldRebuildSemantics(_HandsPainter old) =>
      old.have.length != have.length || !old.have.containsAll(have) || old.selected != selected;

  @override
  bool shouldRepaint(_HandsPainter old) => true;
}
