import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter_inappwebview/flutter_inappwebview.dart';
import 'package:file_picker/file_picker.dart';
import 'package:http/http.dart' as http;
import '../../core/services/odoo_session_manager.dart';
import '../../core/services/connectivity_service.dart';
import '../../core/models/appsession.dart';

/// Odoo's own forms retain installed-version workflows, rules and computation.
/// This workspace never substitutes sudo or a second administrative login.
class OdooWorkspacePage extends StatefulWidget {
  const OdooWorkspacePage({super.key, required this.entry});
  final Map<String, dynamic> entry;
  @override
  State<OdooWorkspacePage> createState() => _OdooWorkspacePageState();
}

class _OdooWorkspacePageState extends State<OdooWorkspacePage> {
  AppSessionData? _session;
  WebUri? _url;
  String? _error;
  InAppWebViewController? _controller;
  StreamSubscription<void>? _reconnect;
  @override
  void initState() {
    super.initState();
    _prepare();
    _reconnect = ConnectivityService.instance.onReconnected.listen(
      (_) => _controller?.reload(),
    );
  }

  Future<void> _prepare() async {
    try {
      final session = await OdooSessionManager.getCurrentSession();
      if (session == null) throw StateError('Please sign in again.');
      final base = Uri.parse(session.serverUrl);
      await CookieManager.instance().setCookie(
        url: WebUri(base.toString()),
        name: 'session_id',
        value: session.sessionId,
        path: '/',
        isHttpOnly: true,
        isSecure: base.scheme == 'https',
      );
      await CookieManager.instance().setCookie(
        url: WebUri(base.toString()),
        name: 'cids',
        value: '${session.companyId}',
        path: '/',
        isSecure: base.scheme == 'https',
      );
      final action = widget.entry['action_id'];
      final fragment = action != null
          ? 'action=$action'
          : 'model=${Uri.encodeComponent(widget.entry['model'])}&view_type=list';
      if (mounted) {
        setState(() {
          _session = session;
          _url = WebUri(
            base.resolve('/web').replace(fragment: fragment).toString(),
          );
        });
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => _error =
              'Unable to open the Odoo workspace. Please reconnect and sign in again.',
        );
      }
    }
  }

  bool _sameOrigin(Uri uri) {
    final base = Uri.parse(_session!.serverUrl);
    return uri.scheme == base.scheme &&
        uri.host == base.host &&
        uri.port == base.port;
  }

  Future<void> _download(WebUri url, String? name) async {
    if (!_sameOrigin(url)) return;
    try {
      final request = http.Request('GET', url)..followRedirects = false;
      request.headers['Cookie'] = 'session_id=${_session!.sessionId}';
      final response = await http.Response.fromStream(
        await request.send(),
      ).timeout(const Duration(seconds: 60));
      if (response.statusCode != 200) throw StateError('Download failed');
      await FilePicker.platform.saveFile(
        dialogTitle: 'Save report',
        fileName: (name ?? 'odoo-report.pdf').replaceAll(RegExp(r'[/\\]'), '_'),
        bytes: response.bodyBytes,
      );
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Report download failed. Please try again.'),
          ),
        );
      }
    }
  }

  @override
  void dispose() {
    _reconnect?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: Text(widget.entry['label']),
      actions: [
        IconButton(
          onPressed: () => _controller?.reload(),
          icon: const Icon(Icons.refresh),
        ),
      ],
    ),
    body: _error != null
        ? Center(child: Text(_error!))
        : _url == null
        ? const Center(child: CircularProgressIndicator())
        : InAppWebView(
            initialUrlRequest: URLRequest(url: _url),
            initialSettings: InAppWebViewSettings(
              useShouldOverrideUrlLoading: true,
              useOnDownloadStart: true,
            ),
            onWebViewCreated: (controller) => _controller = controller,
            shouldOverrideUrlLoading: (_, action) async =>
                action.request.url != null && _sameOrigin(action.request.url!)
                ? NavigationActionPolicy.ALLOW
                : NavigationActionPolicy.CANCEL,
            onDownloadStartRequest: (_, request) =>
                _download(request.url, request.suggestedFilename),
          ),
  );
}
