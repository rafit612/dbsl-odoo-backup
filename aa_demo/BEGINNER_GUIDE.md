# Beginner guide: Odoo 19 Community + our ZKTeco module on this machine

This guide covers two things:

- Part A: start Odoo on this computer with demo data.
- Part B: configure hourly overtime in our module, step by step.

## Part A. Run Odoo locally

### What is already prepared

| Item | Value |
|---|---|
| Address | http://localhost:8175 |
| Login | `admin` / `admin` |
| Database | `aa_demo` |
| Our modules | `~/Downloads/odoo/client_advance_aggregate/` |
| Scripts and logs | `~/Downloads/odoo/aa_demo/` |

The database contains Odoo's own demo data (about 20 sample employees) plus six example employees for the overtime scenario: Alicia, Brian, Carla, Devon, Erica and Fabian.

### The three scripts

Open a terminal and run them from `~/Downloads/odoo/aa_demo/`.

| Script | What it does | When to use |
|---|---|---|
| `./1_create.sh` | Deletes the `aa_demo` database and builds a fresh one with demo data and our module. Takes about 2 minutes. | Only when you want to start again from zero |
| `./2_load_scenario.sh` | Adds the six example employees, their punches, overtime and payslips. | Once, right after `1_create.sh` |
| `./3_start.sh` | Starts Odoo. Keep the terminal open. Stop with Ctrl+C. | Every time you want to use Odoo |

Day to day you only need `./3_start.sh`, then open http://localhost:8175 in the browser.

### If something does not work

| Problem | Fix |
|---|---|
| Browser says "cannot connect" | Odoo is not running. Run `./3_start.sh`. |
| `3_start.sh` says "Address already in use" | Odoo is already running in another terminal. Use that one. |
| "connection to server ... failed" | PostgreSQL is stopped. Start it: `/usr/lib/postgresql/18/bin/pg_ctl -D ~/Downloads/odoo/pgdata -l ~/Downloads/odoo/pgdata/server.log -o "-p 5433 -k /tmp" start` |
| A screen shows an error | Read the end of `server.log` in the `aa_demo` folder. |
| You changed Python code in the module | Stop Odoo (Ctrl+C), then run `./3_start.sh -u dotbd_hr_zk_attendance_suite`. A browser refresh is not enough. |

## Part B. Configure hourly overtime

Follow the steps in order. Each step says where to click.

### Step 1. Give your user access

Without this the menus are hidden.

1. Settings → Users & Companies → Users → open your user.
2. Tick **Show DotBD Payroll**.
3. Give the attendance role **ZK Attendance: Administrator**.
4. Save and refresh the browser.

In the demo database this is already done for `admin`.

### Step 2. Set the working schedule

The working schedule decides which days are working days and which are rest days. A day with no hours in the schedule is a rest day.

1. Employees → Configuration → Employee → Working Schedules.
2. Open the company schedule. Keep hours only on the days people work, for example Monday to Friday 08:00 to 16:00.
3. Set the **Timezone** to the client's timezone (`America/Jamaica`).
4. If one employee has different days off, create a second schedule and select it on that employee.

### Step 3. Create the work locations

1. Employees → Configuration → Employee → Work Locations.
2. Create one record per site, for example "Quarry A" and "Site B".
3. On each employee, set the usual **Work Location**.
4. On each ZKTeco device (Attendances → ZKTeco Devices → Devices → open the device), set **Work Location**. A punch on that device then counts as work at that site.

### Step 4. Set the hourly rate

1. Open the employee, go to the payroll or contract section, and enter the **Wage**. For an hourly-paid employee the wage is the rate for one hour, for example 850.
2. Check the start date of the employee record. Attendance dated before that start date has no schedule, and the system treats all of it as rest-day work.

### What is already there after installing the module

You do not have to create the rules or the salary structure. Both are installed with the module and both can be edited.

| Predefined item | Where to open it | What you can edit |
|---|---|---|
| Rule set "Hourly Work Rules" with 4 rules: Daily overtime (8 h, 1.5), Weekly overtime (40 h, 1.5), Rest-day work (2.0), Public-holiday work (2.0) | DotBD Payroll → Overtime → Overtime Rules | Hours, rate, name of each rule; add or remove rules |
| Salary template "Hourly + Overtime" with components OT, RDOT, HOT, LOC | DotBD Payroll → Configuration → Salary Templates | Add allowances, deductions, fines; rename lines |

Your edits are kept when the module is upgraded. The rate on a rule is shown as a percentage: 150% means 1.5.

What still has to be done for each company: the working schedule, the public holidays, the locations, and giving the rule set to the employees. The wizard in Step 5 does the last three.

### Step 5. Run the setup wizard

The wizard opens with the values of the predefined rules. Change a number here and it updates the same rules; it does not create a second set.

1. DotBD Payroll → Overtime → **Hourly Overtime Setup**.
2. Tab **1. Rules**: hours per day (8), hours per week (40), the three multipliers (1.5, 2.0, 2.0), and whether overtime must be approved.
3. Tab **2. Public Holidays**: choose Jamaica and the year. Untick any date that is wrong. Dates already in the calendar are skipped.
4. Tab **3. Locations**: one line per site with its multipliers, hourly rate and daily allowance. Leave it empty if all sites use the default rates.
5. Tab **4. Payroll**: choose the salary template to add overtime to, for example "Contractor".
6. Tab **5. Employees**: choose the employees who follow these rules.
7. Tab **6. Review**: read the summary of what will be created.
8. Click **Apply**.

You can run the wizard again later. It updates what exists and does not create duplicates.

### Step 6. Assign the salary template

1. DotBD Payroll → Salary → Salary Assignments → New.
2. Choose the employee and the template, then **Activate**.

### Step 7. Daily work: approve overtime

1. Staff punch on the device. Attendance appears under Attendances.
2. DotBD Payroll → Overtime → **Overtime Approval**.
3. Each line shows the employee, the day, the type (Overtime, Rest Day, Holiday), the location, the hours found and the rate.
4. Tick the lines and click **Approve** or **Refuse**. To pay fewer hours, change **Hours to Pay** first.

Refused hours are not paid at all, not even at the regular rate.

### Step 8. Generate payslips

1. DotBD Payroll → Payslips → Generate Payslips. Choose the period and the employees.
2. Open a payslip. The **Hours Breakdown** tab lists every day with its hours, rate and multiplier.
3. If a yellow warning says some overtime is not approved, approve it in Step 7 and click **Recalculate**.
4. Click **Confirm** when the payslip is right.

### Step 9. Change a rate later

1. DotBD Payroll → Overtime → **Rates by Location**.
2. To change rates from a certain date, put an end date on the current row and create a new row starting the next day.
3. Click **Apply to Recorded Overtime** to update overtime that is already recorded. Approvals are kept. Confirmed payslips do not change.

## Try it with the demo data

| To see | Where to look |
|---|---|
| Daily overtime at 1.5 | Brian's payslip |
| Rest-day work at 2.0 | Carla's payslip |
| Holiday work, and a refused overtime | Devon's payslip and his lines in Overtime Approval (filter Refused) |
| Rates by location | Erica's payslip, and Rates by Location → Site B |
| Late and absent deductions | Fabian's payslip |
| The rules themselves | DotBD Payroll → Overtime → Overtime Rules → "Hourly Work Rules" |

The six payslips cover 18 to 31 May 2026. To find them quickly, open DotBD Payroll → Payslips and search for the employee name.
