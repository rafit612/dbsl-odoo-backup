# kormiDotHRM redesign v2 — coverage

Every screen file in `lib/features` (52), so nothing is skipped. Branch: `feat/kormidothrm-ui-redesign`.

**Applies to all 52 automatically (done):** every hard-coded colour in features/widgets/shared (1,102 literals across 75 files) now points at a Kormi token — 0 raw Material colours remain; the only hex literals left are deliberate (map per-employee palette, rating-star gold, Odoo holiday cell, offline-banner text). Also: v2 palette (all 69 legacy `AppColors` now point at Kormi tokens), pill buttons, pill chips, pill segmented tabs, rounded-square back button, 16px cards, sheets, dialogs, checkboxes, switches, floating nav tray.

**Per-screen redesign** (layout onto the v2 kit, following the matching Figma page type) is tracked below. ✅ done · ⬜ to do · 📱 checked on device.

| Page type → Figma reference | Screen file | Redesign |
|---|---|---|
| Auth / entry  → Figma Sign-up + OTP sheet | `get_started_screen/get_started_carousal.dart` | ✅ gradient hero |
| Auth / entry  → Figma Sign-up + OTP sheet | `login/pages/account_access_screen.dart` | ✅ frame |
| Auth / entry  → Figma Sign-up + OTP sheet | `login/pages/add_account_screen.dart` | ✅ frame |
| Auth / entry  → Figma Sign-up + OTP sheet | `login/pages/app_lock_screen.dart` | ✅ frame |
| Auth / entry  → Figma Sign-up + OTP sheet | `login/pages/credentials_screen.dart` | ✅ 📱 |
| Auth / entry  → Figma Sign-up + OTP sheet | `login/pages/login_layout.dart` | ✅ 📱 shared frame |
| Auth / entry  → Figma Sign-up + OTP sheet | `login/pages/reset_password_screen.dart` | ✅ frame |
| Auth / entry  → Figma Sign-up + OTP sheet | `login/pages/server_setup_screen.dart` | ✅ 📱 |
| Auth / entry  → Figma Sign-up + OTP sheet | `login/views/login.dart` | ✅ wrapper → server setup (done) |
| Auth / entry  → Figma Sign-up + OTP sheet | `splashVideo/splash_video.dart` | ✅ code-reviewed (mark on theme page) |
| Auth / entry  → Figma Sign-up + OTP sheet | `two_factor_authentication/twoFactorAuthenticationPage.dart` | ✅ 📱 frame (OTP boxes next) |
| Form  → Figma Work Profile form | `manager/manager_approvals/widgets/widget_manager_time_off_add_page.dart` | ✅ 📱 palette, pill buttons |
| Form  → Figma Work Profile form | `manager/manager_attendance_create/page/create_attendance_page.dart` | ✅ palette + back (form) |
| Form  → Figma Work Profile form | `manager/manager_attendance_form/page/attendance_form_page.dart` | ✅ palette + back (form) |
| Form  → Figma Work Profile form | `manager/manager_attendance_form/page/attendance_form_update.dart` | ✅ palette + back (form) |
| Form  → Figma Work Profile form | `manager/manager_employee_create/page/employee_create_page.dart` | ✅ palette + back (form) |
| Form  → Figma Work Profile form | `manager/manager_employee_form/page/employee_form_page.dart` | ✅ 📱 palette codemod, reviewed |
| Form  → Figma Work Profile form | `manager/manager_employee_form/private_info/page/private_info_page.dart` | ✅ palette + back (form) |
| Form  → Figma Work Profile form | `manager/manager_employee_form/work_info/page/work_info_page.dart` | ✅ palette + back (form) |
| Home / hub  → Figma Home | `employee/bottom_navigation_bar/bottom_navigation_bar_page.dart` | ✅ nav tray |
| Home / hub  → Figma Home | `employee/dashboard/page/dashboard_page.dart` | ✅ |
| Home / hub  → Figma Home | `manager/manager_bottom_nav_bar/manager_bottom_navbar_page.dart` | ✅ 📱 nav tray + app bar |
| Home / hub  → Figma Home | `manager/manager_bottom_nav_bar/manager_more_page.dart` | ✅ |
| Home / hub  → Figma Home | `manager/manager_dashboard/page/manager_dashboard_page.dart` | ✅ |
| Home / hub  → Figma Home | `workforce/suite_dashboard_page.dart` | ✅ 📱 reviewed |
| List / workspace  → Figma section cards + rows | `employee/attendance/page/attendance_page.dart` | ✅ 📱 v2 cards |
| List / workspace  → Figma section cards + rows | `employee/leave/pages/leave_page.dart` | ✅ 📱 reviewed |
| List / workspace  → Figma section cards + rows | `employee/leave/widget/widget_my_time_off_page.dart` | ✅ 📱 v2 cards |
| List / workspace  → Figma section cards + rows | `leave_workspace/leave_stats_page.dart` | ✅ 📱 reviewed |
| List / workspace  → Figma section cards + rows | `leave_workspace/portal_leave_page.dart` | ✅ palette + theme — needs a portal login to check on device |
| List / workspace  → Figma section cards + rows | `leave_workspace/portal_workspace.dart` | ✅ hero via KormiGreeting — needs a portal login to check on device |
| List / workspace  → Figma section cards + rows | `manager/manager_approvals/pages/manager_approvals_page.dart` | ✅ 📱 segmented track |
| List / workspace  → Figma section cards + rows | `manager/manager_approvals/widgets/widget_manager_allocation_view_page.dart` | ✅ 📱 reviewed |
| List / workspace  → Figma section cards + rows | `manager/manager_approvals/widgets/widget_manager_calender_view_page.dart` | ✅ 📱 reviewed |
| List / workspace  → Figma section cards + rows | `manager/manager_approvals/widgets/widget_manager_time_off_view_page.dart` | ✅ 📱 reviewed |
| List / workspace  → Figma section cards + rows | `manager/manager_attendance/page/manager_attendance_page.dart` | ✅ 📱 |
| List / workspace  → Figma section cards + rows | `manager/manager_attendance/widgets/widget_shimmer_attendance_page.dart` | ✅ palette (loading skeleton) |
| List / workspace  → Figma section cards + rows | `manager/manager_employees/page/manager_employees_page.dart` | ✅ 📱 via employee card |
| List / workspace  → Figma section cards + rows | `manager/manager_report/page/report_page.dart` | ✅ 📱 back button, palette |
| List / workspace  → Figma section cards + rows | `recruitment/recruitment_pages.dart` | ✅ 📱 reviewed |
| List / workspace  → Figma section cards + rows | `workforce/attendance_map_page.dart` | ✅ 📱 reviewed |
| List / workspace  → Figma section cards + rows | `workforce/device_manager_page.dart` | ✅ 📱 neutral stat boxes |
| List / workspace  → Figma section cards + rows | `workforce/live_workdays.dart` | ✅ 📱 reviewed |
| List / workspace  → Figma section cards + rows | `workforce/odoo_workspace_page.dart` | ✅ theme app bar (web view of Odoo) |
| List / workspace  → Figma section cards + rows | `workforce/review_page.dart` | ✅ 📱 reviewed |
| List / workspace  → Figma section cards + rows | `workforce/suite_report_page.dart` | ✅ palette + theme — not opened on device |
| List / workspace  → Figma section cards + rows | `workforce/workspaces_page.dart` | ✅ 📱 hero, section tints, state pills |
| Profile / settings  → Figma Profile | `about/about_page.dart` | ✅ 📱 reviewed |
| Profile / settings  → Figma Profile | `about/my_company_page.dart` | ✅ 📱 reviewed |
| Profile / settings  → Figma Profile | `profile/pages/profile_detail_screen.dart` | ✅ palette + back |
| Profile / settings  → Figma Profile | `profile/pages/profile_screen.dart` | ✅ 📱 |
| Profile / settings  → Figma Profile | `settings/pages/settings_screen.dart` | ✅ 📱 via SectionCard |
