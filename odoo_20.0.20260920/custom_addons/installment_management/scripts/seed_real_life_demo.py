# -*- coding: utf-8 -*-
"""Real-life simulation demo for installment_management.

Builds a coherent dataset for a Bangladeshi real-estate developer:
two projects, an MLM staff hierarchy with commission rules, real customers,
and installment plans across every lifecycle stage (completed/on-time,
currently paying, defaulter, late payer, brand-new) with realistic, back-dated
payment histories so dashboards and the customer-classification engine show
meaningful results.

Run:
    cd .../odoo_19.0.20260621
    PYTHONPATH=odoo-19.0.post20260621 ./venv/bin/python -m odoo shell \
        -c odoo.conf -d odoo19ce --log-level=error <<'PY'
    exec(open('custom_addons/installment_management/scripts/seed_real_life_demo.py').read())
    main(env)
    env.cr.commit()
    PY

NOTE: written from reading the module's own models (not the demo wizard).
"""
import logging
from datetime import date
from dateutil.relativedelta import relativedelta

_logger = logging.getLogger("seed_real_life_demo")
TODAY = date.today()


def _safe(env, label, fn, *a, **k):
    try:
        with env.cr.savepoint():
            return fn(*a, **k)
    except Exception as exc:  # noqa: BLE001
        _logger.warning("seed: %s failed: %s", label, exc)
        return None


def _relax_gates(env):
    """Disable validation/SMS/portal gates so plan.action_confirm() runs clean."""
    P = env["ir.config_parameter"].sudo()
    keys = (
        "installment_management.require_customer_phone",
        "installment_management.require_customer_email",
        "installment_management.require_customer_address",
        "installment_management.require_sales_person",
        "installment_management.enable_sms",
        "installment_management.sms_confirmation",
        "installment_management.sms_payment",
        "installment_management.sms_reminder",
        "installment_management.enable_auto_portal_creation",
        "installment_management.enable_auto_portal_employee",
        "installment_management.enable_portal_email_invitation",
        "installment_management.enable_portal_sms_invitation",
    )
    saved = {k: P.get_str(k, False) for k in keys}
    for k in keys:
        P.set_str(k, "False")
    return saved


def _restore_gates(env, saved):
    P = env["ir.config_parameter"].sudo()
    for k, v in saved.items():
        if v is not False:
            P.set_str(k, v if v is not None else "")


# --------------------------------------------------------------------------- #
#  Reference data: projects, staff hierarchy, commission rules, customers
# --------------------------------------------------------------------------- #
def _projects(env):
    Project = env["project.project"]
    types = {t.code: t.id for t in env["installment.project.type"].search([])}
    specs = [
        ("Greenwood Heights", "GH-01", "RES", 120, 800_000_000),
        ("Riverside Meadows", "RM-01", "LAND", 80, 400_000_000),
    ]
    out = {}
    for name, code, tcode, units, target in specs:
        proj = Project.search([("project_code", "=", code)], limit=1)
        vals = {
            "name": name, "is_real_estate": True, "project_code": code,
            "total_units": units, "capital_target": target,
            "project_type_id": types.get(tcode) or types.get("RE"),
        }
        proj = proj.write(vals) or proj if proj else Project.create(vals)
        out[code] = Project.search([("project_code", "=", code)], limit=1)
    return out


def _staff(env):
    """MLM hierarchy mapped to the seeded hr.job designations."""
    Job = env["hr.job"]
    Emp = env["hr.employee"]
    job = lambda n: Job.search([("name", "=", n)], limit=1)
    chain = [
        ("Aminul Islam", "Chairman"),
        ("Farhana Rahman", "Managing Director"),
        ("Kabir Hossain", "Executive Director"),
        ("Shamima Akter", "Deputy Director"),
        ("Rakib Hasan", "Assistant Director"),
        ("Nusrat Jahan", "Marketing Manager"),
    ]
    emps = {}
    parent = False
    for name, jobname in chain:
        emp = Emp.search([("name", "=", name)], limit=1)
        vals = {"name": name, "parent_id": parent, "job_id": job(jobname).id}
        if emp:
            emp.write(vals)
        else:
            emp = Emp.create(vals)
        emps[jobname] = emp
        parent = emp.id
    return emps


def _commission_rules(env, projects):
    """designation.commission.rule per designation per project (rate card)."""
    Rule = env["designation.commission.rule"]
    Job = env["hr.job"]
    pt = lambda code: env["installment.payment.type"].search([("code", "=", code)], limit=1).id
    # designation -> {payment_type_code: (rate_type, value)}
    card = {
        "Chairman":           {"INSTALL": ("percent", 2.0), "REFERRAL": ("percent", 2.0), "ROYALTY": ("percent", 2.0)},
        "Managing Director":  {"BOOK": ("flat", 3000), "DOWN": ("flat", 4000), "INSTALL": ("percent", 2.0), "REFERRAL": ("percent", 5.0)},
        "Executive Director": {"BOOK": ("flat", 7000), "DOWN": ("flat", 3000), "INSTALL": ("percent", 4.0), "ROYALTY": ("percent", 1.0)},
        "Deputy Director":    {"BOOK": ("flat", 7000), "DOWN": ("flat", 4000), "INSTALL": ("percent", 4.0)},
        "Assistant Director": {"BOOK": ("flat", 8000), "DOWN": ("flat", 4000), "INSTALL": ("percent", 4.0)},
        "Marketing Manager":  {"BOOK": ("flat", 25000), "DOWN": ("flat", 10000), "INSTALL": ("percent", 6.0), "REFERRAL": ("percent", 5.0)},
    }
    n = 0
    for proj in projects.values():
        for desig, spec in card.items():
            job = Job.search([("name", "=", desig)], limit=1)
            if not job or Rule.search([("designation_level_id", "=", job.id), ("project_id", "=", proj.id)], limit=1):
                continue
            lines = []
            for code, (rtype, val) in spec.items():
                ptid = pt(code)
                if not ptid:
                    continue
                lines.append((0, 0, {
                    "payment_type_id": ptid, "rate_type": rtype,
                    "rate": val if rtype == "percent" else 0.0,
                    "flat_amount": val if rtype == "flat" else 0.0,
                }))
            _safe(env, f"rule {desig}/{proj.project_code}", Rule.create, {
                "designation_level_id": job.id, "project_id": proj.id,
                "commission_line_ids": lines,
            })
            n += 1
    return n


def _customers(env):
    Partner = env["res.partner"]
    people = [
        ("Tahmid Karim", "+8801711000201", "tahmid.karim@gmail.com", "House 12, Road 7, Dhanmondi", "Dhaka"),
        ("Sabrina Chowdhury", "+8801711000202", "sabrina.ch@gmail.com", "Flat 4B, Gulshan 2", "Dhaka"),
        ("Mahmudul Hasan", "+8801711000203", "mahmud.hasan@gmail.com", "House 88, Bashundhara R/A", "Dhaka"),
        ("Ferdous Alam", "+8801711000204", "ferdous.alam@gmail.com", "Road 11, Banani", "Dhaka"),
        ("Rumana Parvin", "+8801711000205", "rumana.p@gmail.com", "House 30, Uttara Sector 4", "Dhaka"),
        ("Jahangir Alam", "+8801711000206", "jahangir.alam@gmail.com", "Mirpur DOHS", "Dhaka"),
        ("Nabila Rahman", "+8801711000207", "nabila.r@gmail.com", "House 5, Baridhara", "Dhaka"),
        ("Sohel Rana", "+8801711000208", "sohel.rana@gmail.com", "Road 2, Mohammadpur", "Dhaka"),
        ("Ishrat Jahan", "+8801711000209", "ishrat.j@gmail.com", "Khulshi", "Chattogram"),
        ("Arif Mahmud", "+8801711000210", "arif.mahmud@gmail.com", "Zindabazar", "Sylhet"),
    ]
    out = []
    for name, phone, email, street, city in people:
        p = Partner.search([("email", "=", email)], limit=1)
        vals = {"name": name, "customer_rank": 1, "phone": phone,
                "email": email, "street": street, "city": city}
        if p:
            p.write(vals)
        else:
            p = Partner.create(vals)
        out.append(p)
    return out


def _products(env, projects):
    Product = env["product.product"]
    specs = [
        ("Greenwood Heights - Apartment A (1450 sqft)", "GH-APT-A", 8_700_000, projects["GH-01"]),
        ("Riverside Meadows - Plot (5 Katha)", "RM-PLOT-5K", 4_500_000, projects["RM-01"]),
    ]
    out = {}
    for name, code, price, proj in specs:
        p = Product.search([("default_code", "=", code)], limit=1)
        vals = {
            "name": name, "default_code": code, "type": "installment",
            "is_installment_product": True, "list_price": price, "sale_ok": True,
            "real_estate_project_id": proj.id,
        }
        if p:
            p.write(vals)
        else:
            p = Product.create(vals)
        out[code] = p
    return out


# --------------------------------------------------------------------------- #
#  Installment plans with realistic, back-dated payment histories
# --------------------------------------------------------------------------- #
def _make_plan(env, customer, product, seller, project, *, price, down_pct,
               duration, billing_day, interest, months_ago):
    Plan = env["installment.plan"]
    start = TODAY - relativedelta(months=months_ago)
    plan = Plan.create({
        "partner_id": customer.id,
        "employee_id": seller.id,
        "project_id": project.id,
        "down_payment": round(price * down_pct, -3),
        "use_payment_structure": False,
        "duration_type": str(duration),
        "billing_date": billing_day,
        "interest_rate": interest,
        "interest_type": "reducing",
        "product_line_ids": [(0, 0, {
            "product_id": product.id, "quantity": 1.0, "price_unit": price,
        })],
    })
    plan.sudo().write({"create_date": start})
    _safe(env, f"confirm {plan.name}", plan.action_confirm)
    # Re-base schedule due dates onto the back-dated start so history is realistic.
    for s in plan.installment_schedule_ids:
        due = start + relativedelta(months=s.installment_number)
        try:
            due = due.replace(day=billing_day)
        except ValueError:
            pass
        s.sudo().write({"due_date": due})
    return plan, start


def _settle(env, plan, mode):
    """Apply a realistic payment pattern to a plan's schedules.

    mode: 'completed' | 'on_time' | 'late' | 'defaulter' | 'partial_default' | 'new'
    """
    scheds = plan.installment_schedule_ids.sorted("installment_number")
    past = scheds.filtered(lambda s: s.due_date and s.due_date < TODAY)
    for i, s in enumerate(scheds):
        if mode == "new":
            break
        is_past = s in past
        if mode == "completed":
            s.sudo().write({"state": "paid", "paid_amount": s.amount,
                            "paid_date": s.due_date - relativedelta(days=2)})
        elif mode == "on_time" and is_past:
            s.sudo().write({"state": "paid", "paid_amount": s.amount,
                            "paid_date": s.due_date - relativedelta(days=1)})
        elif mode == "late" and is_past:
            s.sudo().write({"state": "paid", "paid_amount": s.amount,
                            "paid_date": s.due_date + relativedelta(days=12)})
        elif mode == "defaulter" and is_past:
            s.sudo().write({"state": "overdue"})
        elif mode == "partial_default" and is_past:
            # pay the older half on time, leave the recent ones overdue
            if i < max(1, len(past) // 2):
                s.sudo().write({"state": "paid", "paid_amount": s.amount,
                                "paid_date": s.due_date})
            else:
                s.sudo().write({"state": "overdue"})
    # Plan lifecycle state
    if mode == "completed":
        plan.sudo().write({"state": "completed"})
    elif mode != "new":
        plan.sudo().write({"state": "in_progress"})


def _plans(env, customers, products, staff, projects):
    seller = staff["Marketing Manager"]
    apt = products["GH-APT-A"]
    plot = products["RM-PLOT-5K"]
    gh = projects["GH-01"]
    rm = projects["RM-01"]
    # (customer_idx, product, project, price, down%, months, billing, interest, months_ago, mode)
    matrix = [
        (0, apt,  gh, 8_700_000, 0.20, 12, 5,  0.0, 14, "completed"),
        (1, plot, rm, 4_500_000, 0.20, 24, 10, 8.0,  6, "on_time"),
        (2, apt,  gh, 8_700_000, 0.15, 12, 5, 10.0,  8, "defaulter"),
        (3, plot, rm, 4_500_000, 0.20, 12, 1,  0.0, 10, "late"),
        (4, apt,  gh, 8_700_000, 0.20, 24, 15, 9.0,  0, "new"),
        (5, plot, rm, 4_500_000, 0.10, 36, 5,  8.0,  4, "on_time"),
        (6, apt,  gh, 8_700_000, 0.20, 12, 10, 0.0,  5, "partial_default"),
        (7, plot, rm, 4_500_000, 0.25, 12, 1,  0.0, 13, "completed"),
    ]
    plans = []
    for ci, product, project, price, dpct, dur, bday, interest, ago, mode in matrix:
        plan, _ = _make_plan(env, customers[ci], product, seller, project,
                             price=price, down_pct=dpct, duration=dur,
                             billing_day=bday, interest=interest, months_ago=ago)
        _safe(env, f"settle {plan.name} ({mode})", _settle, env, plan, mode)
        plans.append(plan)
    return plans


def _investments(env, customers, staff, projects):
    Inv = env["investment.record"]
    tiers = {t.code: t for t in env["investment.tier"].search([])}
    referrer = staff["Assistant Director"]
    specs = [
        (8, "DD", 1_500_000, 3, projects["GH-01"], 8),
        (9, "AD", 600_000, 3, projects["RM-01"], 4),
    ]
    out = []
    for ci, tcode, amount, years, proj, ago in specs:
        tier = tiers.get(tcode)
        if not tier:
            continue
        start = TODAY - relativedelta(months=ago)
        inv = _safe(env, f"investment {tcode}", Inv.create, {
            "partner_id": customers[ci].id, "tier_id": tier.id,
            "project_id": proj.id, "amount": amount, "duration_years": years,
            "start_date": start, "referrer_employee_id": referrer.id,
        })
        if inv:
            _safe(env, "inv confirm", inv.action_confirm)
            out.append(inv)
    return out


def main(env):
    saved = _relax_gates(env)
    try:
        projects = _projects(env)
        staff = _staff(env)
        rules = _commission_rules(env, projects)
        customers = _customers(env)
        products = _products(env, projects)
        plans = _plans(env, customers, products, staff, projects)
        investments = _investments(env, customers, staff, projects)
    finally:
        _restore_gates(env, saved)

    print("=== REAL-LIFE DEMO SEEDED ===")
    print("Projects        :", len(projects))
    print("Staff (hierarchy):", len(staff))
    print("Commission rules:", rules)
    print("Customers       :", len(customers))
    print("Products        :", len(products))
    print("Installment plans:", len(plans))
    for p in plans:
        paid = len(p.installment_schedule_ids.filtered(lambda s: s.state == "paid"))
        over = len(p.installment_schedule_ids.filtered(lambda s: s.state == "overdue"))
        print(f"   {p.name} | {p.partner_id.name} | {p.state} | "
              f"sched={len(p.installment_schedule_ids)} paid={paid} overdue={over}")
    print("Investments     :", len(investments))
