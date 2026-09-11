import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:kormi_hr/core/design/kormi_sheet.dart';
import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'package:provider/provider.dart';

import '../providers/company_provider.dart';

/// The company this account is working in, in the page header.
///
/// Two parts: a compact pill in the AppBar, and a sheet (phone) or popover
/// (wide screen) to switch. The pill shows the company's initial and short
/// name; the sheet says which company is active and which ones this account
/// may see, in words rather than bare checkboxes.
class CompanySelectorWidget extends StatelessWidget {
  final bool showMultiSelect;
  final VoidCallback? onCompanyChanged;

  const CompanySelectorWidget({
    super.key,
    this.showMultiSelect = false,
    this.onCompanyChanged,
  });

  @override
  Widget build(BuildContext context) {
    return Consumer<CompanyProvider>(
      builder: (context, provider, _) {
        if (provider.isLoading && provider.companies.isEmpty) {
          return _Pill(label: 'Loading…', busy: true);
        }
        if (provider.companies.isEmpty) {
          return const _Pill(label: 'No company');
        }
        return _Pill(
          label: formatCompanyName(
            provider.selectedCompany?['name']?.toString() ?? 'Select company',
          ),
          busy: provider.isLoading || provider.isSwitching,
          onTap: () => _open(context, provider),
        );
      },
    );
  }

  Future<void> _open(BuildContext context, CompanyProvider provider) async {
    // Refetch while the sheet opens: the pill and the list show a spinner.
    // ignore: unawaited_futures
    provider.initialize();
    final screen = MediaQuery.of(context).size;

    if (screen.width < 1000) {
      await showModalBottomSheet(
        context: context,
        isScrollControlled: true,
        builder: (_) => _CompanySwitcher(
          provider: provider,
          onCompanyChanged: onCompanyChanged,
          asSheet: true,
        ),
      );
      return;
    }

    final button = context.findRenderObject() as RenderBox;
    final overlay =
        Navigator.of(context).overlay!.context.findRenderObject() as RenderBox;
    final at = button.localToGlobal(Offset.zero, ancestor: overlay);
    final width = math.min(380.0, screen.width - 24);
    final left = math.max(12.0, math.min(at.dx, screen.width - width - 12));
    final top = math.min(
      at.dy + button.size.height + 6,
      screen.height - 16 - 320,
    );

    await showGeneralDialog(
      context: context,
      barrierDismissible: true,
      barrierLabel: MaterialLocalizations.of(context).modalBarrierDismissLabel,
      barrierColor: Colors.black54,
      transitionDuration: const Duration(milliseconds: 150),
      pageBuilder: (_, _, _) => Stack(
        children: [
          Positioned(
            left: left,
            top: top,
            child: Material(
              elevation: 8,
              color: Theme.of(context).colorScheme.surface,
              borderRadius: KormiRadius.allXl,
              child: ConstrainedBox(
                constraints: BoxConstraints(maxWidth: width),
                child: _CompanySwitcher(
                  provider: provider,
                  onCompanyChanged: onCompanyChanged,
                  asSheet: false,
                ),
              ),
            ),
          ),
        ],
      ),
      transitionBuilder: (_, animation, _, child) => FadeTransition(
        opacity: CurvedAnimation(parent: animation, curve: Curves.easeOut),
        child: child,
      ),
    );
  }

  /// Odoo names often carry the short name in brackets — "Dot BD (Kormi)".
  String formatCompanyName(String name) {
    final match = RegExp(r'\(([^)]+)\)').firstMatch(name);
    return match != null ? match.group(1)! : name;
  }
}

class _Pill extends StatelessWidget {
  const _Pill({required this.label, this.onTap, this.busy = false});

  final String label;
  final VoidCallback? onTap;
  final bool busy;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final initial = label.trim().isEmpty ? '?' : label.trim()[0].toUpperCase();
    return Padding(
      padding: const EdgeInsets.only(right: KormiSpace.xs),
      child: Material(
        color: scheme.surfaceContainerHighest.withValues(alpha: 0.6),
        borderRadius: KormiRadius.allPill,
        child: InkWell(
          onTap: onTap,
          borderRadius: KormiRadius.allPill,
          child: Container(
            padding: const EdgeInsets.fromLTRB(
              KormiSpace.xxs,
              KormiSpace.xxs,
              KormiSpace.sm,
              KormiSpace.xxs,
            ),
            decoration: BoxDecoration(
              borderRadius: KormiRadius.allPill,
              border: Border.all(color: scheme.outlineVariant),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Container(
                  width: 26,
                  height: 26,
                  alignment: Alignment.center,
                  decoration: BoxDecoration(
                    color: scheme.primary.withValues(alpha: 0.12),
                    shape: BoxShape.circle,
                  ),
                  child: busy
                      ? SizedBox.square(
                          dimension: 14,
                          child: CircularProgressIndicator(
                            strokeWidth: 2,
                            color: scheme.primary,
                          ),
                        )
                      : Text(
                          initial,
                          style: theme.textTheme.labelMedium?.copyWith(
                            color: scheme.primary,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                ),
                const SizedBox(width: KormiSpace.xs),
                ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 140),
                  child: Text(
                    label,
                    overflow: TextOverflow.ellipsis,
                    style: theme.textTheme.labelLarge?.copyWith(
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
                if (onTap != null)
                  Icon(
                    Icons.expand_more_rounded,
                    size: 18,
                    color: scheme.onSurfaceVariant,
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _CompanySwitcher extends StatefulWidget {
  const _CompanySwitcher({
    required this.provider,
    required this.asSheet,
    this.onCompanyChanged,
  });

  final CompanyProvider provider;
  final VoidCallback? onCompanyChanged;
  final bool asSheet;

  @override
  State<_CompanySwitcher> createState() => _CompanySwitcherState();
}

class _CompanySwitcherState extends State<_CompanySwitcher> {
  late int _activeId;
  late Set<int> _allowedIds;
  bool _applying = false;

  @override
  void initState() {
    super.initState();
    _activeId = widget.provider.selectedCompanyId ?? -1;
    _allowedIds = widget.provider.selectedAllowedCompanyIds.toSet();
  }

  bool get _unchanged =>
      _activeId == widget.provider.selectedCompanyId &&
      _allowedIds.length == widget.provider.selectedAllowedCompanyIds.length &&
      _allowedIds.containsAll(widget.provider.selectedAllowedCompanyIds);

  Future<void> _apply() async {
    if (_unchanged) {
      Navigator.pop(context);
      return;
    }
    setState(() => _applying = true);
    var changed = false;
    try {
      if (_activeId != widget.provider.selectedCompanyId) {
        await widget.provider.switchCompany(_activeId);
        changed = true;
      }
      if (!(_allowedIds.length ==
              widget.provider.selectedAllowedCompanyIds.length &&
          _allowedIds.containsAll(
            widget.provider.selectedAllowedCompanyIds,
          ))) {
        await widget.provider.setAllowedCompanies(_allowedIds.toList());
        changed = true;
      }
      if (changed) widget.onCompanyChanged?.call();
    } finally {
      if (mounted) {
        setState(() => _applying = false);
        Navigator.pop(context);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    final provider = widget.provider;
    final many = provider.companies.length > 1;

    final body = <Widget>[
      if (provider.error != null) ...[
        Container(
          padding: const EdgeInsets.all(KormiSpace.sm),
          decoration: BoxDecoration(
            color: KormiColors.dangerSoft,
            borderRadius: KormiRadius.allMd,
          ),
          child: Row(
            children: [
              const Icon(
                Icons.error_outline_rounded,
                size: 18,
                color: KormiColors.danger,
              ),
              const SizedBox(width: KormiSpace.xs),
              Expanded(
                child: Text(
                  provider.error!,
                  style: theme.textTheme.bodySmall,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: KormiSpace.md),
      ],
      for (final company in provider.companies)
        _CompanyRow(
          name: company['name']?.toString() ?? '-',
          active: (company['id'] as int) == _activeId,
          allowed: _allowedIds.contains(company['id'] as int),
          showAllowed: many,
          onSelect: _applying
              ? null
              : () => setState(() {
                  _activeId = company['id'] as int;
                  // Odoo requires the active company to be allowed.
                  _allowedIds.add(_activeId);
                }),
          onAllowedChanged:
              _applying || (company['id'] as int) == _activeId
              ? null
              : (value) => setState(() {
                  value == true
                      ? _allowedIds.add(company['id'] as int)
                      : _allowedIds.remove(company['id'] as int);
                }),
        ),
      if (many)
        Padding(
          padding: const EdgeInsets.only(top: KormiSpace.xs),
          child: Text(
            'Ticked companies stay visible together; the one you select becomes '
            'the company new records belong to.',
            style: theme.textTheme.bodySmall?.copyWith(
              color: scheme.onSurfaceVariant,
            ),
          ),
        ),
    ];

    if (widget.asSheet) {
      return KormiSheet(
        title: 'Your company',
        subtitle: many
            ? 'Choose the company you are working in.'
            : 'The company this account belongs to.',
        primaryLabel: _applying ? 'Switching…' : 'Use this company',
        onPrimary: _applying ? null : _apply,
        secondaryLabel: many ? 'Reset' : null,
        onSecondary: _applying
            ? null
            : () => setState(() {
                _activeId = provider.selectedCompanyId ?? -1;
                _allowedIds = provider.selectedAllowedCompanyIds.toSet();
              }),
        children: body,
      );
    }

    return Padding(
      padding: const EdgeInsets.all(KormiSpace.md),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text('Your company', style: theme.textTheme.titleMedium),
          const SizedBox(height: KormiSpace.sm),
          ConstrainedBox(
            constraints: const BoxConstraints(maxHeight: 320),
            child: SingleChildScrollView(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: body,
              ),
            ),
          ),
          const SizedBox(height: KormiSpace.sm),
          Row(
            mainAxisAlignment: MainAxisAlignment.end,
            children: [
              TextButton(
                onPressed: _applying ? null : () => Navigator.pop(context),
                child: const Text('Cancel'),
              ),
              const SizedBox(width: KormiSpace.xs),
              FilledButton(
                onPressed: _applying ? null : _apply,
                child: Text(_applying ? 'Switching…' : 'Use this company'),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _CompanyRow extends StatelessWidget {
  const _CompanyRow({
    required this.name,
    required this.active,
    required this.allowed,
    required this.showAllowed,
    required this.onSelect,
    required this.onAllowedChanged,
  });

  final String name;
  final bool active;
  final bool allowed;
  final bool showAllowed;
  final VoidCallback? onSelect;
  final ValueChanged<bool?>? onAllowedChanged;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    return Padding(
      padding: const EdgeInsets.only(bottom: KormiSpace.xs),
      child: Material(
        color: active
            ? scheme.primary.withValues(alpha: 0.08)
            : scheme.surfaceContainerHighest.withValues(alpha: 0.4),
        borderRadius: KormiRadius.allLg,
        child: InkWell(
          onTap: onSelect,
          borderRadius: KormiRadius.allLg,
          child: Container(
            padding: const EdgeInsets.symmetric(
              horizontal: KormiSpace.sm,
              vertical: KormiSpace.sm,
            ),
            decoration: BoxDecoration(
              borderRadius: KormiRadius.allLg,
              border: Border.all(
                color: active ? scheme.primary : Colors.transparent,
                width: 1.5,
              ),
            ),
            child: Row(
              children: [
                Icon(
                  active
                      ? Icons.radio_button_checked_rounded
                      : Icons.radio_button_unchecked_rounded,
                  size: 20,
                  color: active ? scheme.primary : scheme.onSurfaceVariant,
                ),
                const SizedBox(width: KormiSpace.sm),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        name,
                        style: theme.textTheme.bodyMedium?.copyWith(
                          fontWeight: active
                              ? FontWeight.w700
                              : FontWeight.w500,
                        ),
                      ),
                      if (active)
                        Text(
                          'Working in this company',
                          style: theme.textTheme.bodySmall?.copyWith(
                            color: scheme.primary,
                          ),
                        ),
                    ],
                  ),
                ),
                if (showAllowed)
                  Tooltip(
                    message: active
                        ? 'The active company is always visible'
                        : 'Show this company’s data too',
                    child: Checkbox(
                      value: allowed,
                      onChanged: onAllowedChanged,
                      visualDensity: VisualDensity.compact,
                    ),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
