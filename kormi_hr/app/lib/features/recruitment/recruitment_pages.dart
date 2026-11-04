import 'dart:convert';
import 'dart:io';

import 'package:material_ui/material_ui.dart';
import 'package:open_filex/open_filex.dart';
import 'package:path_provider/path_provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/api/kormi_api.dart';
import '../../core/api/kormi_plane.dart';
import '../../core/design/kormi_tokens.dart';
import '../../core/design/kormi_widgets.dart';
import '../../core/utils/kormi_time.dart';
import '../ai/ai_features.dart';

/// Recruitment for internal users: job positions, applications by stage, an
/// application with its CVs, stage moves, evaluation stars and notes.
///
/// Everything goes through `/kormi/api/v1/recruitment/*`, which runs with the
/// person's own Odoo rights (Interviewer / Officer / Manager) and hides the
/// differences between Odoo 18, 19 and 19.5.

String? _name(Object? ref) => ref is Map ? '${ref['name'] ?? ''}' : null;

String _size(Object? bytes) {
  final b = bytes is num ? bytes.toDouble() : 0.0;
  if (b >= 1024 * 1024) return '${(b / 1024 / 1024).toStringAsFixed(1)} MB';
  if (b >= 1024) return '${(b / 1024).toStringAsFixed(0)} KB';
  return '${b.toStringAsFixed(0)} B';
}

(String, KormiTone) _status(Object? status) => switch (status) {
  'hired' => ('Hired', KormiTone.success),
  'refused' => ('Refused', KormiTone.danger),
  'archived' => ('Archived', KormiTone.neutral),
  _ => ('In progress', KormiTone.info),
};

class _Stars extends StatelessWidget {
  const _Stars({required this.value, this.onChanged, this.size = 18});

  final int value;
  final ValueChanged<int>? onChanged;
  final double size;

  @override
  Widget build(BuildContext context) => Row(
    mainAxisSize: MainAxisSize.min,
    children: [
      for (var i = 1; i <= 3; i++)
        InkWell(
          customBorder: const CircleBorder(),
          onTap: onChanged == null
              ? null
              : () => onChanged!(value == i ? 0 : i),
          child: Padding(
            padding: EdgeInsets.all(onChanged == null ? 0 : 6),
            child: Icon(
              i <= value ? Icons.star_rounded : Icons.star_border_rounded,
              size: size,
              color: i <= value
                  ? const Color(0xFFF2A900)
                  : Theme.of(context).colorScheme.outline,
            ),
          ),
        ),
    ],
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// Job positions
// ─────────────────────────────────────────────────────────────────────────────

class RecruitmentJobsPage extends StatefulWidget {
  const RecruitmentJobsPage({super.key});

  @override
  State<RecruitmentJobsPage> createState() => _RecruitmentJobsPageState();
}

class _RecruitmentJobsPageState extends State<RecruitmentJobsPage> {
  late Future<KormiResult> _future = KormiApi.recruitmentJobs();

  Future<void> _reload() async {
    setState(() {
      _future = KormiApi.recruitmentJobs();
    });
    await _future;
  }

  void _open({int? jobId, required String title}) async {
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => RecruitmentApplicationsPage(jobId: jobId, title: title),
      ),
    );
    if (mounted) _reload();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Recruitment')),
    body: FutureBuilder<KormiResult>(
      future: _future,
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        final result = snapshot.data!;
        if (!result.ok) {
          return KormiEmpty(
            icon: Icons.person_search_outlined,
            title: 'Recruitment unavailable',
            body: result.displayMessage,
          );
        }
        final jobs = result.records;
        return RefreshIndicator(
          onRefresh: _reload,
          child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
            physics: const AlwaysScrollableScrollPhysics(),
            children: [
              KormiCard(
                onTap: () => _open(title: 'All applications'),
                child: const ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: Icon(Icons.inbox_outlined),
                  title: Text('All applications'),
                  subtitle: Text('Every job position in one list'),
                  trailing: Icon(Icons.chevron_right_rounded),
                ),
              ),
              const SizedBox(height: KormiSpace.md),
              if (jobs.isEmpty)
                const KormiEmpty(
                  icon: Icons.work_outline,
                  title: 'No job positions',
                  body: 'Job positions from Odoo Recruitment appear here.',
                ),
              for (final job in jobs) ...[
                _JobCard(
                  job: job,
                  onTap: () => _open(
                    jobId: (job['id'] as num).toInt(),
                    title: '${job['name']}',
                  ),
                ),
                const SizedBox(height: KormiSpace.sm),
              ],
            ],
          ),
        );
      },
    ),
  );
}

class _JobCard extends StatelessWidget {
  const _JobCard({required this.job, required this.onTap});

  final Map<String, Object?> job;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final published = job['published'];
    final sub = [
      _name(job['department']),
      _name(job['recruiter']),
    ].where((v) => v != null && v.isNotEmpty).join(' · ');
    Widget metric(String label, Object? value, {bool strong = false}) =>
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                '${value ?? 0}',
                style: theme.textTheme.titleLarge?.copyWith(
                  color: strong ? theme.colorScheme.primary : null,
                  fontWeight: FontWeight.w700,
                ),
              ),
              Text(label, style: theme.textTheme.bodySmall),
            ],
          ),
        );
    return KormiCard(
      onTap: onTap,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              if (job['favorite'] == true)
                const Padding(
                  padding: EdgeInsets.only(right: 6),
                  child: Icon(
                    Icons.star_rounded,
                    size: 18,
                    color: Color(0xFFF2A900),
                  ),
                ),
              Expanded(
                child: Text(
                  '${job['name']}',
                  style: theme.textTheme.titleMedium,
                ),
              ),
              if (published is bool)
                KormiStatusPill(
                  label: published ? 'Published' : 'Not published',
                  tone: published ? KormiTone.success : KormiTone.neutral,
                ),
            ],
          ),
          if (sub.isNotEmpty) ...[
            const SizedBox(height: 2),
            Text(sub, style: theme.textTheme.bodySmall),
          ],
          const SizedBox(height: KormiSpace.sm),
          Row(
            children: [
              metric('New', job['new_applications'], strong: true),
              metric('Applications', job['applications']),
              metric('To recruit', job['to_recruit']),
              metric('Hired', job['hired']),
            ],
          ),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Applications of a job (or all), by stage
// ─────────────────────────────────────────────────────────────────────────────

class RecruitmentApplicationsPage extends StatefulWidget {
  const RecruitmentApplicationsPage({
    super.key,
    this.jobId,
    required this.title,
  });

  final int? jobId;
  final String title;

  @override
  State<RecruitmentApplicationsPage> createState() =>
      _RecruitmentApplicationsPageState();
}

class _RecruitmentApplicationsPageState
    extends State<RecruitmentApplicationsPage> {
  final _search = TextEditingController();
  List<Map<String, Object?>> _records = [];
  List<Map<String, Object?>> _stages = [];
  int? _stageId;
  int _total = 0;
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  Future<void> _load({bool more = false}) async {
    setState(() {
      _loading = true;
      _error = null;
    });
    final result = await KormiApi.recruitmentApplications(
      jobId: widget.jobId,
      stageId: _stageId,
      search: _search.text,
      offset: more ? _records.length : 0,
    );
    if (!mounted) return;
    setState(() {
      _loading = false;
      if (!result.ok) {
        _error = result.displayMessage;
        return;
      }
      _records = [...(more ? _records : const []), ...result.records];
      _total = (result.data['total'] as num? ?? 0).toInt();
      _stages = ((result.data['stages'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => Map<String, Object?>.from(e))
          .toList();
    });
  }

  Future<void> _open(Map<String, Object?> row) async {
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) =>
            RecruitmentApplicantPage(applicantId: (row['id'] as num).toInt()),
      ),
    );
    if (mounted) _load();
  }

  @override
  Widget build(BuildContext context) {
    final allCount = _stages.fold<int>(
      0,
      (sum, s) => sum + ((s['count'] as num?) ?? 0).toInt(),
    );
    return Scaffold(
      appBar: AppBar(title: Text(widget.title)),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
            child: TextField(
              controller: _search,
              textInputAction: TextInputAction.search,
              onSubmitted: (_) => _load(),
              decoration: InputDecoration(
                hintText: 'Search by name or e-mail',
                prefixIcon: const Icon(Icons.search_rounded),
                suffixIcon: _search.text.isEmpty
                    ? null
                    : IconButton(
                        tooltip: 'Clear search',
                        icon: const Icon(Icons.close_rounded),
                        onPressed: () {
                          _search.clear();
                          _load();
                        },
                      ),
              ),
            ),
          ),
          SizedBox(
            height: 44,
            child: ListView(
              scrollDirection: Axis.horizontal,
              padding: const EdgeInsets.symmetric(horizontal: 16),
              children: [
                Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ChoiceChip(
                    label: Text('All ($allCount)'),
                    selected: _stageId == null,
                    onSelected: (_) {
                      _stageId = null;
                      _load();
                    },
                  ),
                ),
                for (final stage in _stages)
                  Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text('${stage['name']} (${stage['count'] ?? 0})'),
                      selected: _stageId == stage['id'],
                      onSelected: (_) {
                        _stageId = (stage['id'] as num).toInt();
                        _load();
                      },
                    ),
                  ),
              ],
            ),
          ),
          if (_loading) const LinearProgressIndicator(minHeight: 2),
          Expanded(child: _list()),
        ],
      ),
    );
  }

  Widget _list() {
    if (_error != null) {
      return KormiEmpty(
        icon: Icons.error_outline_rounded,
        title: 'Could not load applications',
        body: _error!,
      );
    }
    if (!_loading && _records.isEmpty) {
      return const KormiEmpty(
        icon: Icons.inbox_outlined,
        title: 'No applications here',
        body: 'Applications in this stage appear here.',
      );
    }
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView.separated(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
        physics: const AlwaysScrollableScrollPhysics(),
        itemCount: _records.length + (_records.length < _total ? 1 : 0),
        separatorBuilder: (_, _) => const SizedBox(height: KormiSpace.sm),
        itemBuilder: (context, i) {
          if (i == _records.length) {
            return Center(
              child: TextButton(
                onPressed: _loading ? null : () => _load(more: true),
                child: Text('Load more (${_total - _records.length} left)'),
              ),
            );
          }
          return _ApplicantCard(
            row: _records[i],
            showJob: widget.jobId == null,
            onTap: () => _open(_records[i]),
          );
        },
      ),
    );
  }
}

class _ApplicantCard extends StatelessWidget {
  const _ApplicantCard({
    required this.row,
    required this.showJob,
    required this.onTap,
  });

  final Map<String, Object?> row;
  final bool showJob;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final (label, tone) = _status(row['status']);
    final applied = kormiParseOdoo(row['applied_on']);
    final files = (row['attachments'] as num? ?? 0).toInt();
    return KormiCard(
      onTap: onTap,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  '${row['name']}',
                  style: theme.textTheme.titleMedium,
                ),
              ),
              _Stars(value: (row['priority'] as num? ?? 0).toInt()),
            ],
          ),
          const SizedBox(height: 2),
          Text(
            [
              if (showJob) _name(row['job']),
              _name(row['stage']),
              row['email'],
            ].where((v) => v != null && '$v'.isNotEmpty).join(' · '),
            style: theme.textTheme.bodySmall,
          ),
          const SizedBox(height: KormiSpace.xs),
          Row(
            children: [
              KormiStatusPill(label: label, tone: tone),
              const SizedBox(width: KormiSpace.xs),
              if (files > 0) ...[
                Icon(
                  Icons.attach_file_rounded,
                  size: 16,
                  color: theme.colorScheme.onSurfaceVariant,
                ),
                Text('$files', style: theme.textTheme.bodySmall),
              ],
              const Spacer(),
              if (applied != null)
                Text(
                  kormiShortDateTime(applied),
                  style: theme.textTheme.bodySmall,
                ),
            ],
          ),
        ],
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// One application
// ─────────────────────────────────────────────────────────────────────────────

class RecruitmentApplicantPage extends StatefulWidget {
  const RecruitmentApplicantPage({super.key, required this.applicantId});

  final int applicantId;

  @override
  State<RecruitmentApplicantPage> createState() =>
      _RecruitmentApplicantPageState();
}

class _RecruitmentApplicantPageState extends State<RecruitmentApplicantPage> {
  Map<String, Object?>? _data;
  String? _error;
  bool _busy = false;
  int? _openingFile;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final result = await KormiApi.recruitmentApplicant(widget.applicantId);
    if (!mounted) return;
    setState(() {
      _data = result.ok ? result.data : null;
      _error = result.ok ? null : result.displayMessage;
    });
  }

  void _say(String message) => ScaffoldMessenger.of(
    context,
  ).showSnackBar(SnackBar(content: Text(message)));

  Future<void> _move(Map<String, Object?> stage) async {
    final name = '${stage['name']}';
    final ok = await showDialog<bool>(
      context: context,
      builder: (dialog) => AlertDialog(
        title: Text('Move to $name?'),
        content: Text('${_data?['name']} will be moved to "$name" in Odoo.'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialog, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(dialog, true),
            child: const Text('Move'),
          ),
        ],
      ),
    );
    if (ok != true) return;
    setState(() => _busy = true);
    final result = await KormiApi.recruitmentMove(
      widget.applicantId,
      (stage['id'] as num).toInt(),
    );
    if (!mounted) return;
    setState(() => _busy = false);
    if (!result.ok) return _say(result.displayMessage);
    _say('Moved to $name');
    _load();
  }

  Future<void> _stars(int value) async {
    final previous = _data?['priority'];
    setState(() => _data = {...?_data, 'priority': value});
    final result = await KormiApi.recruitmentPriority(
      widget.applicantId,
      value,
    );
    if (!mounted) return;
    if (!result.ok) {
      setState(() => _data = {...?_data, 'priority': previous});
      _say(result.displayMessage);
    }
  }

  Future<void> _note() async {
    final text = await showDialog<String>(
      context: context,
      builder: (_) => const _NoteDialog(),
    );
    if (text == null || text.trim().isEmpty) return;
    final result = await KormiApi.recruitmentNote(
      widget.applicantId,
      text.trim(),
    );
    if (!mounted) return;
    if (!result.ok) return _say(result.displayMessage);
    _say('Note added');
    _load();
  }

  /// Fetch the file, keep it in the app's temporary folder and hand it to
  /// the phone's own viewer (PDF, Word, image…).
  Future<void> _openFile(Map<String, Object?> file) async {
    final id = (file['id'] as num).toInt();
    setState(() => _openingFile = id);
    try {
      final result = await KormiApi.recruitmentAttachment(id);
      if (!result.ok) return _say(result.displayMessage);
      final bytes = base64Decode('${result.data['content'] ?? ''}');
      final safe = '${result.data['name'] ?? 'file'}'.replaceAll(
        RegExp(r'[^A-Za-z0-9._ -]'),
        '_',
      );
      final dir = Directory(
        '${(await getTemporaryDirectory()).path}/kormi_recruitment',
      );
      await dir.create(recursive: true);
      final path = '${dir.path}/${id}_$safe';
      await File(path).writeAsBytes(bytes, flush: true);
      final opened = await OpenFilex.open(
        path,
        type: result.data['mimetype'] as String?,
      );
      if (opened.type != ResultType.done && mounted) {
        _say('No app on this phone can open "$safe".');
      }
    } catch (_) {
      if (mounted) _say('The file could not be opened.');
    } finally {
      if (mounted) setState(() => _openingFile = null);
    }
  }

  Future<void> _launch(String url) async {
    final uri = Uri.tryParse(url);
    if (uri == null ||
        !await launchUrl(uri, mode: LaunchMode.externalApplication)) {
      if (mounted) _say('Could not open $url');
    }
  }

  @override
  Widget build(BuildContext context) {
    final data = _data;
    return Scaffold(
      appBar: AppBar(
        title: Text(data == null ? 'Application' : '${data['name']}'),
      ),
      floatingActionButton: data == null
          ? null
          : FloatingActionButton.extended(
              onPressed: _note,
              icon: const Icon(Icons.edit_note_rounded),
              label: const Text('Add note'),
            ),
      body: _error != null
          ? KormiEmpty(
              icon: Icons.lock_outline_rounded,
              title: 'Application unavailable',
              body: _error!,
            )
          : data == null
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(onRefresh: _load, child: _content(context, data)),
    );
  }

  Widget _content(BuildContext context, Map<String, Object?> d) {
    final theme = Theme.of(context);
    final canManage = KormiAccess.canManageRecruitment;
    final stages = ((d['stages'] as List?) ?? const [])
        .whereType<Map>()
        .map((e) => Map<String, Object?>.from(e))
        .toList();
    final currentStage = (d['stage'] as Map?)?['id'];
    final files = ((d['attachments_list'] as List?) ?? const [])
        .whereType<Map>()
        .map((e) => Map<String, Object?>.from(e))
        .toList();
    final messages = ((d['messages'] as List?) ?? const [])
        .whereType<Map>()
        .map((e) => Map<String, Object?>.from(e))
        .toList();
    final (statusLabel, statusTone) = _status(d['status']);

    Widget row(String label, Object? value) {
      final text = value is List
          ? value.join(', ')
          : (value == null ? '' : '$value');
      if (text.isEmpty) return const SizedBox.shrink();
      return Padding(
        padding: const EdgeInsets.symmetric(vertical: 6),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SizedBox(
              width: 120,
              child: Text(label, style: theme.textTheme.bodySmall),
            ),
            Expanded(child: Text(text, style: theme.textTheme.bodyMedium)),
          ],
        ),
      );
    }

    Widget section(String title, List<Widget> children) => Padding(
      padding: const EdgeInsets.only(bottom: KormiSpace.md),
      child: KormiCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title, style: theme.textTheme.titleMedium),
            const SizedBox(height: KormiSpace.xs),
            ...children,
          ],
        ),
      ),
    );

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 100),
      physics: const AlwaysScrollableScrollPhysics(),
      children: [
        KormiCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('${d['name']}', style: theme.textTheme.headlineSmall),
              const SizedBox(height: 4),
              Text(
                [
                  _name(d['job']),
                  _name(d['department']),
                ].where((v) => v != null && v.isNotEmpty).join(' · '),
                style: theme.textTheme.bodyMedium,
              ),
              const SizedBox(height: KormiSpace.sm),
              Row(
                children: [
                  KormiStatusPill(label: statusLabel, tone: statusTone),
                  const Spacer(),
                  _Stars(
                    value: (d['priority'] as num? ?? 0).toInt(),
                    size: 26,
                    onChanged: canManage ? _stars : null,
                  ),
                ],
              ),
            ],
          ),
        ),
        const SizedBox(height: KormiSpace.md),
        if (stages.isNotEmpty)
          section('Stage', [
            if (_busy) const LinearProgressIndicator(minHeight: 2),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final stage in stages)
                  ChoiceChip(
                    label: Text('${stage['name']}'),
                    selected: stage['id'] == currentStage,
                    onSelected:
                        (!canManage || _busy || stage['id'] == currentStage)
                        ? null
                        : (_) => _move(stage),
                  ),
              ],
            ),
            if (!canManage)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Text(
                  'Only recruitment officers can move applications.',
                  style: theme.textTheme.bodySmall,
                ),
              ),
          ]),
        section('Contact', [
          if (d['email'] != null)
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.mail_outline_rounded),
              title: Text('${d['email']}'),
              onTap: () => _launch('mailto:${d['email']}'),
            ),
          if (d['phone'] != null)
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.phone_outlined),
              title: Text('${d['phone']}'),
              onTap: () => _launch('tel:${d['phone']}'),
            ),
          if (d['linkedin'] != null)
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.link_rounded),
              title: const Text('LinkedIn profile'),
              subtitle: Text(
                '${d['linkedin']}',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
              onTap: () => _launch('${d['linkedin']}'),
            ),
          if (d['email'] == null && d['phone'] == null && d['linkedin'] == null)
            Text('No contact details.', style: theme.textTheme.bodySmall),
        ]),
        section('Details', [
          row('Recruiter', _name(d['recruiter'])),
          row('Interviewers', d['interviewers']),
          row(
            'Applied on',
            d['applied_on'] == null ? null : kormiOdooDateTime(d['applied_on']),
          ),
          row('Available from', d['availability']),
          row('Degree', _name(d['degree'])),
          row('Tags', d['tags']),
          row('Expected salary', d['salary_expected']),
          row('Proposed salary', d['salary_proposed']),
          row(
            'Hire date',
            d['hire_date'] == null ? null : kormiOdooDateTime(d['hire_date']),
          ),
          row('Refuse reason', _name(d['refuse_reason'])),
          row('Company', _name(d['company'])),
        ]),
        if ('${d['notes'] ?? ''}'.isNotEmpty)
          section('Notes', [Text('${d['notes']}')]),
        section('CV & files', [
          if (files.isEmpty)
            Text('No files attached.', style: theme.textTheme.bodySmall),
          // AI: CV summary, fit for the job, interview questions.
          if (files.isNotEmpty)
            AiApplicantBrief(applicantId: widget.applicantId),
          for (final file in files)
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: Icon(
                '${file['mimetype']}'.contains('pdf')
                    ? Icons.picture_as_pdf_outlined
                    : '${file['mimetype']}'.startsWith('image/')
                    ? Icons.image_outlined
                    : Icons.description_outlined,
              ),
              title: Text('${file['name']}'),
              subtitle: Text(
                [
                  _size(file['size']),
                  if (file['created'] != null)
                    kormiOdooDateTime(file['created']),
                ].join(' · '),
              ),
              trailing: _openingFile == file['id']
                  ? const SizedBox.square(
                      dimension: 20,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.open_in_new_rounded),
              onTap: _openingFile == null ? () => _openFile(file) : null,
            ),
        ]),
        section('Activity', [
          if (messages.isEmpty)
            Text('No activity yet.', style: theme.textTheme.bodySmall),
          for (final m in messages)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 8),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    [
                      m['author'],
                      if (m['date'] != null) kormiOdooDateTime(m['date']),
                    ].where((v) => v != null).join(' · '),
                    style: theme.textTheme.bodySmall?.copyWith(
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                  if ('${m['body'] ?? ''}'.isNotEmpty) Text('${m['body']}'),
                  if ((m['changes'] as List?)?.isNotEmpty ?? false)
                    Text(
                      'Changed: ${(m['changes'] as List).join(', ')}',
                      style: theme.textTheme.bodySmall,
                    ),
                ],
              ),
            ),
        ]),
      ],
    );
  }
}

/// The note field owns its controller: disposing it right after showDialog
/// returned killed it while the dialog was still animating out, and Flutter
/// failed with "_dependents.isEmpty".
class _NoteDialog extends StatefulWidget {
  const _NoteDialog();

  @override
  State<_NoteDialog> createState() => _NoteDialogState();
}

class _NoteDialogState extends State<_NoteDialog> {
  final _controller = TextEditingController();

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Add a note'),
    content: TextField(
      controller: _controller,
      autofocus: true,
      minLines: 3,
      maxLines: 6,
      decoration: const InputDecoration(
        hintText: 'Only people with access to this application see it.',
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Cancel'),
      ),
      FilledButton(
        onPressed: () => Navigator.pop(context, _controller.text),
        child: const Text('Save note'),
      ),
    ],
  );
}
