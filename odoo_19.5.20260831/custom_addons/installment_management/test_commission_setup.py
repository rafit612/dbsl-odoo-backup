#!/usr/bin/env python3
"""
Test script to verify Job Position Commission Setup
and Employee Commission Inheritance
"""

import xmlrpc.client

# Connection parameters
url = 'http://localhost:8069'
db = 'odoo19enterhos'
username = 'admin'
password = 'admin'  # Change if different

print("=" * 70)
print("Testing Job Position Commission Setup")
print("=" * 70)

try:
    # Authenticate
    common = xmlrpc.client.ServerProxy(f'{url}/xmlrpc/2/common')
    uid = common.authenticate(db, username, password, {})

    if not uid:
        print("❌ Authentication failed! Check username/password")
        exit(1)

    print(f"✅ Authenticated as user ID: {uid}\n")

    # Connect to object endpoint
    models = xmlrpc.client.ServerProxy(f'{url}/xmlrpc/2/object')

    # Test 1: Create a test job position with commission enabled.
    # Commission rates now live on designation.commission.rule lines.
    print("Test 1: Creating Job Position with Commission Enabled")
    print("-" * 70)

    job_data = {
        'name': 'Sales Manager (Test)',
        'enable_commission': True,
        'hierarchy_level': 3,
    }

    job_id = models.execute_kw(db, uid, password,
        'hr.job', 'create', [job_data])

    print(f"✅ Job Position created with ID: {job_id}")
    print(f"   - Name: {job_data['name']}")
    print(f"   - Hierarchy Level: {job_data['hierarchy_level']}")
    print(f"   - Commission Enabled: {job_data['enable_commission']}\n")

    # Test 2: Read the job position back
    print("Test 2: Reading Job Position Data")
    print("-" * 70)

    job_fields = ['name', 'enable_commission', 'hierarchy_level', 'designation_rule_ids']

    job_data_read = models.execute_kw(db, uid, password,
        'hr.job', 'read', [[job_id]], {'fields': job_fields})[0]

    print(f"✅ Job Position data retrieved:")
    for field in job_fields:
        if field in job_data_read:
            print(f"   - {field}: {job_data_read[field]}")
    print()

    # Test 3: Create an employee with this job position
    print("Test 3: Creating Employee with Job Position")
    print("-" * 70)

    employee_data = {
        'name': 'Test Employee - John Doe',
        'job_id': job_id,
        'enable_commission': True,
    }

    employee_id = models.execute_kw(db, uid, password,
        'hr.employee', 'create', [employee_data])

    print(f"✅ Employee created with ID: {employee_id}")
    print(f"   - Name: {employee_data['name']}")
    print(f"   - Job ID: {job_id}\n")

    # Test 4: Read employee commission data inherited from job
    print("Test 4: Verifying Employee Inherits Job Commission Flags")
    print("-" * 70)

    employee_fields = ['name', 'job_id', 'enable_commission',
                       'job_hierarchy_level', 'job_commission_enabled',
                       'commission_balance', 'total_commission_earned']

    employee_data_read = models.execute_kw(db, uid, password,
        'hr.employee', 'read', [[employee_id]], {'fields': employee_fields})[0]

    print(f"✅ Employee commission data:")
    print(f"   - Name: {employee_data_read['name']}")
    print(f"   - Job: {employee_data_read['job_id'][1] if employee_data_read.get('job_id') else 'None'}")
    print(f"   - Job Hierarchy Level: {employee_data_read.get('job_hierarchy_level', 'N/A')}")
    print(f"   - Job Commission Enabled: {employee_data_read.get('job_commission_enabled', False)}")
    print(f"   - Commission Enabled: {employee_data_read.get('enable_commission', False)}")
    print(f"   - Current Balance: {employee_data_read.get('commission_balance', 0)}")
    print(f"   - Total Earned: {employee_data_read.get('total_commission_earned', 0)}\n")

    # Test 5: Verify inheritance
    print("Test 5: Verification Summary")
    print("-" * 70)

    success = True

    if employee_data_read.get('job_hierarchy_level') == job_data['hierarchy_level']:
        print("✅ Hierarchy Level inherited correctly")
    else:
        print(f"❌ Hierarchy Level mismatch: {employee_data_read.get('job_hierarchy_level')} != {job_data['hierarchy_level']}")
        success = False

    if employee_data_read.get('job_commission_enabled') == job_data['enable_commission']:
        print("✅ Commission enabled flag inherited correctly")
    else:
        print(f"❌ Commission enabled mismatch: {employee_data_read.get('job_commission_enabled')} != {job_data['enable_commission']}")
        success = False

    print()

    # Cleanup
    print("Cleanup: Deleting test data")
    print("-" * 70)
    models.execute_kw(db, uid, password, 'hr.employee', 'unlink', [[employee_id]])
    print(f"✅ Deleted employee ID: {employee_id}")

    models.execute_kw(db, uid, password, 'hr.job', 'unlink', [[job_id]])
    print(f"✅ Deleted job position ID: {job_id}\n")

    # Final result
    print("=" * 70)
    if success:
        print("🎉 ALL TESTS PASSED! Commission system is working correctly!")
    else:
        print("❌ SOME TESTS FAILED! Please review the errors above")
    print("=" * 70)

except Exception as e:
    print(f"\n❌ Error occurred: {e}")
    import traceback
    traceback.print_exc()
