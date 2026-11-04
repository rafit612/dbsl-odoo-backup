import 'dart:convert';
import 'dart:io';

// flutter_markdown_plus still styles from the legacy Material theme, which
// MaterialUiCompatibilityBridge in main.dart provides.
import 'package:flutter/material.dart' as legacy show Theme;
import 'package:material_ui/material_ui.dart';
import 'package:flutter_markdown_plus/flutter_markdown_plus.dart';
import 'package:intl/intl.dart';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';

import '../../core/design/kormi_widgets.dart';
import 'ai_features.dart';

/// A monthly HR report written by the AI from the app's own numbers:
/// people, attendance, time off, expenses, and a few suggestions. Shared
/// as a PDF (when the server can make one) or as text.
class AiReportPage extends StatefulWidget {
  const AiReportPage({super.key});

  @override
  State<AiReportPage> createState() => _AiReportPageState();
}

class _AiReportPageState extends State<AiReportPage> {
  late final List<DateTime> _months = [
    for (var i = 1; i <= 12; i++)
      DateTime(DateTime.now().year, DateTime.now().month - i),
  ];
  late DateTime _month = _months.first;
  bool _busy = false;
  bool _failed = false;
  String? _markdown;
  String? _pdf;

  Future<void> _generate() async {
    setState(() {
      _busy = true;
      _failed = false;
      _markdown = null;
      _pdf = null;
    });
    final data = await aiFeatureCall('report', '/ai/report', {
      'month': DateFormat('yyyy-MM').format(_month),
      'language': aiLanguage(context),
      'pdf': true,
    });
    if (!mounted) return;
    setState(() {
      _busy = false;
      _failed = data == null;
      _markdown = data == null ? null : '${data['markdown'] ?? ''}';
      _pdf = data?['pdf'] as String?;
    });
  }

  Future<void> _share() async {
    final label = DateFormat('MMMM yyyy').format(_month);
    if (_pdf != null && _pdf!.isNotEmpty) {
      final dir = await getTemporaryDirectory();
      final file = File(
        '${dir.path}/HR report ${DateFormat('yyyy-MM').format(_month)}.pdf',
      );
      await file.writeAsBytes(base64Decode(_pdf!));
      await SharePlus.instance.share(
        ShareParams(
          files: [XFile(file.path, mimeType: 'application/pdf')],
          subject: 'HR report — $label',
        ),
      );
    } else {
      await SharePlus.instance.share(
        ShareParams(text: _markdown ?? '', subject: 'HR report — $label'),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Monthly HR report'),
        actions: [
          if (_markdown != null)
            IconButton(
              tooltip: _pdf != null ? 'Share PDF' : 'Share',
              icon: const Icon(Icons.ios_share_rounded),
              onPressed: _share,
            ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
        children: [
          Row(
            children: [
              Expanded(
                child: DropdownButtonFormField<DateTime>(
                  initialValue: _month,
                  decoration: const InputDecoration(labelText: 'Month'),
                  items: [
                    for (final m in _months)
                      DropdownMenuItem(
                        value: m,
                        child: Text(DateFormat('MMMM yyyy').format(m)),
                      ),
                  ],
                  onChanged: (m) => setState(() => _month = m ?? _month),
                ),
              ),
              const SizedBox(width: 12),
              FilledButton.icon(
                onPressed: _busy ? null : _generate,
                icon: _busy
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.auto_awesome_rounded),
                label: Text(_busy ? 'Writing…' : 'Write'),
              ),
            ],
          ),
          const SizedBox(height: 16),
          if (_failed)
            const KormiEmpty(
              icon: Icons.hourglass_empty_rounded,
              title: 'Not available right now',
              body: 'The AI cannot write the report at the moment. Try later.',
            ),
          if (_markdown == null && !_busy && !_failed)
            Text(
              'Pick a month and tap Write: a short report of people, '
              'attendance, time off and expenses, from your own Odoo data.',
              style: theme.textTheme.bodyMedium,
            ),
          if (_markdown != null)
            MarkdownBody(
              data: _markdown!,
              selectable: true,
              styleSheet: MarkdownStyleSheet.fromTheme(legacy.Theme.of(context)).copyWith(
                tableBorder: TableBorder.all(
                  color: theme.colorScheme.outlineVariant,
                ),
                tableCellsPadding: const EdgeInsets.all(6),
              ),
            ),
        ],
      ),
    );
  }
}
