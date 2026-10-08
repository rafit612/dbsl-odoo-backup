# Advance Aggregate Limited: hourly overtime and location rates

Odoo 19 Community, currency JMD. Revised 2026-10-04 after reading the client's file `Hourly Work Rules.docx` and the chat. Replaces the first draft (separate bridge module).

## Status (2026-10-05)

Built and tested. 13 automated tests pass (tag `dotbd_overtime`): with both modules together, with the suite alone (Cybrosys test skipped), and Cybrosys installs alone.

**`dotbd_hr_zk_attendance_suite` 19.0.8.14.0**

- Public-holiday overtime rule, overtime type label (OT / RDOT / HOT).
- Weekly rule that counts regular hours only, so daily and weekly overtime never overlap.
- Work location on device and attendance, rates by location with date ranges, "apply to recorded overtime".
- Approvals kept when core rebuilds the week's overtime lines.
- DotBD Payroll: overtime and location-allowance components, hours breakdown on the payslip with its own copy of hours and rates, manual correction logged in the payslip history.
- Setup wizard (rules, Jamaica holidays, locations, payroll template, employees, review). It also sets the module's Weekend Days to the rest days of the company schedule.
- `hr.employee._dotbd_hour_breakdown()`: the single source of paid hours for both payslip applications.

**`hr_payroll_community` 19.0.1.0.2**

- Worked-day lines REG / OT / RDOT / HOT / LOC (+ OTPEND, information only) with an Amount column, refreshed each time a draft payslip is computed.
- Salary rules REG, OT, RDOT, HOT, LOC and two structures: "Hourly Pay + Overtime", "Salary + Overtime".
- On the contract: "Wage Is" (monthly salary / hourly rate) and hours per month.
- Without our suite installed, nothing changes.

**Bugs found by the six-employee scenario and fixed**

| Where | Bug | Effect before the fix |
|---|---|---|
| Suite, attendance summary | A day started and ended in the logged-in user's timezone | From the monthly cron (no timezone) a Jamaican holiday covered two days and one worked day was lost |
| Suite, payslip | Public holidays counted on UTC dates | 2 holidays counted instead of 1, working days 8 instead of 9 |
| Suite, settings | Weekend Days default to Friday + Saturday, overtime uses the schedule | Fridays not counted as worked, Sundays counted as absent, absent fines charged wrongly |
| Suite, payslip | A worked public holiday was not a present day | Per-day allowance not paid for the holiday worked |
| Suite, fine rules | Notes contained `&times;` / `&divide;` | Shown literally on the payslip |
| Cybrosys, salary rule | `safe_eval(..., nocopy=True)`, an argument Odoo 19 removed | Every salary rule with a Python condition failed with "Wrong python condition" |

**The six scenarios** (`tests/test_dotbd_overtime_scenarios.py`; 850/h, period 18-31 May 2026, Labour Day 25 May)

| Employee | Situation | Gross | Deductions | Net |
|---|---|---:|---:|---:|
| Alicia | 9 normal days, 5 % performance bonus | 84,735.00 | 1,836.00 | 82,899.00 |
| Brian | 10 h overtime at 1.5 | 93,450.00 | 1,836.00 | 91,614.00 |
| Carla | 13 h on rest days at 2.0 | 103,800.00 | 1,836.00 | 101,964.00 |
| Devon | 8 h on Labour Day at 2.0; 2 h overtime refused | 94,800.00 | 1,836.00 | 92,964.00 |
| Erica | Site B (900/h, 1.75, 2.5, 500/day), one day at Quarry A, 1 of 2 h approved | 115,975.00 | 1,932.00 | 114,043.00 |
| Fabian | 3 late arrivals, 1 absent day | 72,125.00 | 3,493.75 | 68,631.25 |

All include transport 5,000, meal 500 per present day, Christmas bonus 10,000 and NIS 3 %. The Cybrosys payslip gives the same REG / OT / RDOT / HOT / LOC amounts.

**Not done**

- Click-through of the screens in a browser, user guide.
- Cybrosys payslip PDF: overtime shows as normal lines; no separate hours table.
- Allowances, fines and bonuses of DotBD Payroll are not copied to the Cybrosys payslip (only hour-based pay is shared).
- Week start is Monday (core); not configurable.

**Behaviour to tell the client**

- Rest days are the days without hours in the working schedule.
- Attendance dated before the employee record's start date has no schedule, so it is all treated as rest-day work.
- Refused overtime, and the unapproved part of a partly approved line, is not paid at all, not even as regular time.
- "% of basic" festive bonus on an hourly template takes a percentage of the hourly rate. Use a fixed or "% of gross" bonus for hourly staff.
- Unpaid-leave rules "per day from basic" and the automatic absence fine also divide the hourly rate. Use fixed amounts for hourly staff.

## 0. This folder

| Folder | What it is | Changed so far |
|---|---|---|
| `dotbd_hr_zk_attendance_suite` | Copy of our suite 19.0.8.13.1 | Display name only: "... (Advance Aggregate Edition)" |
| `dotbd_kormi_hr` | Copy, required dependency of the suite | Nothing |
| `hr_payroll_community` | Client's Cybrosys payroll 19.0.1.0.1, from the zip | Nothing |

**Technical names are kept on purpose.** The client already has these modules installed with data. A new technical name would make Odoo treat it as a different module: every XML id, saved record link and config parameter (`dotbd_hr_zk_attendance_suite.*`) would be orphaned. Only the display name and version change.

## 1. What the client actually asked

From the chat and the Word file:

1. Overtime paid from **approved** overtime, at 1.5× or 2× of base pay.
2. The four-row rules table, plus "daily hours > 8 is also overtime".
3. "Possibly create a new type label overtime which operates on the rules above."
4. Different rate based on location.
5. His example screenshot is **our DotBD Payroll** salary template "Contractor": wage type Hourly, components `SAL` fixed 850, `OT` 150 % of basic, `HOT` 200 % of basic.

Point 5 matters. He tried to build it in our screen and it cannot work today: "150 % of basic" pays 1.5× of the **whole** basic, not 1.5× of the overtime hours. That is the real gap.

## 2. Thinking as the HR manager

What my boss wants, in his words: *"People clock in on the machine. I approve the extra hours. Payroll pays the right rate without me doing arithmetic."*

What I need to be able to do every pay period:

| Step | What I do | What I expect to see |
|---|---|---|
| 1 | Nothing. Staff punch on the ZKTeco device | Attendance rows appear on their own |
| 2 | Open "Overtime to approve" | One line per employee per day: hours, type (Overtime / Rest day / Holiday), rate, location |
| 3 | Approve, refuse, or change the hours | Only approved hours go to pay. My name and the time are recorded |
| 4 | Generate payslips | Regular hours, Overtime 1.5×, Rest-day 2.0×, Holiday 2.0×, location adjustment, gross, deductions, net, each on its own line |
| 5 | Somebody disputes a payslip | I can open the payslip line and see which days and punches produced those hours |

Things that would make me distrust the system, so they must not happen:

- The same hour paid twice (once as daily overtime, once as weekly overtime).
- Overtime paid before I approved it.
- A rate change today silently changing last month's payslips.
- Having to ask a developer to change 1.5 to 1.75.
- A public holiday worked being paid as a normal day because nobody entered the holiday.

One setup task I accept doing once: enter rest days per employee, the Jamaican public holidays for the year, and the rates per location. A wizard should do this with me.

## 3. Thinking as the developer

### 3.1 The finding that changes the design

Odoo 19 core `hr_attendance` already ships an overtime rule engine. We do not need to write a classification engine.

| Client rule | Core Odoo 19 feature | Gap |
|---|---|---|
| Daily > 8 h is overtime, 1.5× | `hr.attendance.overtime.rule`, based on Quantity, period Day, expected 8, rate 1.5 | None |
| Weekly > 40 h is overtime, 1.5× | Same model, period Week, expected 40, rate 1.5 | None |
| Rest day, 2.0× | Rule based on Timing, "On any non-working day", rate 2.0 | None |
| Public holiday, 2.0× | Not available. Core source has it as a commented-out TODO | **We add it** |
| No double pay | Ruleset "Rate Combination Mode = Maximum Rate" | None |
| Approved overtime only | `hr.attendance.overtime.line.status` (to approve / approved / refused), company setting "by manager" | None |
| Per-employee policy | `hr.version.ruleset_id` | None |
| Rate by location | Not available | **We add it** |
| Reaches the payslip | Neither Cybrosys nor DotBD Payroll reads overtime lines | **We add it** |

So the work is three additions and one wizard, not a new engine.

### 3.2 What we change, per module

**A. `dotbd_hr_zk_attendance_suite` (ours)**

1. Overtime rule: new timing type "On a public holiday", reading the company holiday calendar (`resource.calendar.leaves` without a resource), which the suite already uses in its reports.
2. Location:
   - `work_location_id` on the biometric device.
   - `work_location_id` on `hr.attendance`, filled from the device of the punch, else the employee's default location. Editable by HR.
   - A location rate table: location, overtime type (overtime / rest day / holiday), multiplier, optional hourly rate override, optional allowance, date from / to, company.
   - When an overtime line is created, its `amount_rate` is taken from the location table if a row matches, else from the rule.
3. Overtime type label on the overtime line (`OT`, `RDOT`, `HOT`), which is the "new type label" the client asked for.
4. DotBD Payroll: a new component calculation type **"Overtime hours × hourly rate × multiplier"**, linked to an overtime type. This fixes his `OT 150 %` template so it means what he expects.
5. Payslip stores hours, rate and multiplier per line at generation time (snapshot), and links back to the overtime lines for audit.

**B. `hr_payroll_community` (Cybrosys)**

Small, additive only, so their updates can still be merged:

1. `get_worked_day_lines()` appends `OT`, `RDOT`, `HOT` lines with approved hours for the period.
2. Salary rules `REG`, `OT`, `RDOT`, `HOT`, `LOC` in a new structure "Hourly + Overtime", loaded by the wizard.
3. Payslip report section for the breakdown.

To keep the Cybrosys copy clean, this code lives in our suite behind the existing "is `hr.payslip` present" guard (the suite already extends `hr.payslip` this way for late check-in). The Cybrosys folder is then only touched if a bug in it blocks us.

### 3.3 How the pieces connect

```
ZKTeco device ──punch──► hr.attendance (+ location from device)
                              │  core Odoo 19 overtime ruleset
                              ▼
                 hr.attendance.overtime.line
                 hours, type OT/RDOT/HOT, rate (location table wins)
                              │  HR approves
                              ▼
         ┌────────────────────┴────────────────────┐
   DotBD Payroll payslip                  Cybrosys hr.payslip
   (component type "overtime")            (worked-day lines + rules)
```

One source of truth: the approved overtime line. Both payroll screens read the same lines, so they can never disagree.

### 3.4 Problem-solving order

1. Reproduce: install the three modules on a clean database, create one hourly employee, one week of punches covering every case.
2. Prove core does what the table says, with no code: configure the ruleset by hand, check the generated overtime lines. Fix our assumptions before writing anything.
3. Check the suite does not fight core: the suite auto-closes and re-pairs attendance. Confirm overtime lines are recomputed after a review correction.
4. Add the holiday timing type. Test.
5. Add location on device and attendance, then the rate table. Test.
6. Connect DotBD Payroll. Test against a hand-calculated payslip.
7. Connect Cybrosys payslip. Same test, same numbers.
8. Wizard last, because it only automates steps already proven by hand.

### 3.5 Test week (one employee, Location A, rest day Sunday, Monday is a holiday)

| Day | Hours | Expected |
|---|---|---|
| Mon (holiday) | 6 | 6 HOT |
| Tue | 10 | 8 REG + 2 OT |
| Wed | 10 | 8 REG + 2 OT |
| Thu | 10 | 8 REG + 2 OT |
| Fri | 10 | 8 REG + 2 OT |
| Sat | 10 | 8 REG + 2 OT (regular total reaches 40) |
| Sun (rest day) | 5 | 5 RDOT |

Total 61 h = 40 REG + 10 OT + 5 RDOT + 6 HOT, no hour counted twice. A second week with an extra normal day checks the weekly rule: once regular hours pass 40, further hours go to OT. Repeat at Location B (1.75× / 2.5×) to check the location table.

## 4. Setup wizard: "Load Jamaica hourly overtime structure"

Runs once, safe to run again (matches by code, no duplicates), ends with a preview.

1. Policy: 8 h day, 40 h week, week start day, approval by manager.
2. Creates the ruleset "Jamaica Hourly" with the four rules, combination mode Maximum.
3. Holidays: adds the year's Jamaican public holidays to the company calendar. HR confirms the list before it is written.
4. Locations: grid of work locations with their multipliers and allowance. Presets: Standard 1.0 / 1.5 / 2.0 / 2.0.
5. Payroll: creates the overtime components on the chosen DotBD salary template, and the Cybrosys structure and rules if that module is installed.
6. Employees: sets ruleset, default location and rest days on the selected employees.
7. Review and apply.

## 5. Phases

| Phase | Work | Effort |
|---|---|---|
| 1 | Clean database, manual proof with core rulesets, conflict check with the suite | 1 day |
| 2 | Holiday timing type, overtime type label | 1 day |
| 3 | Location on device and attendance, rate table, rate lookup | 1.5 days |
| 4 | DotBD Payroll overtime component, snapshot, payslip PDF | 1.5 days |
| 5 | Cybrosys payslip lines, rules, report | 1 day |
| 6 | Wizard | 1.5 days |
| 7 | Tests, user guide, version bump, delivery | 1 day |

About 8.5 days, down from 11 in the first draft because core supplies the engine.

## 6. To confirm with the client

1. **Which payslip does he pay from: DotBD Payroll or the Cybrosys one?** His screenshot is DotBD; in chat he said he uses Cybrosys. Supporting one cuts phase 4 or 5.
2. Location: does it change the multiplier, the hourly rate, or both?
3. Is location known from the device the employee punches on? (Default assumption: yes.)
4. Do rest-day and holiday hours count toward the weekly 40? (Default: no.)
5. Which day does the payroll week start? (Default: Monday.)
6. Are meal breaks deducted? (Default: no.)
7. Which version of our suite is installed on his server? Needed for the upgrade path.

## 7. Risks

- The quoted price in chat was for configuration. This is development: three features and a wizard.
- Weekly rule across a pay-period boundary: a week that straddles two periods must be evaluated as a whole week. Covered by core's week period, to be verified in phase 1.
- Core overtime methods carry "TO REMOVE IN MASTER" comments. We extend the v2 methods only.
- Adding stored fields means a version bump, or Odoo.sh crashes on a missing column.
