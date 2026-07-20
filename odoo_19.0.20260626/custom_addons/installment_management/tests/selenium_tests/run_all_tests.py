# -*- coding: utf-8 -*-
"""
Master Test Runner — Runs demo data creation, then all Selenium tests sequentially.
Usage: .venv/Scripts/python custom_addons/installment_management/tests/selenium_tests/run_all_tests.py
"""

import os
import sys
import time
import unittest
import logging
from pathlib import Path

# Add the selenium_tests directory to path so imports work
TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS_DIR))

from test_config import SCREENSHOT_DIR, logger

# ─── Configuration ───────────────────────────────────────────────────────────
RUN_DEMO_DATA = True  # Set False to skip demo data creation


def run_demo_data():
    """Run demo data creation script."""
    logger.info("=" * 70)
    logger.info("STEP 1: Creating demo data via XML-RPC...")
    logger.info("=" * 70)

    try:
        from demo_data import main as create_demo_data
        result = create_demo_data()
        if result:
            logger.info("Demo data creation: SUCCESS")
            return True
        else:
            logger.error("Demo data creation: FAILED")
            return False
    except Exception as e:
        logger.error(f"Demo data creation error: {e}")
        import traceback
        traceback.print_exc()
        return False


def run_tests():
    """Run all Selenium test suites sequentially sharing one browser."""
    logger.info("=" * 70)
    logger.info("STEP 2: Running Selenium browser tests...")
    logger.info("=" * 70)

    # Import all test classes
    from test_01_login_setup import TestLoginSetup
    from test_02_configuration import TestConfiguration
    from test_03_commission_config import TestCommissionConfig
    from test_04_installment_plans import TestInstallmentPlans
    from test_05_payments import TestPayments
    from test_06_commissions import TestCommissions
    from test_07_withdrawals import TestWithdrawals
    from test_08_reports_pdf import TestReportsPDF
    from test_09_sms_templates import TestSMSTemplates

    test_classes = [
        ("01 - Login & Setup", TestLoginSetup),
        ("02 - Configuration", TestConfiguration),
        ("03 - Commission Config", TestCommissionConfig),
        ("04 - Installment Plans", TestInstallmentPlans),
        ("05 - Payments", TestPayments),
        ("06 - Commissions", TestCommissions),
        ("07 - Withdrawals", TestWithdrawals),
        ("08 - Reports & PDF", TestReportsPDF),
        ("09 - SMS Templates", TestSMSTemplates),
    ]

    total_tests = 0
    total_pass = 0
    total_fail = 0
    total_error = 0
    results_summary = []

    for name, test_class in test_classes:
        logger.info("-" * 50)
        logger.info(f"Running: {name}")
        logger.info("-" * 50)

        suite = unittest.TestLoader().loadTestsFromTestCase(test_class)
        runner = unittest.TextTestRunner(verbosity=2, stream=sys.stdout)

        start = time.time()
        result = runner.run(suite)
        elapsed = time.time() - start

        tests_run = result.testsRun
        failures = len(result.failures)
        errors = len(result.errors)
        passed = tests_run - failures - errors

        total_tests += tests_run
        total_pass += passed
        total_fail += failures
        total_error += errors

        status = "PASS" if (failures == 0 and errors == 0) else "FAIL"
        results_summary.append({
            "name": name,
            "tests": tests_run,
            "passed": passed,
            "failed": failures,
            "errors": errors,
            "time": elapsed,
            "status": status,
        })

        # Print failure details
        for test, trace in result.failures:
            logger.error(f"  FAILURE in {test}: {trace[:200]}...")
        for test, trace in result.errors:
            logger.error(f"  ERROR in {test}: {trace[:200]}...")

    return total_tests, total_pass, total_fail, total_error, results_summary


def count_screenshots():
    """Count screenshots in the output directory."""
    screenshots = list(SCREENSHOT_DIR.glob("*.png"))
    return len(screenshots)


def print_summary(total_tests, total_pass, total_fail, total_error, results_summary):
    """Print a nice summary table."""
    logger.info("")
    logger.info("=" * 70)
    logger.info("TEST RESULTS SUMMARY")
    logger.info("=" * 70)
    logger.info(f"{'Suite':<30} {'Tests':>6} {'Pass':>6} {'Fail':>6} {'Error':>6} {'Time':>8} {'Status':>8}")
    logger.info("-" * 70)

    for r in results_summary:
        logger.info(
            f"{r['name']:<30} {r['tests']:>6} {r['passed']:>6} {r['failed']:>6} "
            f"{r['errors']:>6} {r['time']:>7.1f}s {r['status']:>8}"
        )

    logger.info("-" * 70)
    logger.info(
        f"{'TOTAL':<30} {total_tests:>6} {total_pass:>6} {total_fail:>6} "
        f"{total_error:>6}"
    )
    logger.info("=" * 70)

    ss_count = count_screenshots()
    logger.info(f"Screenshots saved: {ss_count} files in {SCREENSHOT_DIR}")
    logger.info("=" * 70)

    if total_fail == 0 and total_error == 0:
        logger.info("ALL TESTS PASSED!")
    else:
        logger.info(f"SOME TESTS FAILED: {total_fail} failures, {total_error} errors")


# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    start_time = time.time()

    logger.info("*" * 70)
    logger.info("  INSTALLMENT MANAGEMENT — SELENIUM BROWSER TEST SUITE")
    logger.info(f"  Screenshot dir: {SCREENSHOT_DIR}")
    logger.info("*" * 70)

    # Step 1: Demo data
    if RUN_DEMO_DATA:
        demo_ok = run_demo_data()
        if not demo_ok:
            logger.warning("Demo data creation had issues, continuing with tests anyway...")
    else:
        logger.info("Skipping demo data creation (RUN_DEMO_DATA=False)")

    # Step 2: Run tests
    total_tests, total_pass, total_fail, total_error, results_summary = run_tests()

    # Step 3: Summary
    elapsed = time.time() - start_time
    print_summary(total_tests, total_pass, total_fail, total_error, results_summary)
    logger.info(f"Total time: {elapsed:.1f}s")

    return 0 if (total_fail == 0 and total_error == 0) else 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
