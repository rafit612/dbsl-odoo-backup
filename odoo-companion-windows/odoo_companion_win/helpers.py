"""Pure (Qt-agnostic) formatting helpers, status maps and the spec-driven
module-page definitions. Shared with the Linux build's logic so the Windows
pages show exactly the same data."""
from datetime import datetime, timezone

from .features import FeatureRunner


def fmt_dt(value):
    if not value:
        return "-"
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(value)


def fmt_date(value):
    return str(value or "-")[:10]


def fmt_hours(decimal_hours):
    if decimal_hours is None:
        return "-"
    total_minutes = round(float(decimal_hours) * 60)
    return f"{total_minutes // 60}:{total_minutes % 60:02d}"


def fmt_money(value):
    try:
        return f"{float(value or 0):,.2f}"
    except Exception:
        return str(value)


def m2o_name(row, field, default="(none)"):
    value = row.get(field)
    if value and isinstance(value, (list, tuple)) and len(value) > 1:
        return value[1]
    return default


def m2o_id(row, field):
    value = row.get(field)
    if value and isinstance(value, (list, tuple)):
        return value[0]
    return None


def aggregate(rows, key_fn, value_fn=None):
    value_fn = value_fn or (lambda _row: 1)
    totals = {}
    for row in rows:
        label = key_fn(row)
        totals[label] = totals.get(label, 0) + (value_fn(row) or 0)
    return list(totals.items())


SALE_STATE = {"draft": "Quotation", "sent": "Quotation Sent", "sale": "Sales Order", "done": "Locked", "cancel": "Cancelled"}
PURCHASE_STATE = {"draft": "RFQ", "sent": "RFQ Sent", "to approve": "To Approve", "purchase": "Purchase Order", "done": "Locked", "cancel": "Cancelled"}
PICKING_STATE = {"draft": "Draft", "waiting": "Waiting", "confirmed": "Waiting", "assigned": "Ready", "done": "Done", "cancel": "Cancelled"}
PAYMENT_STATE = {"not_paid": "Not Paid", "in_payment": "In Payment", "paid": "Paid", "partial": "Partially Paid", "reversed": "Reversed"}
EXPENSE_STATE = {"draft": "To Report", "reported": "To Submit", "submit": "Submitted", "approve": "Approved", "post": "Posted", "done": "Done", "refused": "Refused"}
LEAVE_STATE = {"draft": "To Submit", "confirm": "To Approve", "validate1": "Second Approval", "validate": "Approved", "refuse": "Refused", "cancel": "Cancelled"}
POS_STATE = {"draft": "New", "paid": "Paid", "done": "Posted", "invoiced": "Invoiced", "cancel": "Cancelled"}

PAGE_MODULE = {
    "attendance": "attendance",
    "time-off": "leave",
    "sales": "sale",
    "crm": "crm",
    "project": "project",
    "purchase": "purchase",
    "inventory": "stock",
    "accounting": "account",
    "expenses": "expense",
    "recruitment": "recruitment",
    "helpdesk": "helpdesk",
    "point-of-sale": "pos",
    "timesheets": "timesheet",
}


def _activity_status(row):
    deadline = (row.get("date_deadline") or "")[:10]
    if not deadline:
        return ("-", None)
    today = datetime.now().date().isoformat()
    if deadline < today:
        return ("Overdue", "error")
    if deadline == today:
        return ("Today", "warning")
    return ("Planned", "success")


def _inventory_match(row, value):
    state = row.get("state")
    if value == "open":
        return state in ("assigned", "confirmed", "waiting")
    return state == value


def _accounting_match(row, value):
    payment = row.get("payment_state")
    if value == "overdue":
        due = row.get("invoice_date_due") or "9999-99-99"
        return payment in ("not_paid", "partial") and due < datetime.now().date().isoformat()
    return payment == value


def module_page_specs():
    return [
        {
            "key": "time-off", "title": "Time Off",
            "fetch": lambda p: FeatureRunner().fetch_timeoff(year=p["year"], month=p["month"], search=p["search"]),
            "filters": [
                {"id": "year", "kind": "year"},
                {"id": "month", "kind": "month"},
                {"id": "type", "kind": "m2o", "field": "holiday_status_id", "all_label": "All types"},
                {"id": "employee", "kind": "m2o", "field": "employee_id", "all_label": "All employees"},
                {"id": "search", "kind": "search", "placeholder": "Search employee..."},
            ],
            "charts": [
                {"title": "Time Off by Type", "key": lambda r: m2o_name(r, "holiday_status_id"), "value": lambda r: r.get("number_of_days") or 0, "fmt": lambda v: f"{v:.2f}d"},
                {"title": "Time Off by Employee", "key": lambda r: m2o_name(r, "employee_id"), "value": lambda r: r.get("number_of_days") or 0, "fmt": lambda v: f"{v:.2f}d"},
            ],
            "columns": ["Employee", "Type", "From", "To", "Days", "Status"],
            "row": lambda r: ([m2o_name(r, "employee_id"), m2o_name(r, "holiday_status_id"), fmt_date(r.get("request_date_from")), fmt_date(r.get("request_date_to")), f"{r.get('number_of_days') or 0:g}", (LEAVE_STATE.get(r.get("state"), r.get("state")), "success" if r.get("state") == "validate" else "error" if r.get("state") == "refuse" else None)], "hr.leave", r.get("id")),
            "summary": lambda rows: f"{len(rows)} requests · {sum(r.get('number_of_days') or 0 for r in rows):.2f} days total",
            "odoo_path": "time-off",
        },
        {
            "key": "activities", "title": "Activities",
            "fetch": lambda p: FeatureRunner().fetch_activities(search=p["search"]),
            "filters": [
                {"id": "user", "kind": "m2o", "field": "user_id", "all_label": "All employees"},
                {"id": "type", "kind": "m2o", "field": "activity_type_id", "all_label": "All activities"},
                {"id": "search", "kind": "search", "placeholder": "Search related document..."},
            ],
            "charts": [
                {"title": "Activities by Type", "key": lambda r: m2o_name(r, "activity_type_id")},
                {"title": "Activities by Assignee", "key": lambda r: m2o_name(r, "user_id")},
            ],
            "columns": ["Related to", "Assigned to", "Activity", "Due", "Status"],
            "row": lambda r: ([r.get("res_name") or r.get("summary") or "-", m2o_name(r, "user_id"), m2o_name(r, "activity_type_id"), fmt_date(r.get("date_deadline")), _activity_status(r)], r.get("res_model"), r.get("res_id")),
            "summary": lambda rows: f"{len(rows)} activities",
        },
        {
            "key": "sales", "title": "Sales",
            "fetch": lambda p: FeatureRunner().fetch_sales(year=p["year"], month=p["month"], search=p["search"]),
            "filters": [
                {"id": "year", "kind": "year"},
                {"id": "month", "kind": "month"},
                {"id": "status", "kind": "choice", "choices": [("", "All statuses"), ("draft", "Quotation"), ("sent", "Quotation Sent"), ("sale", "Sales Order")], "match": lambda r, v: r.get("state") == v},
                {"id": "user", "kind": "m2o", "field": "user_id", "all_label": "All salespeople"},
                {"id": "search", "kind": "search", "placeholder": "Search customer or order..."},
            ],
            "charts": [
                {"title": "Orders by Status", "kind": "bar", "key": lambda r: SALE_STATE.get(r.get("state"), r.get("state"))},
                {"title": "Sales by Salesperson", "key": lambda r: m2o_name(r, "user_id")},
            ],
            "columns": ["Order", "Customer", "Salesperson", "Total", "Status", "Date"],
            "row": lambda r: ([r.get("name"), m2o_name(r, "partner_id"), m2o_name(r, "user_id"), fmt_money(r.get("amount_total")), SALE_STATE.get(r.get("state"), r.get("state")), fmt_date(r.get("date_order"))], "sale.order", r.get("id")),
            "summary": lambda rows: f"{len(rows)} orders · total {fmt_money(sum(r.get('amount_total') or 0 for r in rows))}",
            "odoo_path": "sales",
        },
        {
            "key": "crm", "title": "CRM",
            "fetch": lambda p: FeatureRunner().fetch_crm(year=p["year"], month=p["month"], search=p["search"]),
            "filters": [
                {"id": "year", "kind": "year"},
                {"id": "month", "kind": "month"},
                {"id": "type", "kind": "choice", "choices": [("", "All types"), ("lead", "Lead"), ("opportunity", "Opportunity")], "match": lambda r, v: r.get("type") == v},
                {"id": "user", "kind": "m2o", "field": "user_id", "all_label": "All salespeople"},
                {"id": "search", "kind": "search", "placeholder": "Search name or customer..."},
            ],
            "charts": [
                {"title": "Leads by Stage", "key": lambda r: m2o_name(r, "stage_id")},
                {"title": "Leads by Salesperson", "key": lambda r: m2o_name(r, "user_id", "(unassigned)")},
            ],
            "columns": ["Name", "Customer", "Salesperson", "Stage", "Expected", "Type"],
            "row": lambda r: ([r.get("name"), r.get("contact_name") or m2o_name(r, "partner_id", "-"), m2o_name(r, "user_id", "-"), m2o_name(r, "stage_id"), fmt_money(r.get("expected_revenue")), (r.get("type") or "").title()], "crm.lead", r.get("id")),
            "summary": lambda rows: f"{len(rows)} leads · expected {fmt_money(sum(r.get('expected_revenue') or 0 for r in rows))}",
            "odoo_path": "crm",
        },
        {
            "key": "project", "title": "Project",
            "fetch": lambda p: FeatureRunner().fetch_project_tasks(search=p["search"]),
            "filters": [
                {"id": "project", "kind": "m2o", "field": "project_id", "all_label": "All projects"},
                {"id": "stage", "kind": "m2o", "field": "stage_id", "all_label": "All stages"},
                {"id": "search", "kind": "search", "placeholder": "Search task..."},
            ],
            "charts": [
                {"title": "Tasks by Stage", "key": lambda r: m2o_name(r, "stage_id")},
                {"title": "Tasks by Project", "key": lambda r: m2o_name(r, "project_id")},
            ],
            "columns": ["Task", "Project", "Stage", "Deadline"],
            "row": lambda r: ([r.get("name"), m2o_name(r, "project_id"), m2o_name(r, "stage_id"), fmt_date(r.get("date_deadline"))], "project.task", r.get("id")),
            "summary": lambda rows: f"{len(rows)} tasks",
            "odoo_path": "project",
        },
        {
            "key": "purchase", "title": "Purchase",
            "fetch": lambda p: FeatureRunner().fetch_purchase(year=p["year"], month=p["month"], search=p["search"]),
            "filters": [
                {"id": "year", "kind": "year"},
                {"id": "month", "kind": "month"},
                {"id": "status", "kind": "choice", "choices": [("", "All statuses"), ("draft", "RFQ"), ("sent", "RFQ Sent"), ("to approve", "To Approve"), ("purchase", "Purchase Order")], "match": lambda r, v: r.get("state") == v},
                {"id": "search", "kind": "search", "placeholder": "Search vendor or reference..."},
            ],
            "charts": [
                {"title": "Orders by Status", "kind": "bar", "key": lambda r: PURCHASE_STATE.get(r.get("state"), r.get("state"))},
            ],
            "columns": ["Reference", "Vendor", "Buyer", "Order date", "Receipt", "Total", "Status"],
            "row": lambda r: ([r.get("name"), m2o_name(r, "partner_id"), m2o_name(r, "user_id"), fmt_date(r.get("date_order")), fmt_date(r.get("date_planned")), fmt_money(r.get("amount_total")), PURCHASE_STATE.get(r.get("state"), r.get("state"))], "purchase.order", r.get("id")),
            "summary": lambda rows: f"{len(rows)} orders · total {fmt_money(sum(r.get('amount_total') or 0 for r in rows))}",
            "odoo_path": "purchase",
        },
        {
            "key": "inventory", "title": "Inventory",
            "fetch": lambda p: FeatureRunner().fetch_inventory(year=p["year"], month=p["month"], open_only=False, search=p["search"]),
            "filters": [
                {"id": "year", "kind": "year"},
                {"id": "month", "kind": "month"},
                {"id": "status", "kind": "choice", "choices": [("", "All"), ("open", "Open only"), ("assigned", "Ready"), ("done", "Done")], "match": _inventory_match},
                {"id": "search", "kind": "search", "placeholder": "Search partner or reference..."},
            ],
            "charts": [
                {"title": "Transfers by Status", "key": lambda r: PICKING_STATE.get(r.get("state"), r.get("state"))},
                {"title": "Transfers by Responsible", "key": lambda r: m2o_name(r, "user_id", "Unassigned")},
            ],
            "columns": ["Reference", "Operation", "Partner", "Scheduled", "Status"],
            "row": lambda r: ([r.get("name"), m2o_name(r, "picking_type_id"), m2o_name(r, "partner_id"), fmt_dt(r.get("scheduled_date")), PICKING_STATE.get(r.get("state"), r.get("state"))], "stock.picking", r.get("id")),
            "summary": lambda rows: f"{len(rows)} transfers",
            "odoo_path": "inventory",
        },
        {
            "key": "accounting", "title": "Accounting",
            "fetch": lambda p: FeatureRunner().fetch_invoices(year=p["year"], month=p["month"], overdue_only=False, search=p["search"]),
            "filters": [
                {"id": "year", "kind": "year"},
                {"id": "month", "kind": "month"},
                {"id": "status", "kind": "choice", "choices": [("", "All invoices"), ("overdue", "Overdue only"), ("not_paid", "Not Paid"), ("paid", "Paid")], "match": _accounting_match},
                {"id": "search", "kind": "search", "placeholder": "Search customer or number..."},
            ],
            "charts": [
                {"title": "Payment Status", "key": lambda r: PAYMENT_STATE.get(r.get("payment_state"), r.get("payment_state"))},
                {"title": "Invoiced by Salesperson", "key": lambda r: m2o_name(r, "invoice_user_id", "-")},
            ],
            "columns": ["Invoice", "Customer", "Date", "Due", "Total", "Residual", "Payment"],
            "row": lambda r: ([r.get("name"), m2o_name(r, "partner_id"), fmt_date(r.get("invoice_date")), fmt_date(r.get("invoice_date_due")), fmt_money(r.get("amount_total")), fmt_money(r.get("amount_residual")), PAYMENT_STATE.get(r.get("payment_state"), r.get("payment_state"))], "account.move", r.get("id")),
            "summary": lambda rows: f"{len(rows)} invoices · total {fmt_money(sum(r.get('amount_total') or 0 for r in rows))}",
            "odoo_path": "accounting",
        },
        {
            "key": "expenses", "title": "Expenses",
            "fetch": lambda p: FeatureRunner().fetch_expenses(year=p["year"], month=p["month"], search=p["search"]),
            "filters": [
                {"id": "year", "kind": "year"},
                {"id": "month", "kind": "month"},
                {"id": "employee", "kind": "m2o", "field": "employee_id", "all_label": "All employees"},
                {"id": "status", "kind": "choice", "choices": [("", "All statuses"), ("draft", "To Report"), ("reported", "To Submit"), ("submit", "Submitted"), ("approve", "Approved"), ("post", "Posted"), ("refused", "Refused")], "match": lambda r, v: r.get("state") == v},
                {"id": "search", "kind": "search", "placeholder": "Search expense or employee..."},
            ],
            "charts": [
                {"title": "Expenses by Status", "key": lambda r: EXPENSE_STATE.get(r.get("state"), r.get("state")), "value": lambda r: r.get("total_amount_currency") or 0, "fmt": fmt_money},
            ],
            "columns": ["Expense", "Employee", "Amount", "Status", "Date"],
            "row": lambda r: ([r.get("name"), m2o_name(r, "employee_id"), fmt_money(r.get("total_amount_currency")), EXPENSE_STATE.get(r.get("state"), r.get("state")), fmt_date(r.get("date"))], "hr.expense", r.get("id")),
            "summary": lambda rows: f"{len(rows)} expenses · total {fmt_money(sum(r.get('total_amount_currency') or 0 for r in rows))}",
            "odoo_path": "expenses",
        },
        {
            "key": "recruitment", "title": "Recruitment",
            "fetch": lambda p: FeatureRunner().fetch_recruitment(year=p["year"], month=p["month"], search=p["search"]),
            "filters": [
                {"id": "year", "kind": "year"},
                {"id": "month", "kind": "month"},
                {"id": "job", "kind": "m2o", "field": "job_id", "all_label": "All positions"},
                {"id": "stage", "kind": "m2o", "field": "stage_id", "all_label": "All stages"},
                {"id": "search", "kind": "search", "placeholder": "Search applicant..."},
            ],
            "charts": [
                {"title": "Applicants by Stage", "key": lambda r: m2o_name(r, "stage_id")},
                {"title": "Applicants by Position", "key": lambda r: m2o_name(r, "job_id")},
            ],
            "columns": ["Applicant", "Position", "Stage", "Applied"],
            "row": lambda r: ([r.get("partner_name") or "-", m2o_name(r, "job_id"), m2o_name(r, "stage_id"), fmt_date(r.get("create_date"))], "hr.applicant", r.get("id")),
            "summary": lambda rows: f"{len(rows)} applicants",
            "odoo_path": "recruitment",
        },
        {
            "key": "helpdesk", "title": "Helpdesk",
            "fetch": lambda p: FeatureRunner().fetch_helpdesk(year=p["year"], month=p["month"], search=p["search"]),
            "filters": [
                {"id": "year", "kind": "year"},
                {"id": "month", "kind": "month"},
                {"id": "team", "kind": "m2o", "field": "team_id", "all_label": "All teams"},
                {"id": "stage", "kind": "m2o", "field": "stage_id", "all_label": "All stages"},
                {"id": "user", "kind": "m2o", "field": "user_id", "all_label": "All assignees"},
                {"id": "search", "kind": "search", "placeholder": "Search ticket or customer..."},
            ],
            "charts": [
                {"title": "Tickets by Stage", "key": lambda r: m2o_name(r, "stage_id")},
                {"title": "Tickets by Assignee", "key": lambda r: m2o_name(r, "user_id", "(unassigned)")},
            ],
            "columns": ["Ticket", "Customer", "Assigned", "Team", "Stage", "Created"],
            "row": lambda r: ([r.get("name"), m2o_name(r, "partner_id", "-"), m2o_name(r, "user_id", "-"), m2o_name(r, "team_id", "-"), m2o_name(r, "stage_id"), fmt_date(r.get("create_date"))], "helpdesk.ticket", r.get("id")),
            "summary": lambda rows: f"{len(rows)} tickets",
            "odoo_path": "helpdesk",
        },
        {
            "key": "point-of-sale", "title": "Point of Sale",
            "fetch": lambda p: FeatureRunner().fetch_pos(year=p["year"], month=p["month"], search=p["search"]),
            "filters": [
                {"id": "year", "kind": "year"},
                {"id": "month", "kind": "month"},
                {"id": "status", "kind": "choice", "choices": [("", "All statuses"), ("draft", "New"), ("paid", "Paid"), ("done", "Posted"), ("invoiced", "Invoiced")], "match": lambda r, v: r.get("state") == v},
                {"id": "user", "kind": "m2o", "field": "user_id", "all_label": "All cashiers"},
                {"id": "search", "kind": "search", "placeholder": "Search order or customer..."},
            ],
            "charts": [
                {"title": "Orders by Status", "kind": "bar", "key": lambda r: POS_STATE.get(r.get("state"), r.get("state"))},
                {"title": "Sales by Cashier", "key": lambda r: m2o_name(r, "user_id"), "value": lambda r: r.get("amount_total") or 0, "fmt": fmt_money},
            ],
            "columns": ["Order", "Customer", "Cashier", "Total", "Status", "Date"],
            "row": lambda r: ([r.get("name"), m2o_name(r, "partner_id", "-"), m2o_name(r, "user_id", "-"), fmt_money(r.get("amount_total")), POS_STATE.get(r.get("state"), r.get("state")), fmt_date(r.get("date_order"))], "pos.order", r.get("id")),
            "summary": lambda rows: f"{len(rows)} orders · total {fmt_money(sum(r.get('amount_total') or 0 for r in rows))}",
            "odoo_path": "point-of-sale",
        },
    ]
