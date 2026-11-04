import 'login_layout.dart';
import 'package:url_launcher/url_launcher.dart';
import 'dart:async';
import 'package:material_ui/material_ui.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:hugeicons/hugeicons.dart';
import 'package:kormi_hr/core/services/reset_password_service.dart';
import 'package:kormi_hr/shared/widgets/loaders/loading_widget.dart';
import 'package:kormi_hr/core/const/app_colors.dart';

class ResetPasswordScreen extends StatefulWidget {
  final String? url;
  final String? database;

  const ResetPasswordScreen({super.key, this.url, this.database});

  @override
  State<ResetPasswordScreen> createState() => _ResetPasswordScreenState();
}

class _ResetPasswordScreenState extends State<ResetPasswordScreen>
    with TickerProviderStateMixin {
  final _formKey = GlobalKey<FormState>();
  final _emailController = TextEditingController();

  bool _isLoading = false;
  bool _shouldValidate = false;
  bool _emailHasError = false;
  String? _errorMessage;
  String? _successMessage;

  late AnimationController _successAnimationController;
  late Animation<double> _successFadeAnimation;
  late Animation<Offset> _successSlideAnimation;

  @override
  void initState() {
    super.initState();
    _successAnimationController = AnimationController(
      duration: const Duration(milliseconds: 600),
      vsync: this,
    );

    _successFadeAnimation = Tween<double>(begin: 0.0, end: 1.0).animate(
      CurvedAnimation(
        parent: _successAnimationController,
        curve: Curves.easeInOut,
      ),
    );

    _successSlideAnimation =
        Tween<Offset>(begin: const Offset(0.0, 0.3), end: Offset.zero).animate(
          CurvedAnimation(
            parent: _successAnimationController,
            curve: Curves.easeOutBack,
          ),
        );
  }

  @override
  void dispose() {
    _emailController.dispose();
    _successAnimationController.dispose();
    super.dispose();
  }

  Future<void> _sendResetEmail() async {
    FocusScope.of(context).unfocus();

    setState(() {
      _shouldValidate = true;
      _errorMessage = null;
      _successMessage = null;
    });

    final formValid = _formKey.currentState?.validate() ?? false;
    setState(() {
      _emailHasError =
          _emailController.text.trim().isEmpty ||
          !ResetPasswordService.isValidEmail(_emailController.text.trim());
    });

    if (!formValid) {
      await HapticFeedback.lightImpact();
      return;
    }

    setState(() {
      _isLoading = true;
    });

    try {
      final result = await ResetPasswordService.sendResetPasswordEmail(
        serverUrl: widget.url ?? '',
        database: widget.database ?? '',
        login: _emailController.text.trim(),
      );

      if (!mounted) return;

      if (result['success'] == true) {
        setState(() {
          _successMessage = result['message'];
          _errorMessage = null;
        });
        _successAnimationController.forward();
        await HapticFeedback.selectionClick();
      } else if (result['requiresWebView'] == true) {
        final server = Uri.parse(widget.url ?? '');
        final uri = server
            .resolve('/web/reset_password')
            .replace(queryParameters: {'db': widget.database ?? ''});
        final opened = await launchUrl(
          uri,
          mode: LaunchMode.externalApplication,
        );
        if (mounted)
          setState(
            () => _errorMessage = opened
                ? 'Complete the security check in your browser, then return here.'
                : 'Open your company’s password reset page in a browser to complete the security check.',
          );
      } else {
        setState(() {
          _errorMessage = result['message'];
          _successMessage = null;
        });
        await HapticFeedback.heavyImpact();
      }
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _errorMessage = 'An unexpected error occurred. Please try again.';
        _successMessage = null;
      });
      await HapticFeedback.heavyImpact();
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) => LoginLayout(
    title: _successMessage == null
        ? 'Forgot your password?'
        : 'Check your inbox',
    subtitle: _successMessage == null
        ? 'We’ll help you get back into your workplace.'
        : 'Follow the reset link, then come back to sign in.',
    backButton: const SizedBox.shrink(),
    child: _successMessage != null
        ? Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Icon(
                Icons.mark_email_read_outlined,
                size: 48,
                color: Theme.of(context).colorScheme.secondary,
              ),
              const SizedBox(height: 20),
              Text(_successMessage!, textAlign: TextAlign.center),
              const SizedBox(height: 24),
              LoginButton(
                text: 'Back to sign in',
                onPressed: () => Navigator.pop(context),
              ),
            ],
          )
        : Form(
            key: _formKey,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                TextFormField(
                  controller: _emailController,
                  keyboardType: TextInputType.emailAddress,
                  autofillHints: const [AutofillHints.email],
                  enabled: !_isLoading,
                  textInputAction: TextInputAction.done,
                  decoration: const InputDecoration(
                    labelText: 'Work email',
                    prefixIcon: Icon(Icons.alternate_email_rounded),
                  ),
                  validator: (value) =>
                      ResetPasswordService.isValidEmail(value?.trim() ?? '')
                      ? null
                      : 'Enter a valid email address.',
                  onFieldSubmitted: (_) {
                    if (!_isLoading) _sendResetEmail();
                  },
                ),
                const SizedBox(height: 16),
                LoginErrorDisplay(error: _errorMessage),
                LoginButton(
                  text: 'Send reset link',
                  isLoading: _isLoading,
                  onPressed: _sendResetEmail,
                ),
              ],
            ),
          ),
  );
}
