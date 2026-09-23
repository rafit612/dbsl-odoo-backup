# DBSL Info Board - Module Documentation

**Module:** `dbsl_info_board`
**Version:** 18.0.1.0.0
**Author:** Dot BD Solutions Limited
**Maintainer:** Rafiur Rahman Rafit
**License:** LGPL-3

---

## 1. What Was Requested

The user requested a comprehensive **company info board dashboard** for Odoo 18 Community Edition with the following features:

- Rename the existing `main_menu` module to `dbsl_info_board`
- Company announcement display
- Employee check-in time from HR Attendance
- Salat (prayer) times for 5 daily prayers (Fajr, Dhuhr, Asr, Maghrib, Isha)
- Ramadan Sehri and Iftar times with smart display logic
- Ramadan day counter (29 or 30 days)
- Public holidays listing
- Employee working schedule display
- Three calendar systems: English (Gregorian), Hijri (Islamic), and Bangla (Bengali)
- Mandatory days listing
- Important company notices
- Monthly time off summary
- Project and task statistics
- Sales, leads, and opportunity statistics
- Employee birthday wishes
- Special day wishes (recurring yearly or one-time)
- All features toggleable from company Settings
- **Manual configuration only** - no external APIs for prayer times or calendars

---

## 2. What Was Planned

### Architecture
- **Single RPC endpoint** (`/web/dbsl_info_board/dashboard_data`) returning all dashboard data in one call to minimize network overhead
- **OWL component-based frontend** with a main dashboard component delegating to 12 specialized widget components
- **Company-level settings** using `res.company` boolean fields exposed through `res.config.settings`
- **4 new backend models** for data management (salat times, Ramadan schedule, notices, special days)
- **Pure Python calendar conversions** without external dependencies

### Data Flow
1. User opens Info Board from main menu
2. Main OWL component makes single RPC call
3. Controller checks enabled settings, fetches only relevant data
4. Data returned as JSON, distributed to child widgets via props

### Settings Toggle System
Each feature can be independently enabled/disabled from Settings > DBSL Info Board:
- General: Show Widgets
- Islamic: Salat Times, Ramadan Info
- Calendars: Hijri Calendar, Bangla Calendar
- Employee: Check-in Time, Work Schedule, Time Off Summary
- Business: Project Stats, Sales Stats
- Wishes: Birthday Wishes, Holidays, Notices

---

## 3. What Was Implemented

### Backend Models

| Model | File | Purpose |
|-------|------|---------|
| `dbsl.salat.time` | `models/dbsl_salat_time.py` | 5 daily prayer times (Float fields), date-specific overrides supported |
| `dbsl.ramadan.schedule` | `models/dbsl_ramadan_schedule.py` | Daily Ramadan schedule (Sehri/Iftar times, day 1-30), SQL constraints for uniqueness |
| `dbsl.notice` | `models/dbsl_notice.py` | Company notices with priority levels (Normal/Important/Urgent), HTML content |
| `dbsl.special.day` | `models/dbsl_special_day.py` | Special days with recurring yearly support |
| `menu.bookmark` | `models/menu_bookmark.py` | Quick access bookmarks (existing, retained) |
| `res.company` (extended) | `models/res_company.py` | 13 boolean toggle fields + announcement Char field |
| `res.config.settings` (extended) | `models/res_config_settings.py` | Related fields for all company settings |

### Calendar Utilities

| File | Function | Algorithm |
|------|----------|-----------|
| `models/dbsl_calendar_utils.py` | `gregorian_to_hijri()` | Kuwaiti algorithm - pure Python |
| `models/dbsl_calendar_utils.py` | `gregorian_to_bangla()` | Bangladesh revised calendar (new year April 14) - pure Python |

### Controller

| File | Endpoint | Description |
|------|----------|-------------|
| `controllers/dashboard.py` | `POST /web/dbsl_info_board/dashboard_data` | Single endpoint returning all dashboard data |

The controller includes helper methods for:
- `_get_settings()` - Company toggle states
- `_get_employee()` - Current user's employee record
- `_get_check_in()` - Today's first check-in from `hr.attendance`
- `_get_salat_times()` - Prayer times with upcoming prayer detection
- `_get_ramadan_info()` - Sehri/Iftar with passed-time logic
- `_get_calendars()` - English/Hijri/Bangla dates
- `_get_holidays()` - Upcoming from `resource.calendar.leaves`
- `_get_mandatory_days()` - From `hr.leave.mandatory.day`
- `_get_work_schedule()` - From `resource.calendar.attendance`
- `_get_notices()` - Active notices sorted by priority
- `_get_time_off()` - Monthly validated leaves summary
- `_get_project_stats()` - Task counts by state (done/pending/cancelled) + project completion
- `_get_sales_stats()` - Sale orders, leads, opportunities
- `_get_birthdays()` - Today's birthdays from `hr.employee`
- `_get_special_days()` - Today's special days (exact + recurring yearly)

### Frontend OWL Components (12 Widgets)

| Component | File | Features |
|-----------|------|----------|
| `InfoBoard` (main) | `static/src/components/info_board/` | Dashboard layout, RPC call, data distribution |
| `WidgetClock` | `static/src/components/widget_clock/` | Live clock, date, Hijri/Bangla calendar display |
| `WidgetCheckin` | `static/src/components/widget_checkin/` | Today's check-in time |
| `WidgetSalat` | `static/src/components/widget_salat/` | 5 prayer times grid, upcoming prayer highlighted |
| `WidgetRamadan` | `static/src/components/widget_ramadan/` | Sehri/Iftar times, day counter, smart passed-time logic |
| `WidgetNotice` | `static/src/components/widget_notice/` | Latest notice with priority-based styling |
| `WidgetHolidays` | `static/src/components/widget_holidays/` | Public holidays + mandatory days list |
| `WidgetSchedule` | `static/src/components/widget_schedule/` | Work schedule with today highlighted |
| `WidgetTimeoff` | `static/src/components/widget_timeoff/` | Monthly time off summary |
| `WidgetProjects` | `static/src/components/widget_projects/` | Task/project statistics |
| `WidgetSales` | `static/src/components/widget_sales/` | Sales, leads, opportunities |
| `WidgetBirthday` | `static/src/components/widget_birthday/` | Birthday + special day wishes |
| `WidgetAnnouncement` | `static/src/components/widget_announcement/` | Company announcement ticker |

### Backend Views

| View File | Contains |
|-----------|----------|
| `views/dbsl_info_board_views.xml` | Client action + root menu item |
| `views/dbsl_info_board_menus.xml` | Sub-menus: Notices, Configuration sub-menu |
| `views/dbsl_salat_time_views.xml` | List (editable) + form with float_time widgets |
| `views/dbsl_ramadan_schedule_views.xml` | List (editable) + form for daily Ramadan schedule |
| `views/dbsl_notice_views.xml` | Two actions (user/admin), list with priority decoration, form with Html editor |
| `views/dbsl_special_day_views.xml` | List (editable) + form |
| `views/menu_bookmark_views.xml` | Bookmark list (editable) |
| `views/res_config_setting_views.xml` | Settings page with 6 categorized toggle blocks |

### Security

| File | Access Rules |
|------|-------------|
| `security/ir.model.access.csv` | `group_user`: read-only for all models; `group_system`: full CRUD |

### Dependencies

```
web, hr, hr_attendance, hr_holidays, project, sale, crm, resource
```

---

## 4. Errors Encountered and Fixed

| Error | Cause | Fix |
|-------|-------|-----|
| `ModuleNotFoundError: No module named 'babel'` | System Python lacked Odoo dependencies | Created venv, installed requirements.txt |
| `psycopg2.errors.UniqueViolation` on `ir_act_window_path_unique` | `<field name="path">bookmarks</field>` in bookmark views conflicted with Odoo 18 unique path constraint | Removed the `path` field from `menu_bookmark_views.xml` |
| Wrong `addons_path` in `odoo.conf` | Pointed to non-existent old paths | Updated to correct project directory paths |

---

## 5. Improvements for Employee Engagement

These improvements can make the info board more attractive and useful for employees:

### Visual Enhancements
- **Animated weather widget** - Show current weather for the office location
- **Employee photo on birthday cards** - Display employee avatars with birthday messages
- **Confetti/animation effects** - Trigger celebrations for birthdays and special days
- **Dark mode support** - Allow employees to toggle between light and dark themes
- **Custom theme colors** - Let companies set brand colors for the dashboard

### Gamification
- **Employee of the month spotlight** - Highlight top performers
- **Task completion leaderboard** - Motivate with friendly competition
- **Achievement badges** - Award badges for milestones (100 tasks, 1 year, etc.)
- **Points/reward system** - Earn points for attendance streaks, task completion

### Social Features
- **Team shoutouts** - Let employees publicly appreciate colleagues
- **Mood/pulse survey** - Quick daily mood check (emoji-based)
- **Anonymous suggestion box** - Encourage feedback
- **Team activity feed** - Recent wins, completions, and milestones

### Productivity
- **Quick task creation** - Create tasks directly from the dashboard
- **Meeting countdown** - Show time until next meeting (calendar integration)
- **Focus timer/Pomodoro** - Built-in productivity timer
- **Daily goals tracker** - Set and track personal daily goals

### Wellness
- **Break reminder** - Nudge employees to take breaks
- **Water/hydration reminder** - Health-conscious prompts
- **Stretch/exercise suggestions** - Quick desk exercises
- **Mental health resources** - Links to wellness programs

---

## 6. Optional Features to Add

### High Priority (Recommended)

1. **Auto-refresh dashboard** - Periodically refresh data without page reload (configurable interval: 5/10/30 min)
2. **Notification system** - Browser notifications for new notices, upcoming prayers, break time
3. **CSV/Excel import for Ramadan schedule** - Bulk import 30 days of Sehri/Iftar times instead of manual entry
4. **CSV/Excel import for Salat times** - Bulk import yearly prayer times
5. **Multi-company support** - Different settings and data per company (partially implemented via company_id fields)
6. **Widget drag-and-drop layout** - Let users customize widget positions on their dashboard
7. **Print-friendly view** - Export the info board as PDF for notice boards

### Medium Priority

8. **External prayer time API integration** - Fetch from Aladhan API (api.aladhan.com) based on GPS coordinates
9. **Hijri calendar API** - Use external API for more accurate Hijri dates
10. **Email digest** - Daily/weekly email summary of dashboard info to employees
11. **Mobile-responsive layout** - Optimize for phone/tablet viewing
12. **Widget visibility per user role** - Show different widgets based on department/role
13. **Countdown to events** - Visual countdown timers for upcoming holidays, events
14. **Company events calendar** - Dedicated events management beyond holidays

### Low Priority (Nice to Have)

15. **RSS feed integration** - Show industry news or company blog posts
16. **Quick polls** - Run company-wide polls from the dashboard
17. **Department-wise attendance summary** - Show team attendance overview
18. **Training/course tracker** - Display assigned training progress
19. **Document quick links** - Pin important company documents
20. **Multi-language support** - Translate dashboard content (Bangla, Arabic, etc.)
21. **Attendance heatmap** - Visual representation of attendance patterns
22. **Sales target progress bars** - Visual goal tracking for sales teams

---

## 7. File Structure

```
custom_addons/dbsl_info_board/
├── __init__.py
├── __manifest__.py
├── DOCUMENTATION.md
├── controllers/
│   ├── __init__.py
│   ├── dashboard.py
│   └── menu_bookmark.py
├── models/
│   ├── __init__.py
│   ├── dbsl_calendar_utils.py
│   ├── dbsl_notice.py
│   ├── dbsl_ramadan_schedule.py
│   ├── dbsl_salat_time.py
│   ├── dbsl_special_day.py
│   ├── menu_bookmark.py
│   ├── res_company.py
│   └── res_config_settings.py
├── security/
│   └── ir.model.access.csv
├── static/
│   ├── description/
│   │   └── banner.png
│   └── src/
│       ├── components/
│       │   ├── add_bookmark/
│       │   ├── bookmark/
│       │   ├── info_board/
│       │   ├── widget_announcement/
│       │   ├── widget_birthday/
│       │   ├── widget_checkin/
│       │   ├── widget_clock/
│       │   ├── widget_holidays/
│       │   ├── widget_notice/
│       │   ├── widget_projects/
│       │   ├── widget_ramadan/
│       │   ├── widget_salat/
│       │   ├── widget_sales/
│       │   ├── widget_schedule/
│       │   └── widget_timeoff/
│       └── webclient/
│           └── navbar/
└── views/
    ├── dbsl_info_board_menus.xml
    ├── dbsl_info_board_views.xml
    ├── dbsl_notice_views.xml
    ├── dbsl_ramadan_schedule_views.xml
    ├── dbsl_salat_time_views.xml
    ├── dbsl_special_day_views.xml
    ├── menu_bookmark_views.xml
    └── res_config_setting_views.xml
```

---

## 8. How to Use

### Installation
1. Place the `dbsl_info_board` folder in your Odoo `custom_addons` directory
2. Update the Apps list in Odoo (Settings > Apps > Update Apps List)
3. Search for "DBSL Info Board" and click Install

### Configuration
1. Go to **Settings > DBSL Info Board**
2. Toggle the features you want to enable/disable
3. Go to **Info Board > Configuration** to manage:
   - Salat Times (daily prayer schedule)
   - Ramadan Schedule (Sehri/Iftar times per day)
   - Notices (company announcements)
   - Special Days (birthdays, holidays, events)

### Access
- Click the **Info Board** menu item in the main navigation
- The dashboard shows all enabled widgets with live data

---

*Document generated during module development session.*
*Last updated: February 2026*
