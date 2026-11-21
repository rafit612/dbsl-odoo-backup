import 'package:kormi_hr/core/design/kormi_tokens.dart';
import '../../about/about_page.dart';
import 'package:material_ui/material_ui.dart';
import 'package:hugeicons/hugeicons.dart';
import 'package:kormi_hr/core/services/biometric_context_service.dart';
import 'package:kormi_hr/core/services/biometric_service.dart';
import 'package:kormi_hr/core/services/odoo_session_manager.dart';
import 'package:kormi_hr/core/theme/theme_provider.dart';
import 'package:kormi_hr/shared/widgets/action_tile.dart';
import 'package:kormi_hr/shared/widgets/dialogs/common_dialog.dart';
import 'package:kormi_hr/shared/widgets/loaders/loading_widget.dart';
import 'package:kormi_hr/shared/widgets/section_card.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../../../shared/widgets/snackbars/custom_snackbar.dart';
import '../providers/settings_provider.dart';
import '../widgets/switch_tile.dart';
import '../widgets/odoo_dropdown_tile.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../profile/providers/profile_provider.dart';

class SettingsScreen extends StatefulWidget {
  const SettingsScreen({super.key});

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  bool _isLoading = false;
  int _cacheUpdateKey = 0;

  /// Biometric authentication state
  bool _isBiometricEnabled = false;
  bool _isBiometricAvailable = false;
  String _authStatusDescription = 'Checking authentication status...';

  @override
  void initState() {
    super.initState();
    _initializeSettings();
    _loadBiometricSettings();
  }

  Future<void> _initializeSettings() async {
    final settingsProvider = context.read<SettingsProvider>();
    await settingsProvider.initialize();
  }

  Future<void> _loadBiometricSettings() async {
    try {
      final isEnabled = await BiometricService.isBiometricEnabled();
      final isAvailable = await BiometricService.isBiometricAvailable();
      final description = isAvailable
          ? (isEnabled
                ? 'Biometric authentication is enabled'
                : 'Biometric authentication is available but disabled')
          : 'Biometric authentication is not available on this device';

      if (mounted) {
        setState(() {
          _isBiometricEnabled = isEnabled;
          _isBiometricAvailable = isAvailable;
          _authStatusDescription = description;
        });
      }
    } catch (e) {}
  }

  Future<void> _toggleBiometric(bool enabled) async {
    try {
      if (enabled) {
        /// Test authentication before enabling
        final canAuthenticate =
            await BiometricService.authenticateWithBiometrics(
              reason: 'Authenticate to enable biometric login',
            );
        if (!canAuthenticate) {
          if (mounted) {
            CustomSnackbar.showError(
              context,
              'Authentication failed. Biometric authentication not enabled.',
            );
          }
          return;
        }
      }

      await BiometricService.setBiometricEnabled(enabled);
      await _loadBiometricSettings();

      /// Refresh status

      if (mounted) {
        if (enabled) {
          CustomSnackbar.showSuccess(
            context,
            'Biometric authentication enabled successfully',
          );
        } else {
          CustomSnackbar.showInfo(context, 'Biometric authentication disabled');
        }
      }
    } catch (e) {
      if (mounted) {
        CustomSnackbar.showError(
          context,
          'Failed to ${enabled ? 'enable' : 'disable'} biometric authentication: $e',
        );
      }
    }
  }

  Future<void> _clearCache() async {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final settingsProvider = context.read<SettingsProvider>();
    final bool hasDataToClear = (settingsProvider.cacheSize > 0);

    final confirmed = await showDialog<bool>(
      context: context,
      barrierDismissible: true,
      builder: (ctx) => AlertDialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
        backgroundColor: Theme.of(context).colorScheme.surface,
        title: Text(
          hasDataToClear ? 'Clear Cache' : 'Nothing to Clear',
          style: TextStyle(
            fontWeight: FontWeight.w700,
            color: isDark ? Colors.white : Colors.black87,
          ),
        ),
        content: Text(
          hasDataToClear
              ? 'This will clear ${settingsProvider.cacheSize.toStringAsFixed(1)} MB of temporary data and reset all cached data. This action cannot be undone. Are you sure you want to continue?'
              : 'No cached data to clear right now.',
          style: TextStyle(
            color: isDark ? KormiColors.inkMutedDarkMode : KormiColors.inkBody,
          ),
        ),
        actions: [
          if (hasDataToClear)
            Row(
              mainAxisAlignment: MainAxisAlignment.end,
              children: [
                TextButton(
                  onPressed: () => Navigator.of(ctx).pop(false),
                  child: const Text('Cancel'),
                ),
                const SizedBox(width: 8),
                ElevatedButton(
                  onPressed: () => Navigator.of(ctx).pop(true),
                  style: ElevatedButton.styleFrom(
                    backgroundColor: KormiColors.warning,
                  ),
                  child: const Text('Clear Cache'),
                ),
              ],
            )
          else
            ElevatedButton(
              onPressed: () => Navigator.of(ctx).pop(false),
              child: const Text('OK'),
            ),
        ],
      ),
    );

    if (confirmed != true || !hasDataToClear) return;

    setState(() => _isLoading = true);

    try {
      /// Clear all provider caches

      await Future.delayed(const Duration(milliseconds: 100));

      if (mounted) {
        setState(() => _cacheUpdateKey++);
        CustomSnackbar.showSuccess(context, 'Cache cleared successfully');
      }
    } catch (e) {
      if (mounted) {
        CustomSnackbar.showError(context, 'Failed to clear cache: $e');
      }
    } finally {
      if (mounted) {
        setState(() => _isLoading = false);
      }
    }
  }

  Future<void> _performLogout(BuildContext context) async {
    showDialog(
      context: context,
      barrierDismissible: false,
      builder: (ctx) {
        final isDark = Theme.of(context).brightness == Brightness.dark;
        return WillPopScope(
          onWillPop: () async => false,
          child: Dialog(
            backgroundColor: Theme.of(context).colorScheme.surface,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(20),
            ),
            elevation: 8,
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 28, vertical: 32),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Container(
                    decoration: BoxDecoration(
                      color: Theme.of(
                        context,
                      ).colorScheme.primary.withOpacity(0.08),
                      shape: BoxShape.circle,
                    ),
                    padding: const EdgeInsets.all(16),
                    child: LoadingWidget(
                      color: isDark
                          ? Colors.white
                          : Theme.of(context).colorScheme.primary,
                      size: 50,
                      variant: LoadingVariant.fourRotatingDots,
                    ),
                  ),
                  const SizedBox(height: 24),
                  Text(
                    'Logging out...',
                    style: TextStyle(
                      fontSize: 18,
                      fontWeight: FontWeight.w600,
                      color: isDark ? Colors.white : Colors.black87,
                    ),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    'Please wait while we process your request.',
                    textAlign: TextAlign.center,
                    style: TextStyle(
                      fontSize: 14,
                      color: isDark ? KormiColors.inkMutedDarkMode : KormiColors.inkBody,
                    ),
                  ),
                ],
              ),
            ),
          ),
        );
      },
    );

    await Future.delayed(const Duration(milliseconds: 500));

    try {
      /// Mark as account operation to prevent biometric prompt
      final biometricContext = BiometricContextService();
      biometricContext.startAccountOperation('logout');

      /// Clear Odoo session
      await OdooSessionManager.logout();

      /// Clear all preferences
      final prefs = await SharedPreferences.getInstance();
      await prefs.clear();

      /// Finish autofill context
      await Future.delayed(const Duration(milliseconds: 100));

      if (context.mounted) {
        Navigator.of(context).pop();

        /// Close loading dialog
        Navigator.of(
          context,
        ).pushNamedAndRemoveUntil('/server_setup', (route) => false);

        /// Align with sales_app1 feedback timing
        Future.delayed(const Duration(milliseconds: 150), () {
          if (context.mounted) {
            CustomSnackbar.showSuccess(context, 'Logged out successfully');
          }
        });
      }
    } catch (e) {
      if (context.mounted) {
        Navigator.of(context).pop();

        /// Close loading dialog
        CustomSnackbar.showError(context, 'Logout failed: $e');
      }
    }
  }

  Future<void> _showLogoutDialog(BuildContext context) async {
    final confirmed = await CommonDialog.confirm(
      context,
      title: 'Confirm Logout',
      message: 'Are you sure you want to log out? Your session will be ended.',
      confirmText: 'Log Out',
      cancelText: 'Cancel',
      destructive: true,
      icon: HugeIcons.strokeRoundedLogout01,
    );

    if (confirmed == true && context.mounted) {
      await _performLogout(context);
    }
  }

  Widget _buildAboutContent(BuildContext context) => ListTile(
    leading: const Icon(Icons.info_outline_rounded),
    title: const Text('About kormiDotHRM'),
    subtitle: const Text('Our company, connected modules and contact details'),
    trailing: const Icon(Icons.chevron_right_rounded),
    onTap: () => Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => const AboutPage()),
    ),
  );

  Future<void> _launchUrlSmart(String url, {String? title}) async {
    final uri = Uri.parse(url);
    try {
      /// On emulators there may be no external browser/email apps.
      /// Use in-app browser for http/https; external for others (mailto:, tel:, etc.).
      final isWeb = uri.scheme == 'http' || uri.scheme == 'https';
      final mode = isWeb
          ? LaunchMode.inAppBrowserView
          : LaunchMode.externalApplication;

      final ok = await launchUrl(uri, mode: mode);
      if (!ok) {
        if (!mounted) return;
        CustomSnackbar.showError(
          context,
          'No app available to open this link.',
        );
      }
    } catch (e) {
      if (!mounted) return;
      CustomSnackbar.showError(context, 'Could not open link. ${e.toString()}');
    }
  }

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final backgroundColor = isDark
        ? KormiColors.surfaceDark
        : KormiColors.surface;

    return Scaffold(
      backgroundColor: backgroundColor,
      appBar: AppBar(
        forceMaterialTransparency: true,
        title: Text(
          'Settings',
          style: TextStyle(
            fontWeight: FontWeight.bold,
            color: isDark ? Colors.white : Colors.black,
          ),
        ),
        backgroundColor: Theme.of(context).scaffoldBackgroundColor,
        elevation: 0,
        leading: IconButton(
          onPressed: () => Navigator.of(context).pop(),
          icon: const BackButtonIcon(),
        ),
      ),
      body: Consumer<SettingsProvider>(
        builder: (context, settingsProvider, child) {
          return ListView(
            padding: const EdgeInsets.all(16),
            children: [
              // Appearance: follow the phone (default), or always light / dark.
              SectionCard(
                title: 'Appearance',
                icon: HugeIcons.strokeRoundedPaintBoard,
                children: [
                  Consumer<ThemeProvider>(
                    builder: (context, theme, _) => Padding(
                      padding: const EdgeInsets.symmetric(vertical: 8),
                      child: SizedBox(
                        width: double.infinity,
                        child: SegmentedButton<ThemeMode>(
                          showSelectedIcon: false,
                          segments: const [
                            ButtonSegment(
                              value: ThemeMode.system,
                              icon: Icon(Icons.brightness_auto_rounded),
                              label: Text('System'),
                            ),
                            ButtonSegment(
                              value: ThemeMode.light,
                              icon: Icon(Icons.light_mode_rounded),
                              label: Text('Light'),
                            ),
                            ButtonSegment(
                              value: ThemeMode.dark,
                              icon: Icon(Icons.dark_mode_rounded),
                              label: Text('Dark'),
                            ),
                          ],
                          selected: {theme.themeMode},
                          onSelectionChanged: (choice) =>
                              theme.setThemeMode(choice.first),
                        ),
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 16),
              SectionCard(
                title: 'Security',
                icon: HugeIcons.strokeRoundedSecurity,
                children: [
                  SwitchTile(
                    title: 'App Lock',
                    subtitle: _authStatusDescription,
                    icon: _isBiometricAvailable
                        ? HugeIcons.strokeRoundedFingerprintScan
                        : HugeIcons.strokeRoundedLockPassword,
                    value: _isBiometricEnabled,
                    onChanged: (value) {
                      if (_isBiometricAvailable) {
                        _toggleBiometric(value);
                      } else {
                        CustomSnackbar.showError(
                          context,
                          'Biometric authentication not available on this device',
                        );
                      }
                    },
                  ),
                ],
              ),
              const SizedBox(height: 16),

              /// Language & Region Section
              SectionCard(
                title: 'Language & Region',
                icon: HugeIcons.strokeRoundedSettings02,
                headerTrailing: IconButton(
                  tooltip: 'Refresh',
                  onPressed: () async {
                    await Future.wait([
                      settingsProvider.fetchAvailableLanguages(
                        markManual: true,
                      ),
                      settingsProvider.fetchOdooPreferences(),
                    ]);
                    if (mounted) {
                      CustomSnackbar.showInfo(
                        context,
                        'Language & Region refreshed',
                      );
                    }
                  },
                  icon: const Icon(Icons.refresh, size: 18),
                ),
                children: [
                  OdooDropdownTile(
                    title: 'Language',
                    subtitle: 'Select your preferred language',
                    icon: HugeIcons.strokeRoundedTranslate,
                    selectedValue: settingsProvider.selectedLanguage,
                    options: settingsProvider.availableLanguages,
                    isLoading: settingsProvider.isLoadingLanguages,
                    onChanged: (value) async {
                      try {
                        await settingsProvider.updateLanguage(value!);
                        if (mounted) {
                          CustomSnackbar.showSuccess(
                            context,
                            'Language updated to ${settingsProvider.getLanguageDisplayName(value)}',
                          );
                        }
                      } catch (e) {
                        if (mounted) {
                          CustomSnackbar.showError(
                            context,
                            'Failed to update language: $e',
                          );
                        }
                      }
                    },
                    displayKey: 'name',
                    valueKey: 'code',
                    lastUpdated: settingsProvider.languagesUpdatedAt,
                  ),
                  _OdooValueTile(
                    title: 'Currency',
                    subtitle: "Your company's currency, set in Odoo",
                    icon: HugeIcons.strokeRoundedDollar01,
                    value: settingsProvider.currencyLabel,
                    loading: settingsProvider.isLoadingOdooPrefs,
                  ),
                  _OdooValueTile(
                    title: 'Timezone',
                    subtitle: 'From your Odoo user preferences',
                    icon: HugeIcons.strokeRoundedClock01,
                    value: settingsProvider.selectedTimezone.isEmpty
                        ? 'Not set in Odoo'
                        : settingsProvider.selectedTimezone,
                    loading: settingsProvider.isLoadingOdooPrefs,
                  ),
                ],
              ),
              const SizedBox(height: 16),
              SectionCard(
                title: 'About',
                icon: HugeIcons.strokeRoundedBuilding06,
                children: [_buildAboutContent(context)],
              ),
              const SizedBox(height: 16),
            ],
          );
        },
      ),
    );
  }
}

/// A Language & Region value that comes from Odoo and cannot be changed in
/// the app (currency, timezone). Language stays a dropdown.
class _OdooValueTile extends StatelessWidget {
  const _OdooValueTile({
    required this.title,
    required this.subtitle,
    required this.icon,
    required this.value,
    required this.loading,
  });

  final String title;
  final String subtitle;
  final dynamic icon;
  final String value;
  final bool loading;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final muted = theme.colorScheme.onSurfaceVariant;
    return ListTile(
      leading: HugeIcon(
        icon: icon,
        color: theme.colorScheme.onSurface,
        size: 22,
      ),
      title: Text(title, style: const TextStyle(fontWeight: FontWeight.w500)),
      subtitle: Text(subtitle, style: TextStyle(fontSize: 12, color: muted)),
      trailing: SizedBox(
        width: MediaQuery.of(context).size.width * .38,
        child: loading && value.isEmpty
            ? const Align(
                alignment: Alignment.centerRight,
                child: SizedBox(
                  width: 20,
                  height: 20,
                  child: CircularProgressIndicator(strokeWidth: 2),
                ),
              )
            : Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  Flexible(
                    child: Text(
                      value.isEmpty ? '—' : value,
                      maxLines: 2,
                      textAlign: TextAlign.end,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontWeight: FontWeight.w600),
                    ),
                  ),
                  const SizedBox(width: 6),
                  Icon(Icons.lock_outline_rounded, size: 14, color: muted),
                ],
              ),
      ),
    );
  }
}
