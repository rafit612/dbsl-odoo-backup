import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:file_picker/file_picker.dart';
import '../../core/api/kormi_api.dart';
import '../../core/services/connectivity_service.dart';

class SuiteReportPage extends StatefulWidget {
  const SuiteReportPage({super.key});
  @override
  State<SuiteReportPage> createState() => _SuiteReportPageState();
}

class _SuiteReportPageState extends State<SuiteReportPage> {
  DateTimeRange _range = DateTimeRange(
    start: DateTime(DateTime.now().year, DateTime.now().month),
    end: DateTime.now(),
  );
  String _type = 'summary';
  bool _busy = false;
  String? _message;
  String _date(DateTime value) => value.toIso8601String().split('T').first;
  Future<void> _download() async {
    if (_busy) return;
    if (!ConnectivityService.instance.online.value) {
      setState(() => _message = 'Reconnect to generate a report.');
      return;
    }
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final result = await KormiApi.downloadSuiteReport(
        _date(_range.start),
        _date(_range.end),
        _type,
      );
      if (!result.ok) {
        throw StateError(result.message ?? 'Report is unavailable.');
      }
      final saved = await FilePicker.platform.saveFile(
        dialogTitle: 'Save attendance report',
        fileName: (result.data['filename'] as String).replaceAll(
          RegExp(r'[/\\]'),
          '_',
        ),
        bytes: base64Decode(result.data['content'] as String),
      );
      if (mounted) {
        setState(
          () => _message = saved == null ? 'Save cancelled.' : 'Report saved.',
        );
      }
    } catch (error) {
      if (mounted) setState(() => _message = error.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Attendance report')),
    body: ListView(
      padding: const EdgeInsets.all(24),
      children: [
        Text(
          'Export from your attendance suite',
          style: Theme.of(context).textTheme.headlineSmall,
        ),
        const SizedBox(height: 12),
        const Text('Only employees within your access scope are included.'),
        ListTile(
          contentPadding: EdgeInsets.zero,
          title: const Text('Date range'),
          subtitle: Text('${_date(_range.start)} – ${_date(_range.end)}'),
          trailing: const Icon(Icons.date_range),
          onTap: _busy
              ? null
              : () async {
                  final range = await showDateRangePicker(
                    context: context,
                    firstDate: DateTime(2000),
                    lastDate: DateTime.now(),
                    initialDateRange: _range,
                  );
                  if (range != null && mounted) setState(() => _range = range);
                },
        ),
        DropdownButtonFormField<String>(
          initialValue: _type,
          decoration: const InputDecoration(labelText: 'Report type'),
          items: const [
            DropdownMenuItem(value: 'summary', child: Text('Summary')),
            DropdownMenuItem(value: 'detailed', child: Text('Detailed')),
            DropdownMenuItem(value: 'anomaly', child: Text('Anomalies')),
            DropdownMenuItem(
              value: 'late_checkin',
              child: Text('Late check-ins'),
            ),
          ],
          onChanged: _busy ? null : (value) => setState(() => _type = value!),
        ),
        const SizedBox(height: 24),
        FilledButton.icon(
          onPressed: _busy ? null : _download,
          icon: const Icon(Icons.download_outlined),
          label: Text(_busy ? 'Generating…' : 'Download Excel'),
        ),
        if (_busy) const LinearProgressIndicator(),
        if (_message != null)
          Padding(
            padding: const EdgeInsets.only(top: 16),
            child: Text(_message!),
          ),
      ],
    ),
  );
}
