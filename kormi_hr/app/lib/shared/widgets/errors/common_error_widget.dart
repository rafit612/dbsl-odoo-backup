import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:material_ui/material_ui.dart';
import 'package:lottie/lottie.dart';
import '../empty_state.dart';

/// Common error widget with Lottie animation for better UX
/// Can be used across the app for consistent error display
class CommonErrorWidget extends StatelessWidget {
  final String title;
  final String message;
  final VoidCallback? onRetry;
  final VoidCallback? onContactSupport;
  final ErrorType errorType;

  const CommonErrorWidget({
    super.key,
    required this.title,
    required this.message,
    this.onRetry,
    this.onContactSupport,
    this.errorType = ErrorType.general,
  });

  /// Factory for module not installed error
  factory CommonErrorWidget.moduleNotInstalled({
    required String moduleName,
    String? customMessage,
    VoidCallback? onRetry,
    VoidCallback? onContactSupport,
  }) {
    return CommonErrorWidget(
      title: 'Module Not Installed',
      message:
          customMessage ??
          'The $moduleName module is not installed on your Odoo server. '
              'This feature requires the module to be installed by your administrator.',
      errorType: ErrorType.moduleNotInstalled,
      onRetry: onRetry,
      onContactSupport: onContactSupport,
    );
  }

  /// Factory for network error
  factory CommonErrorWidget.networkError({
    String? customMessage,
    VoidCallback? onRetry,
  }) {
    return CommonErrorWidget(
      title: 'No Connection',
      message:
          customMessage ??
          'Unable to connect to the server. Please check your internet connection and try again.',
      errorType: ErrorType.network,
      onRetry: onRetry,
    );
  }

  /// Factory for server error
  factory CommonErrorWidget.serverError({
    String? customMessage,
    VoidCallback? onRetry,
  }) {
    return CommonErrorWidget(
      title: 'Server Error',
      message:
          customMessage ??
          'Something went wrong on the server. Please try again later.',
      errorType: ErrorType.server,
      onRetry: onRetry,
    );
  }

  /// Factory for no data error
  factory CommonErrorWidget.noData({
    String? customMessage,
    VoidCallback? onRetry,
  }) {
    return CommonErrorWidget(
      title: 'No Data',
      message: customMessage ?? 'No data available at the moment.',
      errorType: ErrorType.noData,
      onRetry: onRetry,
    );
  }

  @override
  Widget build(BuildContext context) {
    if (errorType == ErrorType.noData) {
      return EmptyState(
        title: title,
        subtitle: message,
        lottieAsset: _getAnimationAsset(),
      );
    }

    final theme = Theme.of(context);
    final config = _getErrorConfig();

    return Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(24.0),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            /// Lottie Animation
            SizedBox(width: 200, height: 200, child: _buildAnimation()),
            const SizedBox(height: 24),

            /// Title
            Text(
              title,
              style: theme.textTheme.headlineSmall?.copyWith(
                fontWeight: FontWeight.bold,
                color: theme.colorScheme.onSurface,
              ),
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 16),

            /// Message
            Container(
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                color: config.backgroundColor.withOpacity(0.1),
                borderRadius: BorderRadius.circular(16),
                border: Border.all(
                  color: config.borderColor.withOpacity(0.3),
                  width: 1,
                ),
              ),
              child: Column(
                children: [
                  Text(
                    message,
                    style: theme.textTheme.bodyLarge?.copyWith(
                      color: theme.colorScheme.onSurface,
                      height: 1.5,
                    ),
                    textAlign: TextAlign.center,
                  ),
                  if (config.showInfoBox) ...[
                    const SizedBox(height: 16),
                    Container(
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: KormiColors.info.withOpacity(0.1),
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: Row(
                        children: [
                          Icon(
                            Icons.info_outline,
                            size: 20,
                            color: KormiColors.info,
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Text(
                              config.infoText,
                              style: theme.textTheme.bodySmall?.copyWith(
                                color: KormiColors.info,
                                height: 1.4,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
                ],
              ),
            ),
            const SizedBox(height: 32),

            /// Action buttons
            Wrap(
              spacing: 12,
              runSpacing: 12,
              alignment: WrapAlignment.center,
              children: [
                if (onRetry != null)
                  OutlinedButton.icon(
                    onPressed: onRetry,
                    icon: const Icon(Icons.refresh, size: 20),
                    label: const Text('Retry'),
                    style: OutlinedButton.styleFrom(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 24,
                        vertical: 14,
                      ),
                      side: BorderSide(color: config.primaryColor),
                    ),
                  ),
                if (onContactSupport != null)
                  ElevatedButton.icon(
                    onPressed: onContactSupport,
                    icon: const Icon(Icons.support_agent, size: 20),
                    label: const Text('Contact Support'),
                    style: ElevatedButton.styleFrom(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 24,
                        vertical: 14,
                      ),
                      backgroundColor: config.primaryColor,
                      foregroundColor: Colors.white,
                    ),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildAnimation() {
    /// Kormi's own animations, bundled with the app: no call to an outside
    /// animation host, and they still show with no internet.
    final animationAsset = _getAnimationAsset();

    return Lottie.asset(
      animationAsset,
      fit: BoxFit.contain,
      repeat: true,
      errorBuilder: (context, error, stackTrace) {
        /// Fallback to icon if animation fails to load
        final config = _getErrorConfig();
        return Icon(config.fallbackIcon, size: 100, color: config.primaryColor);
      },
    );
  }

  String _getAnimationAsset() {
    switch (errorType) {
      case ErrorType.moduleNotInstalled:
        return 'assets/lotties/kormi/kormi_missing_module.json';
      case ErrorType.network:
        return 'assets/lotties/kormi/kormi_offline.json';
      case ErrorType.noData:
        return 'assets/lotties/kormi/kormi_empty.json';
      case ErrorType.server:
      case ErrorType.general:
      default:
        return 'assets/lotties/kormi/kormi_error.json';
    }
  }

  _ErrorConfig _getErrorConfig() {
    switch (errorType) {
      case ErrorType.moduleNotInstalled:
        return _ErrorConfig(
          primaryColor: KormiColors.warning,
          backgroundColor: KormiColors.warning,
          borderColor: KormiColors.warning,
          fallbackIcon: Icons.extension_off_rounded,
          showInfoBox: true,
          infoText:
              'Contact your administrator to install the required module.',
        );
      case ErrorType.network:
        return _ErrorConfig(
          primaryColor: KormiColors.info,
          backgroundColor: KormiColors.info,
          borderColor: KormiColors.info,
          fallbackIcon: Icons.wifi_off_rounded,
          showInfoBox: false,
          infoText: '',
        );
      case ErrorType.server:
        return _ErrorConfig(
          primaryColor: KormiColors.danger,
          backgroundColor: KormiColors.danger,
          borderColor: KormiColors.danger,
          fallbackIcon: Icons.cloud_off_rounded,
          showInfoBox: false,
          infoText: '',
        );
      case ErrorType.noData:
        return _ErrorConfig(
          primaryColor: KormiColors.inkBody,
          backgroundColor: KormiColors.inkFaint,
          borderColor: KormiColors.inkFaint,
          fallbackIcon: Icons.inbox_rounded,
          showInfoBox: false,
          infoText: '',
        );
      case ErrorType.general:
      default:
        return _ErrorConfig(
          primaryColor: KormiColors.danger,
          backgroundColor: KormiColors.danger,
          borderColor: KormiColors.danger,
          fallbackIcon: Icons.error_outline_rounded,
          showInfoBox: false,
          infoText: '',
        );
    }
  }
}

enum ErrorType { moduleNotInstalled, network, server, noData, general }

class _ErrorConfig {
  final Color primaryColor;
  final Color backgroundColor;
  final Color borderColor;
  final IconData fallbackIcon;
  final bool showInfoBox;
  final String infoText;

  _ErrorConfig({
    required this.primaryColor,
    required this.backgroundColor,
    required this.borderColor,
    required this.fallbackIcon,
    required this.showInfoBox,
    required this.infoText,
  });
}
