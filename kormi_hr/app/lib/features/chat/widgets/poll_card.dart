import 'package:material_ui/material_ui.dart';

import '../data/chat_api.dart';
import '../data/chat_models.dart';
import 'chat_widgets.dart';

/// An Odoo 20 poll inside a message: tap an option to vote (again to change
/// it), see everyone's results live, and end it if you started it.
class PollCard extends StatefulWidget {
  const PollCard({super.key, required this.message, required this.color});
  final ChatMessage message;
  final Color color;

  @override
  State<PollCard> createState() => _PollCardState();
}

class _PollCardState extends State<PollCard> {
  bool _busy = false;

  ChatPoll get _poll => widget.message.poll!;

  Future<void> _run(Future<dynamic> Function() call) async {
    if (_busy) return;
    setState(() => _busy = true);
    final r = await call();
    if (!mounted) return;
    setState(() {
      _busy = false;
      if (r.ok && r.data is Map) {
        widget.message.poll = ChatPoll.fromJson(
          Map<String, Object?>.from(r.data as Map),
        );
      }
    });
    if (!r.ok) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(denialText(r.error, r.message))));
    }
  }

  void _vote(ChatPollOption option) {
    final p = _poll;
    final chosen = {
      for (final o in p.options)
        if (o.mine) o.id,
    };
    if (p.multiple) {
      chosen.contains(option.id)
          ? chosen.remove(option.id)
          : chosen.add(option.id);
    } else {
      chosen
        ..clear()
        ..add(option.id);
    }
    _run(() => ChatApi.pollVote(p.id, chosen.toList()));
  }

  @override
  Widget build(BuildContext context) {
    final p = _poll;
    final fg = widget.color;
    final soft = fg.withValues(alpha: 0.7);
    final showResults = p.ended || p.voted || widget.message.pollResult;
    final top = p.options.isEmpty
        ? 0
        : p.options.map((o) => o.votes).reduce((a, b) => a > b ? a : b);
    return ConstrainedBox(
      constraints: const BoxConstraints(minWidth: 220),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.poll_rounded, size: 18, color: fg),
              const SizedBox(width: 6),
              Text(
                widget.message.pollResult
                    ? 'Poll result'
                    : (p.ended ? 'Poll · ended' : 'Poll'),
                style: TextStyle(
                  color: soft,
                  fontSize: 12,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            p.question,
            style: TextStyle(
              color: fg,
              fontSize: 16,
              fontWeight: FontWeight.w700,
            ),
          ),
          if (!p.ended && !widget.message.pollResult)
            Text(
              p.multiple ? 'Pick one or more' : 'Pick one',
              style: TextStyle(color: soft, fontSize: 12),
            ),
          const SizedBox(height: 8),
          for (final o in p.options)
            Padding(
              padding: const EdgeInsets.only(bottom: 6),
              child: InkWell(
                borderRadius: BorderRadius.circular(10),
                onTap: p.ended || widget.message.pollResult || _busy
                    ? null
                    : () => _vote(o),
                child: Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 10,
                    vertical: 8,
                  ),
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(
                      color: o.mine ? fg : fg.withValues(alpha: 0.3),
                      width: o.mine ? 1.6 : 1,
                    ),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Icon(
                            o.mine
                                ? (p.multiple
                                      ? Icons.check_box_rounded
                                      : Icons.radio_button_checked_rounded)
                                : (p.multiple
                                      ? Icons.check_box_outline_blank_rounded
                                      : Icons.radio_button_unchecked_rounded),
                            size: 18,
                            color: fg,
                          ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              o.label,
                              style: TextStyle(
                                color: fg,
                                fontWeight: p.ended && o.votes == top && top > 0
                                    ? FontWeight.w700
                                    : FontWeight.w500,
                              ),
                            ),
                          ),
                          if (showResults)
                            Text(
                              '${o.percent}%',
                              style: TextStyle(color: soft, fontSize: 12),
                            ),
                        ],
                      ),
                      if (showResults) ...[
                        const SizedBox(height: 6),
                        ClipRRect(
                          borderRadius: BorderRadius.circular(4),
                          child: LinearProgressIndicator(
                            value: o.percent / 100,
                            minHeight: 5,
                            color: fg,
                            backgroundColor: fg.withValues(alpha: 0.15),
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
              ),
            ),
          Row(
            children: [
              Expanded(
                child: Text(
                  '${p.voters} ${p.voters == 1 ? 'person' : 'people'} voted'
                  '${!p.ended && p.endsAt != null ? ' · ends ${listTime(p.endsAt!.toLocal())}' : ''}',
                  style: TextStyle(color: soft, fontSize: 12),
                ),
              ),
              if (p.canEnd && !widget.message.pollResult)
                TextButton(
                  onPressed: _busy
                      ? null
                      : () => _run(() => ChatApi.pollEnd(p.id)),
                  style: TextButton.styleFrom(
                    foregroundColor: fg,
                    visualDensity: VisualDensity.compact,
                  ),
                  child: const Text('End poll'),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

/// "Poll" from the attach menu: question, 2–10 options, one or several
/// answers, and how long it stays open.
Future<Map<String, Object>?> askNewPoll(BuildContext context) {
  final question = TextEditingController();
  final options = [TextEditingController(), TextEditingController()];
  var multiple = false;
  var minutes = 24 * 60;
  const durations = {
    '1 hour': 60,
    '1 day': 24 * 60,
    '3 days': 3 * 24 * 60,
    '1 week': 7 * 24 * 60,
  };
  return showModalBottomSheet<Map<String, Object>>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (sheet) => StatefulBuilder(
      builder: (sheet, setSheet) => Padding(
        padding: EdgeInsets.fromLTRB(
          20,
          0,
          20,
          MediaQuery.viewInsetsOf(sheet).bottom + 20,
        ),
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('New poll', style: Theme.of(sheet).textTheme.titleLarge),
              const SizedBox(height: 12),
              TextField(
                controller: question,
                autofocus: true,
                maxLength: 300,
                decoration: const InputDecoration(labelText: 'Question'),
              ),
              for (var i = 0; i < options.length; i++)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: TextField(
                    controller: options[i],
                    maxLength: 100,
                    decoration: InputDecoration(
                      labelText: 'Option ${i + 1}',
                      counterText: '',
                      suffixIcon: options.length > 2
                          ? IconButton(
                              icon: const Icon(Icons.close_rounded),
                              onPressed: () =>
                                  setSheet(() => options.removeAt(i)),
                            )
                          : null,
                    ),
                  ),
                ),
              if (options.length < 10)
                Align(
                  alignment: Alignment.centerLeft,
                  child: TextButton.icon(
                    onPressed: () =>
                        setSheet(() => options.add(TextEditingController())),
                    icon: const Icon(Icons.add_rounded),
                    label: const Text('Add option'),
                  ),
                ),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Allow more than one answer'),
                value: multiple,
                onChanged: (v) => setSheet(() => multiple = v),
              ),
              Wrap(
                spacing: 8,
                children: [
                  for (final d in durations.entries)
                    ChoiceChip(
                      label: Text(d.key),
                      selected: minutes == d.value,
                      onSelected: (_) => setSheet(() => minutes = d.value),
                    ),
                ],
              ),
              const SizedBox(height: 16),
              FilledButton(
                onPressed: () {
                  final labels = [
                    for (final o in options)
                      if (o.text.trim().isNotEmpty) o.text.trim(),
                  ];
                  if (question.text.trim().isEmpty || labels.length < 2) {
                    ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(
                        content: Text(
                          'Write a question and at least two options.',
                        ),
                      ),
                    );
                    return;
                  }
                  Navigator.pop(sheet, {
                    'question': question.text.trim(),
                    'options': labels,
                    'multiple': multiple,
                    'minutes': minutes,
                  });
                },
                child: const Text('Post poll'),
              ),
            ],
          ),
        ),
      ),
    ),
  );
}
