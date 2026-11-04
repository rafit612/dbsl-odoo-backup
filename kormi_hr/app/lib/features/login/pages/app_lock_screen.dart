import 'login_layout.dart';
import 'package:material_ui/material_ui.dart';
import 'package:kormi_hr/core/services/biometric_service.dart';

/// App lock screen that prompts for biometric authentication
/// Displayed when app is locked and biometric authentication is enabled
class AppLockScreen extends StatefulWidget {
  final VoidCallback? onAuthenticationSuccess;

  const AppLockScreen({super.key, this.onAuthenticationSuccess});

  @override
  State<AppLockScreen> createState() => _AppLockScreenState();
}

class _AppLockScreenState extends State<AppLockScreen> {
  bool _isAuthenticating = false;
  bool _authenticationFailed = false;
  String? _errorMessage;

  @override
  void initState() {
    super.initState();

    /// Authenticate immediately when screen loads
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _performAuthentication();
    });
  }

  Future<void> _performAuthentication() async {
    if (_isAuthenticating) return;

    setState(() {
      _isAuthenticating = true;
      _errorMessage = null;
    });

    try {
      /// Check if biometric is available first
      final isAvailable = await BiometricService.isBiometricAvailable();
      if (!isAvailable) {
        if (mounted) {
          setState(() {
            _isAuthenticating = false;
            _authenticationFailed = true;
            _errorMessage =
                'Biometric authentication is not available on this device. Please disable biometric lock in settings.';
          });
        }
        return;
      }

      final success = await BiometricService.authenticateWithBiometrics(
        reason: 'Unlock kormiDotHRM to continue',
      );

      if (mounted) {
        setState(() {
          _isAuthenticating = false;
        });

        if (success) {
          setState(() {
            _authenticationFailed = false;
            _errorMessage = null;
          });

          /// Call the callback to notify parent widget
          widget.onAuthenticationSuccess?.call();
        } else {
          setState(() {
            _authenticationFailed = true;
            _errorMessage =
                'Authentication failed or was cancelled. Please try again.';
          });
        }
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _isAuthenticating = false;
          _authenticationFailed = true;
          _errorMessage = 'Authentication error: ${e.toString()}';
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: false,
    child: LoginLayout(
      title: 'Your workspace is locked',
      subtitle: 'A moment of privacy. Unlock to pick up where you left off.',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Center(
            child: AnimatedContainer(
              duration: MediaQuery.disableAnimationsOf(context)
                  ? Duration.zero
                  : const Duration(milliseconds: 300),
              padding: EdgeInsets.all(_isAuthenticating ? 28 : 22),
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: Theme.of(context).colorScheme.primaryContainer,
                border: Border.all(
                  color: Theme.of(
                    context,
                  ).colorScheme.primary.withValues(alpha: 0.16),
                  width: 8,
                ),
              ),
              child: Icon(
                _authenticationFailed
                    ? Icons.lock_reset_rounded
                    : Icons.fingerprint_rounded,
                size: 64,
                color: Theme.of(context).colorScheme.primary,
              ),
            ),
          ),
          const SizedBox(height: 24),
          Text(
            _isAuthenticating
                ? 'Waiting for authentication…'
                : 'Use your fingerprint or face to unlock.',
            textAlign: TextAlign.center,
          ),
          const SizedBox(height: 20),
          LoginErrorDisplay(error: _errorMessage),
          LoginButton(
            text: _authenticationFailed ? 'Try again' : 'Unlock kormiDotHRM',
            isLoading: _isAuthenticating,
            onPressed: _performAuthentication,
          ),
        ],
      ),
    ),
  );
}
