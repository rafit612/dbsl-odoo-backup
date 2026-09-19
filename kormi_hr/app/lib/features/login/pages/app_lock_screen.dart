import 'login_layout.dart';
import 'dart:async';
import 'package:flutter/material.dart';
import 'package:hugeicons/hugeicons.dart';
import 'package:flutter_svg/flutter_svg.dart';
import 'package:kormi_hr/core/services/biometric_service.dart';
import 'package:kormi_hr/core/const/app_colors.dart';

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
      title: 'Welcome back',
      subtitle: 'Unlock kormiDotHRM to continue your workday.',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Icon(
            Icons.fingerprint_rounded,
            size: 72,
            color: Theme.of(context).colorScheme.secondary,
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
