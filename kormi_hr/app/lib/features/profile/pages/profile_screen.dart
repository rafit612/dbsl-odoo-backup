import 'package:kormi_hr/core/design/kormi_ui.dart';
import 'package:kormi_hr/core/design/kormi_type.dart';
import 'package:kormi_hr/core/design/kormi_tokens.dart';
import 'dart:typed_data';
import '../../workforce/workspaces_page.dart';
import 'dart:convert';
import 'package:material_ui/material_ui.dart';
import 'package:hugeicons/hugeicons.dart';
import 'package:image_picker/image_picker.dart';
import 'package:kormi_hr/core/providers/logout_view_model.dart';
import 'package:kormi_hr/features/profile/pages/profile_detail_screen.dart';
import 'package:kormi_hr/shared/widgets/connection_status_widget.dart';
import 'package:shimmer/shimmer.dart';
import 'package:provider/provider.dart';
import '../../../shared/widgets/snackbars/custom_snackbar.dart';
import '../providers/profile_provider.dart';
import '../../settings/pages/settings_screen.dart';
import '../widgets/switch_account_widget.dart';

class ProfileScreen extends StatefulWidget {
  const ProfileScreen({super.key});

  @override
  State<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends State<ProfileScreen> {
  final ImagePicker _picker = ImagePicker();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      context.read<ProfileProvider>().initialize();
    });
  }

  Future<void> _pickImageFromSource(ImageSource source) async {
    try {
      final picked = await _picker.pickImage(
        source: source,
        imageQuality: 80,
        maxWidth: 600,
      );
      if (picked == null || !mounted) return;

      final bytes = await picked.readAsBytes();
      if (!mounted) return;

      final base64Image = base64Encode(bytes);
      await context.read<ProfileProvider>().updateProfileImage(base64Image);

      if (mounted) {
        CustomSnackbar.show(
          context: context,
          title: 'Success',
          message: 'Profile image updated successfully',
          type: SnackbarType.success,
        );
      }
    } catch (e) {
      if (mounted) {
        CustomSnackbar.show(
          context: context,
          title: 'Error',
          message: 'Failed to update image: $e',
          type: SnackbarType.error,
        );
      }
    }
  }

  // Photo upload is built but hidden (product decision: the camera
  // button stays off until avatars sync back to Odoo reliably).
  // ignore: unused_element
  void _showImageSourceActionSheet() {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    showModalBottomSheet(
      context: context,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(16)),
      ),
      backgroundColor: Theme.of(context).colorScheme.surface,
      builder: (context) => Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const SizedBox(height: 8),
          Container(
            width: 40,
            height: 4,
            margin: const EdgeInsets.only(bottom: 12),
            decoration: BoxDecoration(
              color: isDark ? KormiColors.inkBodyLight : KormiColors.border,
              borderRadius: BorderRadius.circular(2),
            ),
          ),
          InkWell(
            onTap: () {
              Navigator.pop(context);
              _pickImageFromSource(ImageSource.camera);
            },
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
              child: Row(
                children: [
                  HugeIcon(
                    icon: HugeIcons.strokeRoundedCamera02,
                    size: 24,
                    color: isDark ? Colors.white : Colors.black87,
                  ),
                  const SizedBox(width: 16),
                  const Text('Take Photo', style: TextStyle(fontSize: 16)),
                ],
              ),
            ),
          ),
          Divider(
            height: 1,
            thickness: 1,
            color: isDark ? KormiColors.surfaceRaisedDark : KormiColors.border,
          ),
          InkWell(
            onTap: () {
              Navigator.pop(context);
              _pickImageFromSource(ImageSource.gallery);
            },
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
              child: Row(
                children: [
                  HugeIcon(
                    icon: HugeIcons.strokeRoundedImageCrop,
                    size: 24,
                    color: isDark ? Colors.white : Colors.black87,
                  ),
                  const SizedBox(width: 16),
                  const Text(
                    'Choose from Gallery',
                    style: TextStyle(fontSize: 16),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 8),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    return Scaffold(
      appBar: AppBar(
        title: const Text('My profile'),
        // This screen is both a pushed page (from More / the avatar) and the
        // root of the employee "Me" tab. A back arrow on a tab root has
        // nowhere to go, so only offer it when there is a route to return to.
        automaticallyImplyLeading: false,
        leading: Navigator.of(context).canPop()
            ? IconButton(
                tooltip: 'Back',
                onPressed: () => Navigator.of(context).pop(),
                icon: const BackButtonIcon(),
              )
            : null,
      ),
      body: Consumer<ProfileProvider>(
        builder: (context, provider, child) {
          /// Do not show shimmer when offline
          if (provider.isLoading && provider.hasInternet) {
            return _buildLoadingShimmer(isDark);
          }

          if (provider.userData == null) {
            return ConnectionStatusWidget(
              serverUnreachable: true,
              onRetry: () => provider.fetchUserProfile(forceRefresh: true),
            );
          }

          return RefreshIndicator(
            onRefresh: () => provider.fetchUserProfile(forceRefresh: true),
            child: SingleChildScrollView(
              physics: const AlwaysScrollableScrollPhysics(),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
                    child: _ProfileHero(
                      name:
                          provider.userData!['name']?.toString() ??
                          'Unknown User',
                      email: provider.normalizeForEdit(
                        provider.userData!['email'],
                      ),
                      job: provider.normalizeForEdit(
                        provider.userData!['function'],
                      ),
                      avatar: provider.userAvatar,
                      onTap: () => Navigator.of(context).push(
                        MaterialPageRoute(
                          builder: (_) => const ProfileDetailScreen(),
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(height: 24),
                  _buildQuickActionsSection(context),
                  const SizedBox(height: 20),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  /// Two named groups, as in the kits' profile screen: what is about you,
  /// and how the app behaves. Logout is last and red.
  Widget _buildQuickActionsSection(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const KormiGroupLabel('Account'),
          KormiGroup(
            children: [
              KormiGroupRow(
                icon: Icons.badge_rounded,
                tone: KormiColors.success,
                title: 'My details',
                subtitle: 'Personal, work and contact information',
                onTap: () => Navigator.of(context).push(
                  MaterialPageRoute(
                    builder: (_) => const ProfileDetailScreen(),
                  ),
                ),
              ),
              KormiGroupRow(
                icon: Icons.work_rounded,
                tone: KormiColors.brand,
                title: 'HR workspace',
                subtitle: 'Time off, payroll, devices and reports',
                onTap: () => Navigator.push(
                  context,
                  MaterialPageRoute(builder: (_) => const WorkspacesPage()),
                ),
              ),
            ],
          ),
          const SizedBox(height: 20),
          const KormiGroupLabel('Settings'),
          KormiGroup(
            children: [
              KormiGroupRow(
                icon: Icons.tune_rounded,
                tone: KormiColors.info,
                title: 'Settings',
                subtitle: 'App preferences and sync options',
                onTap: () async {
                  try {
                    await Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (context) => const SettingsScreen(),
                      ),
                    );
                  } catch (_) {}
                },
              ),
              const SwitchAccountWidget(),
              // Scoped provider so logout works after a hot reload too.
              Builder(
                builder: (outerCtx) => ChangeNotifierProvider<LogoutViewModel>(
                  create: (_) => LogoutViewModel(),
                  child: Builder(
                    builder: (ctx) => KormiGroupRow(
                      icon: Icons.logout_rounded,
                      tone: KormiColors.danger,
                      title: 'Logout',
                      subtitle: 'Sign out from this device',
                      destructive: true,
                      onTap: () =>
                          ctx.read<LogoutViewModel>().confirmLogout(ctx),
                    ),
                  ),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildLoadingShimmer(bool isDark) {
    final shimmerBase = isDark
        ? KormiColors.surfaceRaisedDark
        : KormiColors.border;
    final shimmerHighlight = isDark
        ? KormiColors.inkBodyLight
        : KormiColors.surfaceSunk;
    final placeholderColor = isDark ? KormiColors.surfaceDark : Colors.white;
    final cardColor = Theme.of(context).colorScheme.surface;

    return SingleChildScrollView(
      padding: const EdgeInsets.all(20),
      child: Shimmer.fromColors(
        baseColor: shimmerBase,
        highlightColor: shimmerHighlight,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            /// Header card shimmer
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: cardColor,
                borderRadius: BorderRadius.circular(12),
                boxShadow: [
                  BoxShadow(
                    color: Colors.black.withOpacity(0.05),
                    blurRadius: 16,
                    spreadRadius: 2,
                    offset: const Offset(0, 6),
                  ),
                ],
              ),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.center,
                children: [
                  Container(
                    width: 90,
                    height: 90,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: placeholderColor,
                      border: Border.all(
                        color: isDark
                            ? KormiColors.surfaceRaisedDark
                            : KormiColors.border,
                        width: 2,
                      ),
                    ),
                  ),
                  const SizedBox(width: 18),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Container(
                          height: 18,
                          width: 180,
                          margin: const EdgeInsets.only(bottom: 8),
                          decoration: BoxDecoration(
                            color: placeholderColor,
                            borderRadius: BorderRadius.circular(6),
                          ),
                        ),
                        Container(
                          height: 14,
                          width: 160,
                          margin: const EdgeInsets.only(bottom: 6),
                          decoration: BoxDecoration(
                            color: placeholderColor,
                            borderRadius: BorderRadius.circular(6),
                          ),
                        ),
                        Container(
                          height: 12,
                          width: 120,
                          decoration: BoxDecoration(
                            color: placeholderColor,
                            borderRadius: BorderRadius.circular(6),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 20),

            /// Quick actions shimmer
            Container(
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(
                color: cardColor,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(
                  color: isDark
                      ? Colors.white.withOpacity(0.08)
                      : Colors.black.withOpacity(0.06),
                ),
              ),
              child: Column(
                children: List.generate(2, (index) {
                  return Padding(
                    padding: EdgeInsets.only(bottom: index == 1 ? 0 : 16),
                    child: Row(
                      children: [
                        Container(
                          width: 36,
                          height: 36,
                          decoration: BoxDecoration(
                            color: placeholderColor,
                            borderRadius: BorderRadius.circular(10),
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Container(
                                height: 14,
                                width: 120,
                                margin: const EdgeInsets.only(bottom: 6),
                                decoration: BoxDecoration(
                                  color: placeholderColor,
                                  borderRadius: BorderRadius.circular(6),
                                ),
                              ),
                              Container(
                                height: 12,
                                width: 180,
                                decoration: BoxDecoration(
                                  color: placeholderColor,
                                  borderRadius: BorderRadius.circular(6),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  );
                }),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _ProfileHero extends StatelessWidget {
  const _ProfileHero({
    required this.name,
    required this.email,
    required this.job,
    required this.avatar,
    required this.onTap,
  });

  final String name;
  final String email;
  final String job;
  final Uint8List? avatar;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final bytes = avatar;
    return ClipRRect(
      borderRadius: KormiRadius.allXl,
      child: DecoratedBox(
        decoration: const BoxDecoration(gradient: KormiGradient.hero),
        child: DecoratedBox(
          decoration: BoxDecoration(gradient: KormiGradient.heroLift),
          child: DecoratedBox(
            decoration: BoxDecoration(gradient: KormiGradient.heroGlow),
            child: Padding(
              padding: const EdgeInsets.all(KormiSpace.lg),
              child: Column(
                // Full width: without this the Column shrink-wraps to its
                // widest child and the hero sat as a narrow card on the left.
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Container(
                    alignment: Alignment.center,
                    margin: const EdgeInsets.symmetric(horizontal: 96),
                    padding: const EdgeInsets.all(3),
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(28),
                      border: Border.all(
                        color: Colors.white.withValues(alpha: .24),
                      ),
                    ),
                    child: ClipRRect(
                      borderRadius: BorderRadius.circular(24),
                      child: Container(
                        width: 84,
                        height: 84,
                        color: Colors.white.withValues(alpha: .1),
                        child: bytes != null && bytes.isNotEmpty
                            ? Image.memory(bytes, fit: BoxFit.cover)
                            : const Icon(
                                Icons.person_rounded,
                                size: 40,
                                color: Colors.white,
                              ),
                      ),
                    ),
                  ),
                  const SizedBox(height: KormiSpace.sm),
                  Text(
                    name,
                    textAlign: TextAlign.center,
                    style: KormiType.title(color: Colors.white),
                  ),
                  if (job.isNotEmpty) ...[
                    const SizedBox(height: 2),
                    Text(
                      job,
                      textAlign: TextAlign.center,
                      style: KormiType.caption(color: KormiColors.accent),
                    ),
                  ],
                  if (email.isNotEmpty) ...[
                    const SizedBox(height: 2),
                    Text(
                      email,
                      textAlign: TextAlign.center,
                      style: KormiType.caption(
                        color: Colors.white.withValues(alpha: .7),
                      ),
                    ),
                  ],
                  const SizedBox(height: KormiSpace.md),
                  Center(
                    child: OutlinedButton.icon(
                      onPressed: onTap,
                      style: OutlinedButton.styleFrom(
                        foregroundColor: Colors.white,
                        side: BorderSide(
                          color: Colors.white.withValues(alpha: .35),
                        ),
                        minimumSize: const Size(0, 40),
                      ),
                      icon: const Icon(Icons.edit_rounded, size: 18),
                      label: const Text('View and edit details'),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
