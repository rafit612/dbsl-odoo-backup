# -*- coding: utf-8 -*-
"""
Demo data creation via XML-RPC for Selenium testing.
Creates products, customers, employees, commission config, rates, etc.
"""

import xmlrpc.client
import sys
import logging
from datetime import date, timedelta

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger('demo_data')

# ─── Connection Config ───────────────────────────────────────────────────────
URL = "http://localhost:8069"
DB = "odoo19enterprise"
USER = "admin"
PASS = "admin"


def connect():
    """Establish XML-RPC connection and return (uid, models_proxy)."""
    common = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/common", allow_none=True)
    uid = common.authenticate(DB, USER, PASS, {})
    if not uid:
        logger.error("Authentication failed!")
        sys.exit(1)
    logger.info(f"Authenticated as uid={uid}")
    models = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/object", allow_none=True)
    return uid, models


def call(models, uid, model, method, *args, **kwargs):
    """Shortcut for models.execute_kw."""
    return models.execute_kw(DB, uid, PASS, model, method, *args, **kwargs)


def search(models, uid, model, domain, **kw):
    return call(models, uid, model, 'search', [domain], **kw)


def search_read(models, uid, model, domain, fields=None, **kw):
    kwargs = {}
    if fields:
        kwargs['fields'] = fields
    kwargs.update(kw)
    return call(models, uid, model, 'search_read', [domain], kwargs)


def create(models, uid, model, vals):
    return call(models, uid, model, 'create', [vals])


def write(models, uid, model, ids, vals):
    return call(models, uid, model, 'write', [ids, vals])


# ─── Data Creation Functions ─────────────────────────────────────────────────

def create_products(models, uid):
    """Create demo products (real estate)."""
    logger.info("Creating products...")
    products = [
        {"name": "Luxury Apartment A-101", "list_price": 5000000, "type": "service", "sale_ok": True},
        {"name": "Commercial Space B-201", "list_price": 3000000, "type": "service", "sale_ok": True},
        {"name": "Parking Lot P-01", "list_price": 500000, "type": "service", "sale_ok": True},
    ]
    created_ids = []
    for prod in products:
        existing = search(models, uid, 'product.template', [('name', '=', prod['name'])])
        if existing:
            logger.info(f"  Product '{prod['name']}' already exists (id={existing[0]})")
            # Get product.product id
            pp = search(models, uid, 'product.product', [('product_tmpl_id', '=', existing[0])])
            created_ids.append(pp[0] if pp else existing[0])
        else:
            tmpl_id = create(models, uid, 'product.template', prod)
            pp = search(models, uid, 'product.product', [('product_tmpl_id', '=', tmpl_id)])
            created_ids.append(pp[0] if pp else tmpl_id)
            logger.info(f"  Created product '{prod['name']}' (tmpl_id={tmpl_id})")
    return created_ids


def create_customers(models, uid):
    """Create demo customers."""
    logger.info("Creating customers...")
    customers = [
        {"name": "Ahmed Rahman", "phone": "+8801711111111", "email": "ahmed@test.com",
         "customer_rank": 1, "company_type": "person"},
        {"name": "Fatima Khatun", "phone": "+8801722222222", "email": "fatima@test.com",
         "customer_rank": 1, "company_type": "person"},
        {"name": "Karim Mia", "phone": "+8801733333333", "email": "karim@test.com",
         "customer_rank": 1, "company_type": "person"},
    ]
    created_ids = []
    for cust in customers:
        existing = search(models, uid, 'res.partner', [('name', '=', cust['name']), ('customer_rank', '>', 0)])
        if existing:
            logger.info(f"  Customer '{cust['name']}' already exists (id={existing[0]})")
            created_ids.append(existing[0])
        else:
            cid = create(models, uid, 'res.partner', cust)
            created_ids.append(cid)
            logger.info(f"  Created customer '{cust['name']}' (id={cid})")
    return created_ids


def create_job_positions(models, uid):
    """Create job positions if they don't exist."""
    logger.info("Creating job positions...")
    jobs = [
        {"name": "Sales Manager"},
        {"name": "Sales Executive"},
    ]
    created_ids = []
    for job in jobs:
        existing = search(models, uid, 'hr.job', [('name', '=', job['name'])])
        if existing:
            logger.info(f"  Job '{job['name']}' already exists (id={existing[0]})")
            created_ids.append(existing[0])
        else:
            jid = create(models, uid, 'hr.job', job)
            created_ids.append(jid)
            logger.info(f"  Created job '{job['name']}' (id={jid})")
    return created_ids


def create_employees(models, uid, job_ids):
    """Create demo employees."""
    logger.info("Creating employees...")
    employees = [
        {"name": "Rahim Uddin", "job_id": job_ids[0], "work_phone": "+8801744444444"},
        {"name": "Salma Begum", "job_id": job_ids[1], "work_phone": "+8801755555555"},
    ]
    created_ids = []
    for emp in employees:
        existing = search(models, uid, 'hr.employee', [('name', '=', emp['name'])])
        if existing:
            logger.info(f"  Employee '{emp['name']}' already exists (id={existing[0]})")
            created_ids.append(existing[0])
        else:
            eid = create(models, uid, 'hr.employee', emp)
            created_ids.append(eid)
            logger.info(f"  Created employee '{emp['name']}' (id={eid})")

    # Set hierarchy: Salma reports to Rahim
    if len(created_ids) >= 2:
        try:
            write(models, uid, 'hr.employee', [created_ids[1]], {'parent_id': created_ids[0]})
            logger.info("  Set Salma's parent to Rahim")
        except Exception as e:
            logger.warning(f"  Could not set hierarchy: {e}")

    return created_ids


def create_interest_rates(models, uid):
    """Create interest rate configurations."""
    logger.info("Creating interest rates...")
    rates = [
        {"name": "0% - First 6 Months", "duration_months": 6, "interest_rate": 0.0, "interest_type": "flat"},
        {"name": "2% Annual - Standard", "duration_months": 12, "interest_rate": 2.0, "interest_type": "reducing"},
        {"name": "5% Annual - Long Term", "duration_months": 36, "interest_rate": 5.0, "interest_type": "reducing"},
    ]
    created_ids = []
    for rate in rates:
        existing = search(models, uid, 'installment.interest.rate', [('name', '=', rate['name'])])
        if existing:
            logger.info(f"  Interest rate '{rate['name']}' already exists")
            created_ids.append(existing[0])
        else:
            rid = create(models, uid, 'installment.interest.rate', rate)
            created_ids.append(rid)
            logger.info(f"  Created interest rate '{rate['name']}' (id={rid})")
    return created_ids


def create_penalty_configs(models, uid):
    """Create penalty configurations."""
    logger.info("Creating penalty configs...")
    configs = [
        {
            "name": "Standard Penalty - Fixed 500 BDT",
            "penalty_type": "fixed",
            "fixed_amount": 500.0,
            "grace_period_days": 7,
            "max_penalty_amount": 10000.0,
            "apply_to_duration": "all",
        },
        {
            "name": "Percentage Penalty - 1%",
            "penalty_type": "percentage",
            "percentage": 1.0,
            "grace_period_days": 5,
            "max_penalty_amount": 50000.0,
            "apply_to_duration": "all",
        },
    ]
    created_ids = []
    for cfg in configs:
        existing = search(models, uid, 'installment.penalty.config', [('name', '=', cfg['name'])])
        if existing:
            logger.info(f"  Penalty config '{cfg['name']}' already exists")
            created_ids.append(existing[0])
        else:
            cid = create(models, uid, 'installment.penalty.config', cfg)
            created_ids.append(cid)
            logger.info(f"  Created penalty config '{cfg['name']}' (id={cid})")
    return created_ids


def create_payment_types(models, uid):
    """Create payment types."""
    logger.info("Creating payment types...")
    types = [
        {"name": "Booking Money", "sequence": 1, "description": "Initial booking amount"},
        {"name": "Down Payment", "sequence": 2, "description": "Down payment on purchase"},
        {"name": "Construction Payment", "sequence": 3, "description": "Payment during construction phase"},
        {"name": "Handover Payment", "sequence": 4, "description": "Final payment at handover"},
    ]
    created_ids = []
    for pt in types:
        existing = search(models, uid, 'installment.payment.type', [('name', '=', pt['name'])])
        if existing:
            logger.info(f"  Payment type '{pt['name']}' already exists")
            created_ids.append(existing[0])
        else:
            pid = create(models, uid, 'installment.payment.type', pt)
            created_ids.append(pid)
            logger.info(f"  Created payment type '{pt['name']}' (id={pid})")
    return created_ids


def create_commission_hierarchy_rates(models, uid):
    """Create hierarchy commission rates."""
    logger.info("Creating hierarchy commission rates...")
    rates = [
        {"level": 0, "level_name": "Top Administrator", "commission_rate": 3.0},
        {"level": 1, "level_name": "Direct Seller", "commission_rate": 15.0},
        {"level": 2, "level_name": "Leader (All Levels)", "commission_rate": 7.0},
    ]
    created_ids = []
    for rate in rates:
        existing = search(models, uid, 'commission.rate.hierarchy', [('level', '=', rate['level'])])
        if existing:
            logger.info(f"  Hierarchy rate level {rate['level']} already exists")
            created_ids.append(existing[0])
        else:
            rid = create(models, uid, 'commission.rate.hierarchy', rate)
            created_ids.append(rid)
            logger.info(f"  Created hierarchy rate level {rate['level']} (id={rid})")
    return created_ids


def create_commission_designation_rates(models, uid, job_ids):
    """Create designation commission rates."""
    logger.info("Creating designation commission rates...")
    rates = [
        {"job_id": job_ids[0], "commission_rate": 4.0, "hierarchy_rate": 3.0},  # Sales Manager
        {"job_id": job_ids[1], "commission_rate": 2.0, "hierarchy_rate": 1.5},  # Sales Executive
    ]
    created_ids = []
    for rate in rates:
        existing = search(models, uid, 'commission.rate.designation', [('job_id', '=', rate['job_id'])])
        if existing:
            logger.info(f"  Designation rate for job_id={rate['job_id']} already exists")
            created_ids.append(existing[0])
        else:
            rid = create(models, uid, 'commission.rate.designation', rate)
            created_ids.append(rid)
            logger.info(f"  Created designation rate (id={rid})")
    return created_ids


def create_commission_product_rates(models, uid, product_ids):
    """Create product commission rates."""
    logger.info("Creating product commission rates...")
    rates_data = [
        {"product_id": product_ids[0], "commission_rate": 3.0},   # Apartment
        {"product_id": product_ids[1], "commission_rate": 2.5},   # Commercial
        {"product_id": product_ids[2], "commission_rate": 2.0},   # Parking
    ]
    created_ids = []
    for rate in rates_data:
        existing = search(models, uid, 'commission.rate.product', [('product_id', '=', rate['product_id'])])
        if existing:
            logger.info(f"  Product rate for product_id={rate['product_id']} already exists")
            created_ids.append(existing[0])
        else:
            rid = create(models, uid, 'commission.rate.product', rate)
            created_ids.append(rid)
            logger.info(f"  Created product rate (id={rid})")
    return created_ids


def create_group_commission_rate(models, uid):
    """Create a default group commission rate."""
    logger.info("Creating group commission rate...")
    existing = search(models, uid, 'commission.rate.group', [('name', '=', 'Default Group Commission')])
    if existing:
        logger.info("  Group rate already exists")
        return existing[0]
    gid = create(models, uid, 'commission.rate.group', {
        "name": "Default Group Commission",
        "commission_rate": 5.0,
        "apply_to_all": True,
    })
    logger.info(f"  Created group rate (id={gid})")
    return gid


def create_sms_templates(models, uid):
    """Create SMS templates if they don't exist."""
    logger.info("Creating SMS templates...")
    templates = [
        {
            "name": "Plan Confirmation SMS",
            "template_type": "plan_confirmation",
            "message": "Dear {customer_name}, your installment plan {plan_name} has been confirmed. "
                       "Total: {total_amount}, Monthly: {monthly_amount} for {duration}. "
                       "Start: {start_date}. Thank you! - {company_name}",
            "sequence": 1,
        },
        {
            "name": "Payment Received SMS",
            "template_type": "payment_received",
            "message": "Dear {customer_name}, payment of {amount} received for plan {plan_name} "
                       "on {payment_date}. Remaining: {remaining}. Thank you! - {company_name}",
            "sequence": 2,
        },
        {
            "name": "Reminder: 3 Days Before Due",
            "template_type": "reminder_3d_before",
            "message": "Dear {customer_name}, your installment of {amount} for plan {plan_name} "
                       "is due on {due_date}. Please ensure timely payment. - {company_name}",
            "sequence": 3,
        },
        {
            "name": "Commission Earned SMS",
            "template_type": "commission_earned",
            "message": "Dear {employee_name}, you earned {commission_amount} commission from "
                       "sale to {customer_name} (Plan: {plan_name}). - {company_name}",
            "sequence": 10,
        },
    ]
    created_ids = []
    for tmpl in templates:
        existing = search(models, uid, 'installment.sms.template',
                          [('template_type', '=', tmpl['template_type'])])
        if existing:
            logger.info(f"  SMS template '{tmpl['name']}' already exists")
            created_ids.append(existing[0])
        else:
            tid = create(models, uid, 'installment.sms.template', tmpl)
            created_ids.append(tid)
            logger.info(f"  Created SMS template '{tmpl['name']}' (id={tid})")
    return created_ids


# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    logger.info("=" * 60)
    logger.info("Starting demo data creation...")
    logger.info("=" * 60)

    uid, models = connect()

    # Create data
    product_ids = create_products(models, uid)
    customer_ids = create_customers(models, uid)
    job_ids = create_job_positions(models, uid)
    employee_ids = create_employees(models, uid, job_ids)
    interest_ids = create_interest_rates(models, uid)
    penalty_ids = create_penalty_configs(models, uid)
    payment_type_ids = create_payment_types(models, uid)
    hierarchy_rate_ids = create_commission_hierarchy_rates(models, uid)
    designation_rate_ids = create_commission_designation_rates(models, uid, job_ids)
    product_rate_ids = create_commission_product_rates(models, uid, product_ids)
    group_rate_id = create_group_commission_rate(models, uid)
    sms_template_ids = create_sms_templates(models, uid)

    logger.info("=" * 60)
    logger.info("Demo data creation complete!")
    logger.info(f"  Products:          {len(product_ids)}")
    logger.info(f"  Customers:         {len(customer_ids)}")
    logger.info(f"  Job Positions:     {len(job_ids)}")
    logger.info(f"  Employees:         {len(employee_ids)}")
    logger.info(f"  Interest Rates:    {len(interest_ids)}")
    logger.info(f"  Penalty Configs:   {len(penalty_ids)}")
    logger.info(f"  Payment Types:     {len(payment_type_ids)}")
    logger.info(f"  Hierarchy Rates:   {len(hierarchy_rate_ids)}")
    logger.info(f"  Designation Rates: {len(designation_rate_ids)}")
    logger.info(f"  Product Rates:     {len(product_rate_ids)}")
    logger.info(f"  Group Rate:        1")
    logger.info(f"  SMS Templates:     {len(sms_template_ids)}")
    logger.info("=" * 60)

    return True


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
