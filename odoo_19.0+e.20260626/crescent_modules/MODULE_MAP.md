# Crescent custom modules: map of files and links

Generated 2026-10-30 with graphify (AST for .py/.js) plus an Odoo-aware extractor for .xml, .csv, .css/.scss, .html, .md/.txt, manifests, models, xml ids, routes and asset bundles.

Open the interactive maps in a browser:

- `graphify-out/module_map.html`: **module-to-module map** (15 modules + the Odoo core modules they depend on). Start here.
- `graphify-out/graph.html`: full graph, every file, class, function, view, model and route (4,471 nodes, 9,726 edges).
- `graphify-out/GRAPH_REPORT.md`: graphify audit report (hub nodes, communities, surprising links).
- `graphify-out/graph.json`: raw graph for queries (`graphify query "..."`, `graphify path A B`).

## 1. Dependency tree (manifest `depends`)

```

dev_bi_attendance
  +- dev_garage_workshop
    +- dev_garage_management
      +- dev_employee_purchase_request
dev_bi_attendance_portal
dev_bi_employee_tax_deduction
dev_bi_hr_bonus
dev_employee_promotion
dev_fleet_training_analysis_report
  +- dev_garage_workshop
    +- dev_garage_management
      +- dev_employee_purchase_request
dev_payment_approval
dev_payslip_report_pdf_xls
dev_training_analysis_report
  +- dev_employee_training
dev_vehicle_incident
  +- dev_garage_workshop
    +- dev_garage_management
      +- dev_employee_purchase_request
dotbd_hr_zk_attendance_suite
```

Reading it: a module on a line needs the modules indented under it. `dev_garage_workshop` is the hub: attendance, fleet training report and incident modules all sit on top of it.

## 2. Who connects to whom

| Module | Needs (custom) | Used by (custom) | Needs (Odoo core) |
|---|---|---|---|
| dev_bi_attendance | dev_garage_workshop | - | hr_attendance, hr_holidays, hr_payroll |
| dev_bi_attendance_portal | - | - | hr_attendance |
| dev_bi_employee_tax_deduction | - | - | hr_payroll |
| dev_bi_hr_bonus | - | - | hr, hr_payroll |
| dev_employee_promotion | - | - | hr |
| dev_employee_purchase_request | - | dev_garage_management | hr, purchase |
| dev_employee_training | - | dev_training_analysis_report | hr |
| dev_fleet_training_analysis_report | dev_garage_workshop | - | hr |
| dev_garage_management | dev_employee_purchase_request | dev_garage_workshop | sale_management, sale_stock, purchase, crm, fleet, project, hr_timesheet, portal, website, rating, calendar |
| dev_garage_workshop | dev_garage_management | dev_bi_attendance, dev_fleet_training_analysis_report, dev_vehicle_incident | mail, fleet, hr, stock, account, utm, project, maintenance, sale_management, contacts, repair, calendar, sale_project, hr_payroll |
| dev_payment_approval | - | - | account |
| dev_payslip_report_pdf_xls | - | - | hr_payroll |
| dev_training_analysis_report | dev_employee_training | - | hr |
| dev_vehicle_incident | dev_garage_workshop | - | mail, fleet, hr |
| dotbd_hr_zk_attendance_suite | - | - | base_setup, hr_attendance, hr_holidays |

## 3. Hidden links (not in `depends`)

These are the links that matter when you change code: two modules that never declare a dependency but touch the same data.

### 3a. Same model extended by several custom modules

| Model | Modules extending it | Risk |
|---|---|---|
| purchase.request | dev_employee_purchase_request, dev_garage_management | Low: garage_management extends the request defined in dev_employee_purchase_request |
| hr.employee | dev_bi_attendance, dev_bi_attendance_portal, dev_employee_promotion, dev_employee_training, dev_garage_workshop, dotbd_hr_zk_attendance_suite | Low: each adds its own fields/tabs |
| hr.payslip | dev_bi_attendance, dev_bi_employee_tax_deduction, dev_bi_hr_bonus, dotbd_hr_zk_attendance_suite | Medium: 4 modules add fields; only compute_sheet overridden once |
| account.payment | dev_garage_workshop, dev_payment_approval | Low now; high if the dead workshop file is enabled |
| res.users | dev_garage_workshop, dotbd_hr_zk_attendance_suite | Low |
| calendar.event | dev_garage_management, dev_garage_workshop | Low |
| hr.attendance | dev_bi_attendance, dotbd_hr_zk_attendance_suite | Medium: dev_bi_attendance and ZK suite both handle lateness |
| fleet.vehicle.model | dev_garage_management, dev_garage_workshop | Low |
| res.config.settings | dev_garage_management, dev_garage_workshop, dotbd_hr_zk_attendance_suite | Low: separate parameters |

### 3b. Cross-module references to xml ids (views, menus, groups, templates)

| From | To | Count | Examples |
|---|---|---|---|
| dev_vehicle_incident | dev_garage_workshop | 26 | dev_garage_workshop.config_qhsc_menu, dev_garage_workshop.qhsc_main_menu, dev_garage_workshop.qhse_main_report_menu |
| dev_garage_management | dev_employee_purchase_request | 3 | dev_employee_purchase_request.action_purchase_request, dev_employee_purchase_request.tree_purchase_request |
| dev_bi_attendance | dev_garage_workshop | 1 | dev_garage_workshop.view_hr_employee_custom_form |
| dev_employee_purchase_request | dev_garage_management | 1 | dev_garage_management.sub_menu_purchase_request |
| dev_fleet_training_analysis_report | dev_garage_workshop | 1 | dev_garage_workshop.qhsc_main_menu |
| dev_garage_workshop | dev_garage_management | 1 | dev_garage_management.menu_dev_repair_menu |

## 4. What each module contains

| Module | py | xml | csv | js | css/scss | html | md/txt | images | Models defined | Models extended | Routes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| dev_bi_attendance | 12 | 9 | 1 | 0 | 0 | 0 | 4 | 0 | 3 | 7 | 0 |
| dev_bi_attendance_portal | 6 | 1 | 0 | 0 | 0 | 0 | 4 | 70 | 0 | 1 | 6 |
| dev_bi_employee_tax_deduction | 4 | 2 | 0 | 0 | 0 | 0 | 2 | 2 | 0 | 1 | 0 |
| dev_bi_hr_bonus | 5 | 5 | 1 | 0 | 0 | 1 | 4 | 46 | 2 | 1 | 0 |
| dev_employee_promotion | 7 | 4 | 1 | 0 | 0 | 1 | 4 | 31 | 2 | 1 | 0 |
| dev_employee_purchase_request | 10 | 8 | 1 | 0 | 0 | 1 | 4 | 33 | 5 | 1 | 0 |
| dev_employee_training | 10 | 8 | 1 | 0 | 0 | 1 | 4 | 33 | 6 | 1 | 0 |
| dev_fleet_training_analysis_report | 4 | 1 | 1 | 0 | 0 | 0 | 4 | 1 | 1 | 0 | 0 |
| dev_garage_management | 43 | 42 | 1 | 3 | 2 | 1 | 4 | 160 | 25 | 17 | 28 |
| dev_garage_workshop | 90 | 136 | 1 | 0 | 1 | 0 | 1 | 26 | 172 | 25 | 0 |
| dev_payment_approval | 4 | 2 | 0 | 0 | 0 | 0 | 4 | 0 | 0 | 1 | 0 |
| dev_payslip_report_pdf_xls | 6 | 3 | 1 | 0 | 0 | 1 | 4 | 15 | 2 | 0 | 0 |
| dev_training_analysis_report | 4 | 1 | 1 | 0 | 0 | 0 | 4 | 1 | 1 | 0 | 0 |
| dev_vehicle_incident | 34 | 45 | 1 | 0 | 0 | 0 | 1 | 29 | 59 | 3 | 0 |
| dotbd_hr_zk_attendance_suite | 67 | 68 | 1 | 3 | 4 | 1 | 6 | 82 | 50 | 10 | 18 |

## 5. Per module: files, models, links

### dev_bi_attendance  (Attendance , 19.0.2.1)

- **Needs:** hr_attendance, hr_holidays, hr_payroll, dev_garage_workshop
- **Used by:** nothing (top-level)
- **Defines 3 models:** attendance.entry, employee.attendance.issue, leave.allocation.line
- **Extends (core or other modules):** hr.attendance, hr.departure.wizard, hr.employee, hr.leave, hr.leave.allocation, hr.payslip, resource.calendar
- **References xml ids of:** dev_garage_workshop (1)

### dev_bi_attendance_portal  (Attendance Portal, 19.0.1.1)

- **Needs:** hr_attendance
- **Used by:** nothing (top-level)
- **Extends (core or other modules):** hr.employee
- **Web routes:** /my/attendance/check_out/<int:attendance_id>, /my/services/attendance, /my/services/attendance/<int:attendance_id>/view, /my/services/attendance/create, /my/services/attendance/create/submit, /my/services/attendance/page/<int:page>

### dev_bi_employee_tax_deduction  (Employee Tax Deduction, 19.0.1.1)

- **Needs:** hr_payroll
- **Used by:** nothing (top-level)
- **Extends (core or other modules):** hr.payslip

### dev_bi_hr_bonus  (HR Bonus, 19.0.1.1)

- **Needs:** hr, hr_payroll
- **Used by:** nothing (top-level)
- **Defines 2 models:** hr.bonus, hr.bonus.employee
- **Extends (core or other modules):** hr.payslip

### dev_employee_promotion  (Employee Promotion, 19.0.1.3)

- **Needs:** hr
- **Used by:** nothing (top-level)
- **Defines 2 models:** dev.employee.promotion, report.dev_employee_promotion.employee_promotion_pdf_template
- **Extends (core or other modules):** hr.employee

### dev_employee_purchase_request  (Employee Purchase Request, 19.0.1.4)

- **Needs:** hr, purchase
- **Used by:** dev_garage_management
- **Defines 5 models:** create.purchase.new, po.create.wizard, purchase.request, purchase.request.products, report.template_purchase_request
- **Extends (core or other modules):** mail.thread
- **References xml ids of:** dev_garage_management (1)

### dev_employee_training  (Employee Training, 19.0.1.3)

- **Needs:** hr
- **Used by:** dev_training_analysis_report
- **Defines 6 models:** dev.employee.training, dev.employee.training.line, report.dev_employee_training.employee_training_pdf_template, training.course, training.program, training.subject
- **Extends (core or other modules):** hr.employee

### dev_fleet_training_analysis_report  (Fleet Training Analysis Report, 19.0.1.4)

- **Needs:** hr, dev_garage_workshop
- **Used by:** nothing (top-level)
- **Defines 1 models:** fleet.training.analysis
- **References xml ids of:** dev_garage_workshop (1)

### dev_garage_management  (Garage Management, 19.0.4.0)

- **Needs:** sale_management, sale_stock, purchase, crm, fleet, project, hr_timesheet, portal, website, rating, calendar, dev_employee_purchase_request
- **Used by:** dev_garage_workshop
- **Defines 25 models:** create.purchase, dev.city.registered, dev.machine.instruction, dev.machine.service, dev.repair.request, dev.repair.request.product.lines, external.part.purchase, external.repair, inspection.template, job.card.history, part.issue, part.issue.line, product.sale.history, repair.checklist.lines, report.dev_garage_management.job_card_history_report_template, report.dev_garage_management.machine_repair_card_report, report.dev_garage_management.machine_repair_report, report.dev_garage_management.part_issue_report, report.dev_garage_management.product_sale_report_template, service.product.lines, time.slot, time.slot.line, yard.expense, yard.expense.line, yard.expense.type
- **Extends (core or other modules):** account.analytic.line, calendar.event, crm.lead, crm.team, fleet.vehicle.model, mail.activity.mixin, mail.thread, mail.thread.cc, portal.mixin, product.template, project.task, purchase.order, purchase.request, rating.mixin, res.company, res.config.settings, utm.mixin
- **Web routes:** /appointment_form2, /appointment_form3, /create/repair_request, /customer/due/invoice/chart/data, /due/invoice/list/data, /fetch_date, /garage/all_filter, /garage/filter-apply, /garage/job_card/chart/data, /garage/job_card/state/chart/data, /garage/lead/list/data, /garage_appointment, /general_appointment, /get/garage/tiles/data, /my/job_card, /my/job_card/<int:order_id>, /my/job_card/page/<int:page>, /paid/invoice/list/data, /rate/<string:token>/<int:rate>, /repair_request ...
- **References xml ids of:** dev_employee_purchase_request (3)
- **Asset bundles:** web.assets_backend (4 files), web.assets_frontend (1 files)

### dev_garage_workshop  (Fleet Management, 19.0.5.0)

- **Needs:** mail, fleet, hr, stock, account, utm, project, maintenance, sale_management, contacts, repair, calendar, sale_project, hr_payroll, dev_garage_management
- **Used by:** dev_bi_attendance, dev_fleet_training_analysis_report, dev_vehicle_incident
- **Defines 172 models:** audit.action.item, audit.plan.wizard, boom.length.fly.jib.length, calendar.event.action.item, calendar.event.external.participant, client.container.tariff, client.container.tariff.line, client.project.tariff, client.project.tariff.line, contract.invoice, contract.invoice.charge, contract.type, delivery.discount.tariff, dev.accident.detail, dev.audit, dev.audit.category, dev.audit.checklist, dev.audit.checklist.line, dev.audit.schedule, dev.audit.type, dev.body.size, dev.boom.length, dev.checklist, dev.counseling.form, dev.cylinder, dev.department, dev.doc.checklist, dev.doc.iteam, dev.drill, dev.drill.action.item, dev.drill.category, dev.drill.checklist, dev.drill.participant, dev.drill.type, dev.engine.capacity, dev.engine.make, dev.engine.model, dev.engine.oil.capacity, dev.equipment, dev.equipment.type ...
- **Extends (core or other modules):** account.move, account.move.line, account.payment, calendar.event, fleet.vehicle, fleet.vehicle.log.contract, fleet.vehicle.log.services, fleet.vehicle.model, hr.employee, mail.activity.mixin, mail.thread, mail.thread.cc, maintenance.equipment, portal.mixin, product.catalog.mixin, project.project, project.project.stage, repair.order, res.config.settings, res.country.state, res.partner, res.users, sale.order, sale.order.line, utm.mixin
- **References xml ids of:** dev_garage_management (1)

### dev_payment_approval  (Dev Payment Approval, 19.0.1.1)

- **Needs:** account
- **Used by:** nothing (top-level)
- **Extends (core or other modules):** account.payment

### dev_payslip_report_pdf_xls  (Print Payslip Report in PDF/XLS, 19.0.1.1)

- **Needs:** hr_payroll
- **Used by:** nothing (top-level)
- **Defines 2 models:** export.payslip.details.xls, report.dev_payslip_report_pdf_xls.print_payslips_template

### dev_training_analysis_report  (Employee Training Analysis Report, 19.0.1.3)

- **Needs:** hr, dev_employee_training
- **Used by:** nothing (top-level)
- **Defines 1 models:** dev.training.analysis

### dev_vehicle_incident  (Dev Vehicle Incident, 19.0.2.7)

- **Needs:** mail, fleet, hr, dev_garage_workshop
- **Used by:** nothing (top-level)
- **Defines 59 models:** calibration.transaction, compiled.report.type, compiled.report.wizard, dev.driver.testing, dev.immediate.cause, dev.incident, dev.incident.category, dev.incident.checklist, dev.incident.checklist.category, dev.incident.checklist.line, dev.incident.statement, dev.incident.type, dev.involved.emp, dev.loss.detail, dev.recommendation, dev.safety.check, driver.testing.category, driver.testing.category.line, driver.testing.template, environmental.testing, immediate.cause, incident.report.wizard, insurance.claim, insurance.settlement, laboratory.category, laboratory.category.line, medical.activity, medical.activity.category, medical.activity.participant, medical.activity.type, medical.examination, medical.examination.history, medical.examination.physical, medical.examination.systemic.line, medical.history.name, medical.laboratory, medical.physical.element, medical.systemic.category, medical.systemic.line, physical.category ...
- **Extends (core or other modules):** mail.activity.mixin, mail.thread, mail.thread.cc
- **References xml ids of:** dev_garage_workshop (26)

### dotbd_hr_zk_attendance_suite  (ZKteco Biometric HR Attendance Suite and Payroll, 19.0.8.14.1)

- **Needs:** base_setup, hr_attendance, hr_holidays
- **Used by:** nothing (top-level)
- **Defines 50 models:** adms.device.command, adms.template.wizard, attendance.anomaly.analysis, attendance.download.wizard, attendance.report.wizard, attendance.summary.analysis, batch.pdf.generation.wizard, biometric.device.details, biometric.device.log, biometric.fp.template, biometric.log.cleanup.wizard, biometric.template.wizard, bulk.template.wizard, daily.attendance, dotbd.attendance.statement.line, dotbd.attendance.statement.wizard, dotbd.biometric.transfer.conflict, dotbd.biometric.transfer.wizard, dotbd.contract.wizard, dotbd.employee.salary, dotbd.festive.bonus, dotbd.fine.rule, dotbd.monthly.statement, dotbd.monthly.statement.line, dotbd.monthly.statement.rule.line, dotbd.payslip, dotbd.payslip.batch, dotbd.payslip.generator.wizard, dotbd.payslip.line, dotbd.payslip.payment, dotbd.review.report, dotbd.roster.generate, dotbd.roster.line, dotbd.salary.certificate, dotbd.salary.certificate.line, dotbd.salary.component, dotbd.salary.leave.rule, dotbd.salary.template, dotbd.shift.assignment, dotbd.shift.template ...
- **Extends (core or other modules):** hr.attendance, hr.employee, hr.employee.public, hr.leave.type, hr.payslip, ir.ui.menu, mail.activity.mixin, mail.thread, res.config.settings, res.users
- **Web routes:** /attendance/anomaly/dashboard, /attendance/anomaly/dashboard/data, /attendance/export/status, /attendance/main/dashboard/data, /attendance/main/dashboard/filters, /db/<string:db>/iclock/cdata, /db/<string:db>/iclock/devicecmd, /db/<string:db>/iclock/getrequest, /iclock/cdata, /iclock/devicecmd, /iclock/getrequest, /iclock/ping, /payroll/dashboard/data, /payroll/dashboard/filters, /zkteco/attendance/map, /zkteco/attendance/map/data, /zkteco/device/map, /zkteco/device/map/data
- **Asset bundles:** web.assets_backend (7 files)

## 6. How this was built and what it does not cover

- `.py` and `.js` are parsed by graphify's AST extractor (classes, functions, imports, calls). Everything else (xml views/menus/reports, csv access rules, css/scss, html, md/txt, manifests) is read by an Odoo-aware script, because graphify has no parser for those types.
- The 438 images (png/jpg/gif/svg) are counted per module as one asset node each, not analysed.
- Edges from regex matches (JS strings, route links) are marked INFERRED; everything read from code or manifests is EXTRACTED.
- No LLM/semantic pass was run on the md/txt/pdf documents.
- graphify's AST pass reports ~350 self-loop edges from `from . import x` lines in `__init__.py` files; these are harmless noise.
