import 'package:material_ui/material_ui.dart';

/// Kormi red with cool neutral surfaces and semantic status colours.
class KormiColors {
  const KormiColors._();
  static const brand = Color(0xFFD71920);
  static const brandDeep = Color(0xFFAD1118);
  static const brandLift = Color(0xFFFF787D);
  static const accent = Color(0xFF78BE20);
  static const surface = Color(0xFFF5F7FB);
  static const surfaceRaised = Colors.white;
  static const surfaceSunk = Color(0xFFEBEFF5);
  static const surfaceDark = Color(0xFF111B2B);
  static const surfaceRaisedDark = Color(0xFF1B293B);
  static const inkStrong = Color(0xFF19283D);
  static const inkBody = Color(0xFF52627A);
  static const inkMuted = Color(0xFF66768B);
  static const inkFaint = Color(0xFF93A0B2);
  static const inkStrongDark = Color(0xFFF0F4FA);
  static const inkBodyDark = Color(0xFFBDCADC);
  static const inkMutedDark = Color(0xFFA8B9D0);
  static const border = Color(0xFFE1E7F0);
  static const borderStrong = Color(0xFFC8D2E0);
  static const borderDark = Color(0xFF34465F);
  static const brandTint = Color(0xFFFFEFF0);
  static const brandTintStrong = Color(0xFFFFDADC);
  static const onBrand = Colors.white;
  static const success = Color(0xFF287A3D);
  static const successSoft = Color(0xFFEAF5E5);
  static const warning = Color(0xFF9B5C07);
  static const warningSoft = Color(0xFFFFF3D8);
  static const danger = Color(0xFFB42332);
  static const dangerSoft = Color(0xFFFFEBEE);
  static const info = Color(0xFF246775);
  static const infoSoft = Color(0xFFE9F4F6);

  /// Odoo's own aubergine. Used ONLY to mark what comes from Odoo itself —
  /// a backend-connected chip, the server badge. Never for our own actions,
  /// so "purple" always reads as "this is your Odoo", not as Kormi brand.
  static const odoo = Color(0xFF714B67);
  static const odooSoft = Color(0xFFF3ECF1);
  static const odooDark = Color(0xFF8F6483);
}

/// A shared spacing scale for every screen and control.
class KormiSpace {
  const KormiSpace._();

  /// 4 — hairline separation inside a single element (icon ↔ its label).
  static const double xxs = 4;

  /// 8 — tightly related items (a label above its value).
  static const double xs = 8;

  /// 12 — inside a compact control.
  static const double sm = 12;

  /// 16 — the default gap between siblings, and page side padding.
  static const double md = 16;

  /// 24 — card interior padding; gap between unrelated items in a group.
  static const double lg = 24;

  /// 32 — between groups. Twice [md]: the relationship-based multiplier rule.
  static const double xl = 32;

  /// 48 — between major sections of a screen.
  static const double xxl = 48;

  /// 64 — above a screen's first element, under its last.
  static const double xxxl = 64;
}

class KormiRadius {
  const KormiRadius._();

  static const double sm = 8;
  static const double md = 12;
  static const double lg = 20;

  /// Cards and sheets. The modern `rounded-2xl` equivalent.
  static const double xl = 24;
  static const double pill = 999;

  static const BorderRadius allSm = BorderRadius.all(Radius.circular(sm));
  static const BorderRadius allMd = BorderRadius.all(Radius.circular(md));
  static const BorderRadius allLg = BorderRadius.all(Radius.circular(lg));
  static const BorderRadius allXl = BorderRadius.all(Radius.circular(xl));
  static const BorderRadius allPill = BorderRadius.all(Radius.circular(pill));

  /// Bottom sheets: rounded top only.
  static const BorderRadius sheet = BorderRadius.vertical(
    top: Radius.circular(xl),
  );
}

/// Soft, neutral shadows.
///
/// A pure black or grey shadow on a plum-tinted paper reads as dirt. These are
/// the brand hue at very low alpha with a wide blur and a small downward
/// offset — depth without weight.
class KormiShadow {
  const KormiShadow._();

  static List<BoxShadow> get subtle => [
    BoxShadow(
      color: KormiColors.inkStrong.withValues(alpha: 0.06),
      blurRadius: 12,
      offset: const Offset(0, 2),
    ),
  ];

  /// Resting card.
  static List<BoxShadow> get card => [
    BoxShadow(
      color: KormiColors.inkStrong.withValues(alpha: 0.07),
      blurRadius: 20,
      offset: const Offset(0, 4),
    ),
    BoxShadow(
      color: KormiColors.inkStrong.withValues(alpha: 0.03),
      blurRadius: 2,
      offset: const Offset(0, 1),
    ),
  ];

  /// Lifted: sheets, menus, the primary CTA.
  static List<BoxShadow> get lifted => [
    BoxShadow(
      color: KormiColors.inkStrong.withValues(alpha: 0.18),
      blurRadius: 28,
      offset: const Offset(0, 8),
    ),
  ];

  /// Behind a key element, to make it glow rather than float.
  static List<BoxShadow> glow(Color hue) => [
    BoxShadow(
      color: hue.withValues(alpha: 0.28),
      blurRadius: 32,
      spreadRadius: -4,
      offset: const Offset(0, 6),
    ),
  ];
}

class KormiMotion {
  const KormiMotion._();

  /// State flips that must feel instant (checkbox, ripple).
  static const Duration fast = Duration(milliseconds: 150);

  /// The default: reveals, expands, colour transitions.
  static const Duration base = Duration(milliseconds: 250);

  /// Celebratory or spatial moves that deserve to be watched.
  static const Duration slow = Duration(milliseconds: 400);

  static const Curve standard = Curves.easeOutCubic;
  static const Curve emphasised = Curves.easeOutBack;
}

/// Minimum tap target, per platform accessibility guidance.
const double kKormiMinTapTarget = 44;

/// Brand gradients. The dark ink wash with a green lift top-left and a red
/// glow bottom-right is the same figure used on the module banner and the
/// posters, so a screen and an advert read as one product.
class KormiGradient {
  const KormiGradient._();

  static const LinearGradient hero = LinearGradient(
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
    colors: [Color(0xFF16221F), Color(0xFF111B2B), Color(0xFF1C1416)],
    stops: [0, 0.55, 1],
  );

  /// Sits on top of [hero] as a soft leaf-green corner light.
  static RadialGradient get heroLift => RadialGradient(
    center: const Alignment(-1.1, -1.2),
    radius: 1.25,
    colors: [
      KormiColors.accent.withValues(alpha: 0.30),
      KormiColors.accent.withValues(alpha: 0),
    ],
  );

  /// And this as the red glow in the opposite corner.
  static RadialGradient get heroGlow => RadialGradient(
    center: const Alignment(1.25, 1.35),
    radius: 1.1,
    colors: [
      KormiColors.brand.withValues(alpha: 0.34),
      KormiColors.brand.withValues(alpha: 0),
    ],
  );
}

/// Ready-made decorations for the light-only app (owner decision), so a
/// legacy screen can adopt the v2 card in one token instead of rebuilding
/// its own white-box-plus-shadow recipe.
class KormiDecor {
  const KormiDecor._();

  /// Shared card: white, 20px radius and a quiet hairline border.
  static const BoxDecoration card = BoxDecoration(
    color: Colors.white,
    borderRadius: KormiRadius.allLg,
    border: Border.fromBorderSide(BorderSide(color: KormiColors.border)),
  );

  static const BoxDecoration _cardDark = BoxDecoration(
    color: KormiColors.surfaceRaisedDark,
    borderRadius: KormiRadius.allLg,
    border: Border.fromBorderSide(BorderSide(color: KormiColors.borderDark)),
  );

  /// [card] in the current theme. The const [card] is white, so a screen
  /// built on it stayed white in dark mode — the leave calendar did.
  static BoxDecoration cardOf(BuildContext context) =>
      Theme.of(context).brightness == Brightness.dark ? _cardDark : card;
}
