#!/usr/bin/env python3
"""
Test script to run via Odoo shell to verify commission setup
Usage: python3 odoo-bin shell -c odoo.conf -d odoo19enterhos < test_via_shell.py
"""

print("=" * 70)
print("Testing Job Position Commission Setup via Odoo Shell")
print("=" * 70)

# Get the environment
env = globals().get('env')
if not env:
    print("❌ This script must be run via odoo-bin shell")
    exit(1)

try:
    # Test 1: Create a test job position with commission enabled.
    # Commission rates now live on designation.commission.rule lines.
    print("\nTest 1: Creating Job Position with Commission Enabled")
    print("-" * 70)

    Job = env['hr.job']
    job = Job.create({
        'name': 'Sales Manager (Test)',
        'enable_commission': True,
        'hierarchy_level': 3,
    })

    print(f"✅ Job Position created: {job.name}")
    print(f"   - ID: {job.id}")
    print(f"   - Hierarchy Level: {job.hierarchy_level}")
    print(f"   - Commission Enabled: {job.enable_commission}")

    # Test 2: Create an employee with this job position
    print("\nTest 2: Creating Employee with Job Position")
    print("-" * 70)

    Employee = env['hr.employee']
    employee = Employee.create({
        'name': 'Test Employee - John Doe',
        'job_id': job.id,
        'enable_commission': True,
    })

    print(f"✅ Employee created: {employee.name}")
    print(f"   - ID: {employee.id}")
    print(f"   - Job: {employee.job_id.name}")

    # Test 3: Verify employee inherits job commission flags
    print("\nTest 3: Verifying Job Commission Flags")
    print("-" * 70)

    print(f"Employee Commission Data (Inherited from Job):")
    print(f"   - Job Hierarchy Level: {employee.job_hierarchy_level}")
    print(f"   - Job Commission Enabled: {employee.job_commission_enabled}")
    print(f"   - Commission Balance: {employee.commission_balance}")
    print(f"   - Total Earned: {employee.total_commission_earned}")

    # Test 4: Verification
    print("\nTest 4: Verification Summary")
    print("-" * 70)

    success = True

    if employee.job_hierarchy_level == 3:
        print("✅ Hierarchy Level inherited correctly (3)")
    else:
        print(f"❌ Hierarchy Level mismatch: {employee.job_hierarchy_level} != 3")
        success = False

    if employee.job_commission_enabled:
        print("✅ Commission enabled flag inherited correctly")
    else:
        print("❌ Commission enabled flag was not inherited")
        success = False

    # Cleanup
    print("\nCleanup: Removing test data")
    print("-" * 70)
    employee.unlink()
    print(f"✅ Deleted employee: Test Employee - John Doe")

    job.unlink()
    print(f"✅ Deleted job: Sales Manager (Test)")

    env.cr.commit()

    # Final result
    print("\n" + "=" * 70)
    if success:
        print("🎉 ALL TESTS PASSED! Commission system is working correctly!")
    else:
        print("❌ SOME TESTS FAILED! Please review the errors above")
    print("=" * 70)

except Exception as e:
    print(f"\n❌ Error occurred: {e}")
    import traceback
    traceback.print_exc()
    env.cr.rollback()
