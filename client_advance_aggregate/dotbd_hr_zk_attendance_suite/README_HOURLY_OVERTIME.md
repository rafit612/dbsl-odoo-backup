# Hourly overtime and rates by location: setup guide

Module: `dotbd_hr_zk_attendance_suite` 19.0.8.16.0, for Odoo 19 Community.

This guide takes you from installation to a paid payslip. Follow the parts in order.

## What the module does

Staff punch on the ZKTeco device. The system sorts each day's hours, you approve the overtime, and the payslip pays only what you approved.

| Work condition | Classification | Rate |
|---|---|---|
| Normal working day, up to 8 h a day and 40 h a week | Regular | 1.0× |
| More than 8 h in a day, or more than 40 h in a week | Overtime | 1.5× |
| Employee rest day | Rest-day overtime | 2.0× |
| Public holiday | Holiday overtime | 2.0× |

- An hour is never paid twice. If the daily and the weekly rule both cover an hour, it is overtime once.
- Each work location can have its own multipliers, hourly rate and daily allowance.
- A payslip keeps its own copy of hours and rates. Changing a rate later does not change it.

## Part 1. Install or upgrade

The zip contains two folders. Both are required.

| Folder | Purpose |
|---|---|
| `dotbd_hr_zk_attendance_suite` | Attendance, overtime and payroll |
| `dotbd_kormi_hr` | Required dependency |

**New installation**

1. Unzip both folders into the server's addons folder.
2. Restart Odoo.
3. Apps → Update Apps List → search "ZKteco" → Activate.

**Upgrade of an existing installation**

1. Back up the database.
2. Stop the Odoo service.
3. Replace both folders with the ones from the zip.
4. Run the upgrade once: `odoo-bin -c <your config> -d <database> -u dotbd_hr_zk_attendance_suite --stop-after-init`
5. Start the Odoo service.

The upgrade runs a migration script (`migrations/19.0.8.16.0/post-migrate.py`). It labels the overtime lines that already exist with their type and location, and removes a broken view that older versions could leave on the payslip form of the "Odoo 19 HR Payroll" application. It does not change hours, rates or approvals.

## Part 2. Access

Without this the menus are hidden.

1. Settings → Users & Companies → Users → open the user.
2. Tick **Show DotBD Payroll**.
3. Give the role **ZK Attendance: Administrator**.
4. Save and refresh the browser. The **DotBD Payroll** app appears.

## Part 3. Company basics

**Working schedule.** It decides working days and rest days.

1. Employees → Configuration → Employee → Working Schedules.
2. Open the company schedule. Keep hours only on working days, for example Monday to Friday 08:00–16:00. A day with no hours is a rest day.
3. Set the timezone, for example `America/Jamaica`.

**Work locations.**

1. Employees → Configuration → Employee → Work Locations.
2. Create one per site.

**Devices.**

1. Attendances → ZKTeco Devices → Devices → open each device.
2. Set its **Work Location**. A punch on that device counts as work at that site.

## Part 4. Employees

For each employee:

1. Set the **Working Schedule**, only if it differs from the company's.
2. Set the **Work Location**.
3. Enter the **Wage**. For hourly staff this is the rate for one hour.
4. Enter the **ZK Device User ID**.
5. Check the start date of the employee record. Punches dated before it have no schedule and are all treated as rest-day work.

## Part 5. What is predefined

These are installed with the module. You can edit all of them, and an upgrade does not overwrite your changes.

| Item | Where | Content |
|---|---|---|
| Rule set "Hourly Work Rules" | DotBD Payroll → Overtime → Overtime Rules | Daily overtime (8 h, 150%), Weekly overtime (40 h, 150%), Rest-day work (200%), Public-holiday work (200%) |
| Template "Hourly + Overtime" | DotBD Payroll → Configuration → Salary Templates | Overtime, Rest-Day Overtime, Holiday Overtime, Location Allowance |
| Template "Jamaica — Hourly + Overtime" | Same menu | The four lines above, plus NIS, NHT and Education Tax |

On a rule, the rate is shown as a percentage: 150% means 1.5×.

### The Jamaica template

| Deduction | Rate in the template | Basis |
|---|---|---|
| NIS | 3% | Gross earnings |
| NHT | 2% | Gross earnings |
| Education Tax | 2.1825% | Gross earnings. This equals 2.25% of gross less NIS. |

Not included, to be added or handled separately:

- PAYE income tax, because it depends on the annual threshold.
- The NIS annual ceiling on insurable earnings.
- Employer contributions (NIS, NHT, Education Tax, HEART).

Rates change. Check them with Tax Administration Jamaica before processing payroll, and edit the percentages in the template if they differ.

## Part 6. Run the setup wizard

DotBD Payroll → Overtime → **Hourly Overtime Setup**

| Tab | What to enter |
|---|---|
| 1. Rules | Hours per day (8), hours per week (40), the three multipliers. Keep "Overtime must be approved" ticked. |
| 2. Public Holidays | Jamaica and the year. Untick any wrong date. Dates already in the calendar are skipped. |
| 3. Locations | One line per site with its own multipliers, hourly rate and allowance per day. Leave empty if all sites use the default rates. |
| 4. Payroll | The salary template that receives the overtime lines. |
| 5. Employees | The employees who follow these rules. |
| 6. Review | A summary of what will be created or changed. |

Click **Apply**. The wizard adds the holidays, sets the location rates, gives the rule set to the employees, and sets the module's Weekend Days to the rest days of the company schedule.

The wizard opens with the current values of the predefined rules. Running it again updates the same records and creates no duplicates. Run it again each year for the new holidays.

Check the holiday list against the official announcement before applying.

## Part 7. Salary assignment

1. DotBD Payroll → Salary → Salary Assignments → New.
2. Choose the employee and the template.
3. Click **Activate**.

For many employees, use Bulk Salary Assignment in the same menu.

## Part 8. Test before going live

1. Create one attendance for a test employee: a normal day, 08:00 to 18:00.
2. Open DotBD Payroll → Overtime → Overtime Approval.
3. Expect one line: 2 hours, type Overtime, rate 1.5, status To Approve.
4. Repeat on a rest day and on a public holiday. Expect type Rest Day and Holiday at 2.0.

If every hour shows as Rest Day, the employee's working schedule or start date is wrong (Part 4, step 5).

## Part 9. Every pay period

1. **Punch.** Staff use the device.
2. **Approve.** Overtime Approval → tick the lines → Approve or Refuse. To pay fewer hours, change **Hours to Pay** first.
3. **Generate.** DotBD Payroll → Payslips → Generate Payslips.
4. **Check.** Open a payslip, tab **Hours Breakdown**. A yellow warning means some overtime is not approved yet. Approve it and click **Recalculate**.
5. **Confirm**, then print or email.

Refused overtime, and the unapproved part of a partly approved line, is not paid at all.

To correct hours by hand on a draft payslip: turn on Manual Override, edit the rows in Hours Breakdown, click Recalculate. Each change is written to the payslip history.

## Part 10. Changes later

| To change | Where |
|---|---|
| A multiplier for everyone | Overtime Rules → open the rule → change the rate → Regenerate overtimes |
| Rates for one site | Overtime → Rates by Location. Put an end date on the old row, add a new row, then click Apply to Recorded Overtime |
| Next year's holidays | Run the wizard again with the new year |
| A new employee | Parts 4 and 7, then add the employee in the wizard's Employees tab |

Approvals are kept when rates change. Confirmed payslips never change.

## Worked examples

Hourly rate 850, two-week period that includes one public holiday.

| Employee | Situation | Calculation |
|---|---|---|
| Alicia | 8 h every day, 72 h | Regular 72 × 850 = 61,200 |
| Brian | 10 h a day for 5 days | Overtime 10 × 850 × 1.5 = 12,750 |
| Carla | Saturday 8 h and Sunday 5 h | Rest-day 13 × 850 × 2.0 = 22,100 |
| Devon | 8 h on the public holiday; 2 h overtime refused | Holiday 8 × 850 × 2.0 = 13,600; refused hours 0 |
| Erica | Site with its own rates: 900/h, 1.75×, 2.5×, 500 a day | Overtime 7 × 900 × 1.75 = 11,025; Holiday 6 × 900 × 2.5 = 13,500; Allowance 9 × 500 = 4,500 |

## Good to know

- The week for the 40-hour rule runs Monday to Sunday.
- Meal breaks are deducted only if the working schedule has a break line.
- The predefined rule set is shared by all companies in the database. Companies that need different rates need their own copy.
- On an hourly template, avoid "% of Basic" for bonuses, unpaid-leave rules and the automatic absence fine: basic is the rate of one hour. Use fixed amounts, "% of Gross" bonuses, or "Percentage of Gross Earnings" deductions.

## For developers

Automated tests: `--test-tags=dotbd_overtime` (15 tests, including six employees from punch to payslip).
