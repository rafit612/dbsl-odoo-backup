import 'package:material_ui/material_ui.dart';
import '../theme/themeData.dart';
import '../design/kormi_tokens.dart';

/// Legacy palette, kept by NAME so the ~37 older screens keep compiling, but
/// every value now points at a Kormi token (redesign v2). A screen still on
/// `AppColors.color6A7282` gets muted ink, `colorC03355` gets brand red,
/// `Color9C27B0` gets Odoo aubergine — so no page is left in the inherited
/// rainbow while it waits for its own rewrite.
class AppColors {
  static const Color appColor = AppTheme.primaryColor;

  /// White. It really is white now.
  ///
  /// This was `AppTheme.secondaryColor`, inherited from the source app — a
  /// constant whose name lied. Every one of its ~30 call sites wants white
  /// (white label on a dark chip, `isDark ? whiteColor : blackColor`, the
  /// bottom navigation bar's light-mode background), so while the secondary
  /// tone happened to be a dark crimson the mistake was invisible. Retoning
  /// secondary to Odoo's mauve made it visible all at once: the nav bar turned
  /// lavender. Fixed at the source rather than at 30 call sites.
  static const Color whiteColor = Colors.white;
  static const Color blackColor = KormiColors.inkStrong;

  static Color white = Colors.white;

  static Color grey = KormiColors.inkFaint;
  static Color grey50 = KormiColors.surface;
  static Color greyShade100Color = KormiColors.surfaceSunk;
  static Color greyShade300Color = KormiColors.border;
  static Color greyShade400Color = KormiColors.borderStrong;
  static Color greyShade500Color = KormiColors.inkFaint;
  static Color greyShade600Color = KormiColors.inkMuted;
  static Color greyShade700Color = KormiColors.inkBody;
  static Color greyShade800Color = KormiColors.surfaceRaisedDark;
  static Color greyShade900Color = KormiColors.surfaceDark;

  static Color yellow500 = KormiColors.warning;

  static Color red = KormiColors.danger;
  static Color red50 = KormiColors.dangerSoft;
  static Color red500 = KormiColors.danger;

  static Color black12 = Colors.black12;
  static Color black26 = Colors.black26;
  static Color black54 = Colors.black54;

  static Color green = KormiColors.success;
  static Color green50 = KormiColors.successSoft;
  static Color green600 = KormiColors.success;

  static Color blue = KormiColors.info;
  static Color blue50 = KormiColors.infoSoft;

  static Color ColorB7B7B7 = KormiColors.inkFaint;
  static Color Color0095FF = KormiColors.info;
  static Color Color43B75D = KormiColors.success;
  static Color Color9C27B0 = KormiColors.odoo;
  static Color ColorFF9800 = KormiColors.warning;

  /// Legacy aliases retained while screens move onto semantic theme colors.
  static Color colorC03355 = KormiColors.brand;
  static Color Color009688 = KormiColors.info;
  static Color Color616161 = KormiColors.inkBody;

  static Color color000000 = KormiColors.inkStrong;
  static Color Color3F3F3F = KormiColors.inkStrong;
  static Color Color4E4E4E = KormiColors.inkBody;
  static Color Color00A63E = KormiColors.success;
  static Color colorFFAA00 = KormiColors.warning;
  static Color ColorF90000 = KormiColors.danger;
  static Color ColorD9D9D9 = KormiColors.border;
  static Color color6A7282 = KormiColors.inkMuted;
  static Color color101828 = KormiColors.inkStrong;
  static Color colorF09DA9 = KormiColors.brandLift;
  static Color colorF59E0B = KormiColors.warning;
  static Color color43B75D = KormiColors.success;
  static Color colorE5E5E5 = KormiColors.border;
  static Color colorF9EAED = KormiColors.brandTint;
  static Color colorF8F9FA = KormiColors.surface;
  static Color colorB3B3B3 = KormiColors.inkFaint;
  static Color colorFFCC00 = KormiColors.warning;
  static Color color009688 = KormiColors.info;
  static Color color007AFF = KormiColors.info;
  static Color colorF30B0B = KormiColors.danger;
  static Color color666666 = KormiColors.inkBody;
  static Color color4A5565 = KormiColors.inkBody;
  static Color colorFFFFFF = Color(0xFFFFFFFF);
  static Color colorE5E7EB = KormiColors.border;
  static Color color364153 = KormiColors.inkStrong;
  static Color colorE53E5A = KormiColors.odoo;
  static Color colorBDBDBD = KormiColors.borderStrong;
  static Color colorD14D72 = KormiColors.odoo;
  static Color color65BA68 = KormiColors.success;
  static Color colorEDEDEB = KormiColors.surfaceSunk;
  static Color colorFFCC3D = KormiColors.warning;
  static Color color616161 = KormiColors.inkBody;
  static Color colorF3F3F5 = KormiColors.surfaceSunk;
  static Color color6D717F = KormiColors.inkMuted;
  static Color colorF0F0F0 = KormiColors.surfaceSunk;
  static Color colorFF0700 = KormiColors.danger;
  static Color color22C55E = KormiColors.success;
  static Color colorEEEEEE = KormiColors.border;
  static Color colorD1D5DC = KormiColors.borderStrong;
  static Color color2196F3 = KormiColors.info;
  static Color color339BC0 = KormiColors.info;
  static Color colorF9FAFB = KormiColors.surface;

  static Color appColor2551925185 = KormiColors.odoo;
}

class AssetImageConvert {
  static const AssetImage loginBgImage = AssetImage("assets/bgImage.png");
  static const AssetImage carImage = AssetImage("assets/fleet_car.png");
  static const AssetImage bikeImage = AssetImage("assets/fleet_bike.png");
  static const AssetImage emptyImage = AssetImage("assets/empty.jpg");
}

TextStyle monserratGoogleStyle({
  required double? fontSize,
  required FontWeight fontWeight,
  required Color color,
  required double? letterSpacing,
}) {
  return TextStyle(
    fontSize: fontSize,
    color: color,
    fontWeight: fontWeight,
    letterSpacing: letterSpacing,
  );
}

TextStyle myCustomStyle({
  required double? fontSize,
  required FontWeight fontWeight,
  required Color color,
  required double? letterSpacing,
}) {
  return TextStyle(
    fontFamily: 'Inter',
    fontSize: fontSize,
    color: color,
    fontWeight: fontWeight,
    letterSpacing: letterSpacing,
  );
}

void showSnackBarMessage({
  required BuildContext context,
  required String message,
  required Color backgroundColor,
}) {
  if (!context.mounted) return;

  ScaffoldMessenger.of(context).clearSnackBars();

  ScaffoldMessenger.of(context).showSnackBar(
    SnackBar(
      content: Text(message),
      backgroundColor: backgroundColor,
      duration: Duration(seconds: 2),
      behavior: SnackBarBehavior.floating,
      margin: const EdgeInsets.all(16),
    ),
  );
}

class ActivityTabs {
  static const int fuel = 0;
  static const int odometer = 1;
  static const int service = 2;
  static const int contract = 3;
}
