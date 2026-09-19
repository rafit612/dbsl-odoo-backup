// Employee Query walkthrough (run by eq_ui_check.py). Prints a JSON report.
const { chromium } = require('playwright');
const { BASE, UI_LOGIN, UI_PASS, OUT, AGENT } = process.env;
const txt = (s) => s.replace(/\s+/g, ' ').trim();

(async () => {
  const browser = await chromium.launch({ headless: true });
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 960 } })).newPage();
  const errors = [];
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text().slice(0, 240)); });
  page.on('pageerror', e => errors.push('PAGEERROR ' + String(e).slice(0, 240)));
  const r = {};

  await page.goto(`${BASE}/web/login`, { waitUntil: 'domcontentloaded' });
  await page.fill('input[name="login"]', UI_LOGIN);
  await page.fill('input[name="password"]', UI_PASS);
  await page.click('button[type="submit"]');
  await page.locator('.o_web_client').first().waitFor({ timeout: 60000 });

  // 1. dashboard card -> page
  await page.goto(`${BASE}/odoo/action-installment_management.action_commission_dashboard`, { waitUntil: 'domcontentloaded' });
  const card = page.locator('.quick-nav-card', { hasText: 'Employee Query' });
  await card.waitFor({ state: 'visible', timeout: 90000 });
  r.dashboardCard = true;
  await card.click();
  const input = page.locator('#eq_search_input');
  await input.waitFor({ state: 'visible', timeout: 30000 });

  // 2. suggestions, 3. Enter
  await input.fill(AGENT.slice(0, 6));
  await page.locator('#eq_suggestions li').first().waitFor({ timeout: 20000 });
  r.suggestionCount = await page.locator('#eq_suggestions li').count();
  await input.fill(AGENT); await page.waitForTimeout(400); await input.press('Enter');
  await page.locator('.eq-profile').waitFor({ timeout: 60000 });
  await page.locator('.eq-grid-charts canvas').first().waitFor({ timeout: 30000 });
  await page.waitForTimeout(1200);
  r.agentIdShown = txt(await page.locator('.eq-profile .eq-agent-id').innerText());
  r.balance = txt(await page.locator('.eq-hero-value').innerText());
  r.reconcileLine = txt(await page.locator('.eq-reconcile').innerText());
  r.salesTiles = await page.locator('.eq-tiles-6 .eq-tile').evaluateAll(n => n.map(x => x.innerText.replace(/\s+/g, ' ').trim()));
  r.chartsDrawn = await page.locator('.eq-grid-charts canvas').evaluateAll(n => n.map(c => c.width > 0 && c.height > 0));
  r.smartButtons = await page.locator('.eq-smart-btn').evaluateAll(n => n.map(x => x.innerText.replace(/\s+/g, ' ').trim()));
  r.withdrawButtonRightAligned = await page.evaluate(() => {
    const row = document.querySelector('.eq-actions'); const btn = row && row.querySelector('.eq-btn-withdraw');
    return !!btn && Math.abs(row.getBoundingClientRect().right - btn.getBoundingClientRect().right) < 4;
  });
  r.statementRowsInitial = await page.locator('.eq-statement-table tbody tr').count();
  await page.screenshot({ path: `${OUT}/eq_1_top.png` });

  // 4. smart button and back through the breadcrumb keeps the employee
  await page.locator('.eq-smart-btn', { hasText: 'Commissions' }).click();
  await page.locator('.o_list_renderer').first().waitFor({ timeout: 60000 });
  await page.locator('.o_breadcrumb a', { hasText: 'Employee Query' }).click();
  await page.locator('.eq-profile').waitFor({ timeout: 60000 });
  r.stateSurvivesBreadcrumb = txt(await page.locator('.eq-profile .eq-agent-id').innerText());

  // 5. withdraw panel: save a draft, see it, discard it. No Confirm here —
  //    that posts accounting and would text a real agent from this database.
  await page.locator('.eq-profile .eq-btn-withdraw').click();
  const amount = page.locator('#eq_wd_amount');
  await amount.waitFor({ timeout: 30000 });
  await page.waitForTimeout(800);
  r.panelScrolledIntoView = await page.locator('#eq_withdraw_panel').evaluate(el => { const b = el.getBoundingClientRect(); return b.top < window.innerHeight && b.bottom > 0; });
  r.journalOptions = await page.locator('.eq-wd-form select option').count();
  r.confirmEnabled = await page.locator('.eq-wd-actions button', { hasText: 'Confirm' }).isEnabled();
  r.minHint = txt(await page.locator('.eq-wd-form .eq-field').first().locator('.eq-sub').innerText());
  await amount.fill('1234.56');
  await page.locator('.eq-wd-form input').nth(1).fill('UI-TEST-DRAFT');
  await page.locator('.eq-wd-actions button', { hasText: 'Save draft' }).click();
  await page.locator('.eq-drafts li', { hasText: '1,234.56' }).first().waitFor({ timeout: 60000 });
  r.afterDraftsLine = txt(await page.locator('.eq-after-drafts').innerText());
  await page.locator('.eq-statement-table tbody tr.is-pending').first().waitFor({ timeout: 30000 });
  r.statementTopRow = txt(await page.locator('.eq-statement-table tbody tr').first().innerText());
  await page.locator('#eq_withdraw_panel').scrollIntoViewIfNeeded();
  await page.screenshot({ path: `${OUT}/eq_2_withdraw_panel.png` });
  await page.locator('.eq-statement').scrollIntoViewIfNeeded();
  await page.screenshot({ path: `${OUT}/eq_3_statement.png` });
  await page.locator('.eq-drafts li', { hasText: '1,234.56' }).first().locator('button[title="Discard draft"]').click();
  await page.locator('.modal-footer button', { hasText: 'Discard' }).click();
  await page.waitForTimeout(2500);
  r.draftDiscarded = (await page.locator('.eq-drafts li', { hasText: '1,234.56' }).count()) === 0;

  // 6. withdrawal form: two stages
  await page.goto(`${BASE}/odoo/action-installment_management.action_commission_withdrawal/new`, { waitUntil: 'domcontentloaded' });
  await page.locator('.o_form_view').first().waitFor({ timeout: 60000 });
  await page.waitForTimeout(1000);
  r.formHeaderButtons = await page.locator('.o_form_statusbar .o_statusbar_buttons button:visible').evaluateAll(n => n.map(b => b.innerText.trim()).filter(Boolean));
  r.formStatusbar = await page.locator('.o_form_statusbar .o_statusbar_status button, .o_form_statusbar .o_statusbar_status .o_arrow_button').evaluateAll(n => n.map(b => b.innerText.trim()).filter(Boolean));
  await page.screenshot({ path: `${OUT}/eq_4_withdrawal_form.png` });

  // 7. phone width
  await page.goto(`${BASE}/odoo/action-employee_information_a2z.action_employee_query`, { waitUntil: 'domcontentloaded' });
  await page.setViewportSize({ width: 390, height: 844 });
  const input2 = page.locator('#eq_search_input'); await input2.waitFor({ timeout: 60000 });
  await input2.fill(AGENT); await page.waitForTimeout(400); await input2.press('Enter');
  await page.locator('.eq-profile').waitFor({ timeout: 60000 });
  await page.waitForTimeout(1500);
  r.mobileSideways = await page.evaluate(() => { const el = document.querySelector('.o_a2z_eq'); return el.scrollWidth > el.clientWidth + 2; });
  await page.screenshot({ path: `${OUT}/eq_5_mobile.png` });

  r.consoleErrors = errors;
  console.log(JSON.stringify(r, null, 2));
  await browser.close();
})().catch(e => { console.error('EQ UI WALK CRASHED:', e); process.exit(2); });
