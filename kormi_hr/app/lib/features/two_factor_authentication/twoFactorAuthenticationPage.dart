import '../login/pages/login_layout.dart';
import 'package:flutter/services.dart';
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter_inappwebview/flutter_inappwebview.dart';
import 'package:hugeicons/hugeicons.dart';
import 'package:loading_animation_widget/loading_animation_widget.dart';
import 'package:kormi_hr/app/app_entry.dart';
import 'package:kormi_hr/core/services/odoo_session_manager.dart';
import 'package:kormi_hr/features/login/providers/login_provider.dart';
import 'package:kormi_hr/shared/providers/clear_provider.dart';

import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

enum LoginResult {
  success,
  twoFactorRequired,
  invalidCredentials,
  networkError,
}

enum LoginStatus { success, twoFactorEnabled, failed }

class TotpPage extends StatefulWidget {
  final String serverUrl;
  final String database;
  final String username;
  final String password;
  final String protocol;
  final bool addaccount;

  const TotpPage({
    super.key,
    required this.serverUrl,
    required this.database,
    required this.username,
    required this.password,
    required this.protocol,
    required this.addaccount,
  });

  @override
  State<TotpPage> createState() => _TotpPageState();
}

class _TotpPageState extends State<TotpPage> {
  InAppWebViewController? _webController;
  final _totpController = TextEditingController();
  String? _error;
  bool _loading = true;
  bool _verifying = false;
  bool _isButtonEnabled = false;
  final _formKey = GlobalKey<FormState>();
  bool _credentialsInjected = false;
  String? sessionId;
  final OdooSessionManager _commonStorageService = OdooSessionManager();

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return Scaffold(
      body: Stack(
        children: [
          Positioned.fill(
            child: Opacity(
              opacity: 0.0,
              child: InAppWebView(
                initialUrlRequest: URLRequest(
                  url: WebUri(
                    '${widget.serverUrl}/web/login?db=${widget.database}',
                  ),
                ),
                initialOptions: InAppWebViewGroupOptions(
                  crossPlatform: InAppWebViewOptions(
                    javaScriptEnabled: true,
                    cacheEnabled: false,
                    clearCache: true,
                    userAgent:
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
                  ),
                  android: AndroidInAppWebViewOptions(
                    useHybridComposition: true,
                    allowContentAccess: true,
                    allowFileAccess: true,
                    mixedContentMode:
                        AndroidMixedContentMode.MIXED_CONTENT_ALWAYS_ALLOW,
                    forceDark: AndroidForceDark.FORCE_DARK_AUTO,
                    disableDefaultErrorPage: true,
                  ),
                ),
                onWebViewCreated: (controller) {
                  _webController = controller;
                },
                onReceivedServerTrustAuthRequest:
                    (controller, challenge) async {
                      return ServerTrustAuthResponse(
                        action: ServerTrustAuthResponseAction.PROCEED,
                      );
                    },

                shouldOverrideUrlLoading: (controller, navigationAction) async {
                  return NavigationActionPolicy.ALLOW;
                },

                onLoadError: (controller, url, code, message) {},

                onReceivedError: (controller, request, errorResponse) {},
                onLoadStop: (controller, url) async {
                  final urlStr = url?.toString() ?? '';

                  if (urlStr.contains('/web/database/selector') ||
                      urlStr.contains('/web/database/manager')) {
                    await _handleDatabaseSelector();
                    return;
                  }

                  if (urlStr.contains('/web/login') && !_credentialsInjected) {
                    await Future.delayed(const Duration(milliseconds: 800));
                    await _injectCredentials();
                    return;
                  }

                  if (urlStr.contains('/web/login/totp') ||
                      urlStr.contains('totp_token')) {
                    if (mounted) {
                      setState(() {
                        _loading = false;
                      });
                    }
                    await Future.delayed(const Duration(milliseconds: 600));
                    await _focusTotpField();
                    return;
                  }

                  if (urlStr.contains('/web') && !urlStr.contains('login')) {
                    await _finalizeLogin();
                  }
                },
              ),
            ),
          ),
          LoginLayout(
            title: 'One more step',
            subtitle: 'Enter the six-digit code from your authenticator app.',
            backButton: const SizedBox.shrink(),
            child: _buildForm(),
          ),

          if (_loading)
            Container(
              color: isDark ? Colors.black54 : Colors.white70,
              child: Center(
                child: LoadingAnimationWidget.fourRotatingDots(
                  color: Theme.of(context).colorScheme.primary,
                  size: 60,
                ),
              ),
            ),
        ],
      ),
    );
  }

  Future<void> _submitTotp() async {
    if (_verifying || _webController == null) return;

    setState(() {
      _verifying = true;
      _error = null;
    });

    final totp = _totpController.text.trim();
    if (!RegExp(r'^\d{6}$').hasMatch(totp)) {
      setState(() {
        _error = 'Please enter a valid 6-digit code';
        _verifying = false;
      });
      return;
    }

    try {
      /// Inject TOTP and submit form
      await _webController!.evaluateJavascript(
        source:
            """
      (function() {
        const input = document.querySelector(
          'input[name="totp_token"], input[autocomplete="one-time-code"]'
        );
        if (!input) return 'input_not_found';

        input.focus();
        input.value = '$totp';
        input.dispatchEvent(new Event('input', { bubbles: true }));

        const trust = document.querySelector('input[name="trust_device"]');
        if (trust && !trust.checked) trust.click();

        const form = input.closest('form');
        if (form) form.submit();

        return 'submitted';
      })();
    """,
      );

      ///Wait briefly for server to respond (NO LONG POLLING)
      await Future.delayed(const Duration(milliseconds: 700));

      /// Check session cookie (REAL login signal)
      final currentUrl = await _webController!.getUrl();
      if (currentUrl == null) {
        throw Exception('Unable to read current URL');
      }

      final cookies = await CookieManager.instance().getCookies(
        url: currentUrl,
      );

      final sessionCookie = cookies.firstWhere(
        (c) => c.name == 'session_id' && c.value.isNotEmpty,
        orElse: () => Cookie(name: '', value: ''),
      );

      if (sessionCookie.value.isEmpty) {
        setState(() {
          _error = 'Invalid code or authentication failed';
        });
        return;
      }

      await _saveSessionData();

      /// Navigate IMMEDIATELY (don’t block UX)
      if (!mounted) return;

      if (widget.addaccount) {
        ClearProviders.clearAllProviders(context);
      }

      if (!mounted) return;

      Navigator.pushReplacement(
        context,
        MaterialPageRoute(builder: (_) => const AppEntry()),
      );

      /// Save session in background (non-blocking)
    } catch (e, st) {
      setState(() {
        _error = 'Authentication failed. Please try again.';
      });
    } finally {
      if (mounted) {
        setState(() => _verifying = false);
      }
    }
  }

  Future<void> _finalizeLogin() async {
    try {
      final result = await OdooSessionManager.loginAndSaveSession(
        serverUrl: widget.serverUrl,
        database: widget.database,
        userLogin: widget.username,
        password: widget.password,
      );

      if (!mounted) return;

      Navigator.pushReplacement(
        context,
        MaterialPageRoute(builder: (_) => const AppEntry()),
      );
    } catch (e) {
      setState(() {
        _error = 'Authentication failed. Please try again.';
      });
    }
  }

  Future<void> _saveUrlHistory({
    required String protocol,
    required String url,
    required String database,
    required String username,
  }) async {
    final prefs = await SharedPreferences.getInstance();
    List<String> history = prefs.getStringList('urlHistory') ?? [];

    String finalProtocol = protocol;
    String finalUrl = url.trim();

    if (finalUrl.startsWith('https://')) {
      finalProtocol = 'https://';
      finalUrl = finalUrl.replaceFirst('https://', '');
    } else if (finalUrl.startsWith('http://')) {
      finalProtocol = 'http://';
      finalUrl = finalUrl.replaceFirst('http://', '');
    }

    final entry = jsonEncode({
      'protocol': finalProtocol,
      'url': finalUrl,
      'db': database,
      'username': username,
    });

    history.removeWhere((e) {
      final d = jsonDecode(e);
      return d['url'] == finalUrl && d['protocol'] == finalProtocol;
    });

    history.insert(0, entry);
    await prefs.setStringList('urlHistory', history.take(10).toList());
  }

  Future<void> _saveSessionData() async {
    final currentUrl = await _webController!.getUrl();

    final cookies = await CookieManager.instance().getCookies(url: currentUrl!);
    final sessionCookie = cookies.firstWhere(
      (c) => c.name == 'session_id',
      orElse: () => Cookie(name: '', value: ''),
    );

    if (sessionCookie.value.isEmpty) {
      throw Exception('Session cookie missing');
    }

    sessionId = sessionCookie.value;

    final sessionInfo = await fetchSessionInfo(
      serverUrl: widget.serverUrl,
      database: widget.database,
      sessionId: sessionId!,
    );

    final prefs = await SharedPreferences.getInstance();

    await prefs.setString('sessionId', sessionId!);
    await prefs.setString('username', widget.username);
    await prefs.setString('url', widget.serverUrl);
    await prefs.setString('database', widget.database);
    await prefs.setBool('isLoggedIn', true);
    await prefs.setInt('loginTimestamp', DateTime.now().millisecondsSinceEpoch);

    await context.read<LoginProvider>().onLoginSuccessFromSession(
      sessionInfo,
      login: widget.username,
      password2: widget.password,
      serverUrls: widget.serverUrl,
      databses: widget.database,
      sessionId: sessionId!,
    );
  }

  Future<void> _injectCredentials() async {
    if (_credentialsInjected) return;

    final safeUser = jsonEncode(widget.username);
    final safePass = jsonEncode(widget.password);
    final safeDb = jsonEncode(widget.database);

    final result = await _webController?.evaluateJavascript(
      source:
          """
      (function() {
        const login = document.querySelector('input[name="login"], input[type="email"]');
        const password = document.querySelector('input[name="password"]');
        const db = document.querySelector('input[name="db"], select[name="db"]');
        const form = document.querySelector('form[action*="/web/login"]');

        if (!login || !password || !form) return "missing";

        login.value = $safeUser;
        password.value = $safePass;
        if (db) {
          if (db.tagName === 'INPUT') db.value = $safeDb;
          else db.value = $safeDb;
        }

        const btn = form.querySelector('button[type="submit"]');
        if (btn) btn.click();
        else form.requestSubmit();

        return "submitted";
      })();
    """,
    );

    if (result == "submitted") {
      _credentialsInjected = true;
    }
  }

  Future<void> _focusTotpField() async {
    await _webController?.evaluateJavascript(
      source: """
      const input = document.querySelector('input[name="totp_token"], input[autocomplete="one-time-code"]');
      if (input) {
        input.focus();
        input.select();
      }
    """,
    );
  }

  Future<void> _handleDatabaseSelector() async {
    await _webController?.evaluateJavascript(
      source:
          """
      const select = document.querySelector('select[name="db"]');
      if (select) {
        select.value = '${widget.database}';
        const btn = document.querySelector('button[type="submit"]');
        if (btn) btn.click();
      }
    """,
    );
  }

  Future<Map<String, dynamic>?> waitForSessionInfo() async {
    for (int i = 0; i < 10; i++) {
      final result = await _webController!.evaluateJavascript(
        source: """
        (function () {
          if (window.odoo && odoo.session_info) {
            return odoo.session_info;
          }
          return null;
        })();
      """,
      );

      if (result != null) {
        return Map<String, dynamic>.from(result);
      }

      await Future.delayed(const Duration(milliseconds: 500));
    }
    return null;
  }

  Future<void> _extractAndSaveSession() async {
    final currentUrl = await _webController?.getUrl();
    if (currentUrl == null) return;

    final cookies = await CookieManager.instance().getCookies(url: currentUrl);
    final sessionCookie = cookies.firstWhere(
      (c) => c.name == 'session_id',
      orElse: () => Cookie(name: 'session_id', value: ''),
    );

    if (sessionCookie.value.isEmpty) {
      setState(() => _error = "Login failed. Please try again.");
      return;
    }
  }

  Widget _buildForm() => Form(
    key: _formKey,
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        TextFormField(
          controller: _totpController,
          keyboardType: TextInputType.number,
          autofillHints: const [AutofillHints.oneTimeCode],
          inputFormatters: [
            FilteringTextInputFormatter.digitsOnly,
            LengthLimitingTextInputFormatter(6),
          ],
          textAlign: TextAlign.center,
          style: Theme.of(
            context,
          ).textTheme.headlineMedium?.copyWith(letterSpacing: 8),
          enabled: !_loading && !_verifying,
          textInputAction: TextInputAction.done,
          decoration: const InputDecoration(
            labelText: 'Authentication code',
            hintText: '000000',
          ),
          onChanged: (value) => setState(() {
            _isButtonEnabled = value.length == 6;
            _error = null;
          }),
          validator: (value) => RegExp(r'^\d{6}$').hasMatch(value ?? '')
              ? null
              : 'Enter all six digits.',
          onFieldSubmitted: (_) {
            if (!_loading && !_verifying && _isButtonEnabled) _submitTotp();
          },
        ),
        const SizedBox(height: 16),
        LoginErrorDisplay(error: _error),
        LoginButton(
          text: 'Verify and sign in',
          isLoading: _verifying,
          onPressed: !_loading && _isButtonEnabled ? _submitTotp : null,
        ),
      ],
    ),
  );

  Future<Map<String, dynamic>> fetchSessionInfo({
    required String serverUrl,
    required String database,
    required String sessionId,
  }) async {
    final uri = Uri.parse('$serverUrl/web/session/get_session_info');

    final response = await HttpClient().postUrl(uri).then((req) async {
      req.headers.set(HttpHeaders.cookieHeader, 'session_id=$sessionId');
      req.headers.set(HttpHeaders.contentTypeHeader, 'application/json');
      req.write(jsonEncode({'jsonrpc': '2.0', 'method': 'call', 'params': {}}));
      return await req.close();
    });

    final responseBody = await response.transform(utf8.decoder).join();
    final decoded = jsonDecode(responseBody);

    if (decoded['result'] == null) {
      throw Exception('Failed to fetch session info');
    }
    return Map<String, dynamic>.from(decoded['result']);
  }

  @override
  void dispose() {
    _webController?.dispose();
    _totpController.dispose();
    super.dispose();
  }
}
