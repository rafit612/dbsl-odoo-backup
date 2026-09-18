# Screenshots — HOW_TO_USE walkthrough on new data

Taken 2026-09-15 on a fresh database `garment_walk` (module 19.0.1.3.0, demo data loaded, the guide's own order
S00010 → GP/2026/0010 taken from sales order to profit with the guide's values), headless Chrome 1600 px wide (wide views 1900–2700 px).
File names start with the guide step number (e.g. `3.9_07_…` = Part 3, Step 3, item 9, 7th picture).
Client spec references: section and page of the client's file `Garments Manufactring Planning Module.docx`.
Results of the value checks: `05_TODO.md`, table "Walkthrough on new data".

## Part1_Install_and_Demo_Data

HOW_TO_USE Part 1 — install and load demo data · Client spec §38 p.26–27, §41 p.28–29 · 4 pictures

- `1.1_01_settings_garments_after_install.png`
- `1.2_01_load_demo_data_wizard.png`
- `1.2_02_order_status_board_after_demo_load.png`
- `1.2_03_garment_plans_list.png`

## Part2_Stages_Demo_GP-2026-0007

HOW_TO_USE Part 2 — every stage on demo order GP/2026/0007 (Stage1 … Stage9, Reports) · Client spec §3–§36 by stage · 18 pictures

- `Reports_01_order_status_board.png`
- `Reports_02_production_planning_report.png`
- `Reports_03_yarn_requirement_report.png`
- `Reports_04_bom_cost_report.png`
- `Stage1_01_sales_order_S00007.png`
- `Stage2_01_garment_plan_GP-2026-0007.png`
- `Stage2_02_plan_lines_tab.png`
- `Stage3-4_01_yarn_fabric_plan_GFP-2026-0008.png`
- `Stage5_01_time_and_action_list.png`
- `Stage5_02_plan_tna_tab.png`
- `Stage6_01_dyeing_plan_GDP-2026-0006.png`
- `Stage6_02_dye_mill_vendor_report.png`
- `Stage7_01_final_bom_GFB-2026-0006.png`
- `Stage7_02_final_bom_cost_structure.png`
- `Stage7_03_polo_product_garment_tab.png`
- `Stage8_01_cutting_plan_GCP-2026-0006.png`
- `Stage9_01_production_order.png`
- `Stage9_02_garment_plan_GP-2026-0008_delivery.png`

## Part3_Step0_Master_Data

Part 3 Step 0 — master data · Client spec §38 p.26–27, §24 p.16–17, §28–§29 p.18–20 · 12 pictures

- `0.1_01_attributes_colour_size_style.png`
- `0.1_02_yarn_cotton_garment_tab.png`
- `0.1_03_yarn_composition.png`
- `0.1_03b_grey_pique_garment_tab_yarn_composition.png`
- `0.1_04_dyed_pique_attributes_4_colours.png`
- `0.1_05_accessory_rules.png`
- `0.1_07_vendor_knit_line_mills_role.png`
- `0.1_08_lab_dips.png`
- `0.1_09_loss_formulas.png`
- `0.2_05_polo_attributes_and_variants_order_grid.png`
- `0.2_06_size_wise_fabric_consumption.png`
- `0.2_06b_polo_garment_tab_consumption_and_rules.png`

## Part3_Step1_Sales_Order

Part 3 Step 1 — sales order S00010, confirm, plan, draft MOs, T&A · Client spec §3–§4 p.2–4, §42 p.29–33 · 7 pictures

- `1.3-5_01_quotation_order_lines.png`
- `1.6_02_export_tab.png`
- `1.7_03_other_info_tab.png`
- `1.8_04_confirmed_order_smart_buttons.png`
- `1.9_05_garment_plan_before_stage_plans.png`
- `1.9_06_plan_time_and_action_tab.png`
- `1.9_07_draft_production_orders.png`

## Part3_Step2_Generate_Stage_Plans

Part 3 Step 2 — Generate Stage Plans · Client spec §5 p.4–5, §17 p.12, §24 p.16–17 · 7 pictures

- `2.1_01_plan_after_generate_chatter_note.png`
- `2.2_02_tab_yarn_and_grey_fabric.png`
- `2.2_03_tab_dyeing.png`
- `2.2_04_tab_cutting.png`
- `2.2_05_tab_final_bom.png`
- `2.3_06_dyeing_plan_colour_lines.png`
- `2.3_07_yarn_fabric_plan_draft.png`

## Part3_Step3_Buy_Yarn

Part 3 Step 3 — yarn plan, Check Stock, RFQ, receipt with quality checks · Client spec §6–§8 p.5–7, §37 p.25–26 · 11 pictures

- `3.10_08_receipt_done.png`
- `3.10_09_fabric_plan_yarn_received.png`
- `3.10_10_garment_plan_yarn_completed_stage_grey_fabric.png`
- `3.2-3_01_fabric_plan_dates_and_knitter.png`
- `3.4-5_02_yarn_lines_after_check_stock.png`
- `3.4-5_03_fabric_plan_full_page.png`
- `3.6_04_fabric_plan_po_created_all_yarn_columns_wide.png`
- `3.7-8_05_yarn_purchase_order_confirmed.png`
- `3.8_06_receipt_ready_with_quality_checks_button.png`
- `3.9_07_quality_checks_dialog_pass.png`
- `3.9_07b_quality_checks_smart_button_list.png`

## Part3_Step4_Knitting

Part 3 Step 4 — fabric BOM, knitting PO, resupply, receipt, tracking · Client spec §9–§10 p.7–8 · 9 pictures

- `4.1-2_01_fabric_plan_knitting_started_buttons_hidden.png`
- `4.2_02_fabric_bom_subcontracting_per_100kg.png`
- `4.3-4_03_knitting_po_confirmed_receipt_resupply.png`
- `4.5_04_resupply_transfer_yarn_to_knitter.png`
- `4.5_07_resupply_done.png`
- `4.6_05_knitting_receipt_ready.png`
- `4.6_08_knitting_receipt_done.png`
- `4.7_06_fabric_plan_tracking_completed.png`
- `4.7_09_garment_plan_grey_fabric_completed_stage_dyeing.png`

## Part3_Step5_Time_and_Action

Part 3 Step 5 — T&A list, actuals, delay, Gantt · Client spec §13–§15 p.10–11 · 7 pictures

- `5.1_01_time_and_action_grouped_by_plan.png`
- `5.2-3_02_plan_group_unfolded_13_activities.png`
- `5.6_03_after_actuals_group_shows_12_open.png`
- `5.6_04_open_filter_removed_yarn_procurement_completed_delay_2.png`
- `5.6_05_garment_plan_tna_in_progress.png`
- `5.7_06_yarn_procurement_task_form.png`
- `5.7_07_gantt_view.png`

## Part3_Step6_Dyeing

Part 3 Step 6 — lab dips, dye-mill PO, resupply, receipt, wastage, vendor report · Client spec §17–§21 p.12–15 · 10 pictures

- `6.1-3_01_dyeing_plan_dye_mill_deadline_lab_dips_draft.png`
- `6.3_02_lab_dip_register_approved.png`
- `6.4_03_dyeing_plan_approved_order_created_buttons_hidden.png`
- `6.5_04_dye_mill_po_confirmed.png`
- `6.6_05_resupply_grey_fabric_to_dye_mill_ready.png`
- `6.7_06_dye_mill_receipt_ready.png`
- `6.7_08_dye_mill_receipt_done.png`
- `6.8_07_dyeing_plan_completed_colour_table.png`
- `6.8_09_garment_plan_dyeing_completed_stage_final_bom.png`
- `6.8_10_dye_mill_vendor_report.png`

## Part3_Step7_Final_BOM

Part 3 Step 7 — final BOM, cost structure, release, MO components · Client spec §27–§32 p.18–21 · 14 pictures

- `7.1_01_final_boms_list_not_released.png`
- `7.1_02_plan_final_bom_tab.png`
- `7.1_03_final_bom_draft_empty.png`
- `7.2-4_04_final_bom_other_cost_4.80_costs_computed.png`
- `7.3_05_tab_bom_lines_per_100_pieces.png`
- `7.3_06_tab_order_level_components_cartons_thread.png`
- `7.3_08_generated_standard_bom.png`
- `7.4_07_tab_cost_structure_multi_level.png`
- `7.5_09_final_bom_mo_released.png`
- `7.5_10_tab_production_orders_confirmed.png`
- `7.5_11_black_m_production_order_components.png`
- `7.5_12_black_m_production_order_work_orders.png`
- `7.5_13_garment_plan_final_bom_completed_stage_cutting.png`
- `7.5_14_bom_cost_report.png`

## Part3_Step8_Buy_Trims

Part 3 Step 8 — trims RFQ with the order project, receipt · Client spec §27 p.18, §42 p.30 · 5 pictures

- `8.1-3_01_trims_rfq_lines_205.50.png`
- `8.2_02_other_information_project_s00010.png`
- `8.4_03_trims_po_confirmed.png`
- `8.4_04_trims_receipt_done_with_garment_plan.png`
- `8.4_05_garment_plan_purchases_includes_trims.png`

## Part3_Step9_Cutting

Part 3 Step 9 — cutting actuals, reconciliation, posting, scrap · Client spec §23–§26 p.16–18 · 6 pictures

- `9.1-4_01_cutting_plan_completed_header_reconciliation.png`
- `9.2-3_02_colour_size_lines_black_m_204_4.png`
- `9.6_03_cutting_plan_reconciled.png`
- `9.6_04_scrap_1.52kg_black_m_production_order.png`
- `9.6_05_garment_plan_cutting_completed_stage_production.png`
- `9.6_06_cutting_report.png`

## Part3_Step10_Produce

Part 3 Step 10 — production orders done, final inspection · Client spec §32–§33 p.21–22 · 6 pictures

- `10.2_02_black_m_work_orders_done.png`
- `10.2_03_final_garment_inspection_checks.png`
- `10.3_01_black_m_production_order_done_components.png`
- `10.4_04_final_bom_production_orders_all_done.png`
- `10.4_05_garment_plan_production_fg_completed_stage_delivery.png`
- `10.4_06_production_planning_report.png`

## Part3_Step11_Deliver

Part 3 Step 11 — delivery and the produced-quantity control · Client spec §34 p.22 · 4 pictures

- `11.3_01_delivery_done_6_lines.png`
- `11.3_02_sales_order_delivered_quantities.png`
- `11.3_03_garment_plan_delivery_completed_stage_delivered.png`
- `11.3_04_order_status_board_delivered_column.png`

## Part3_Step12_Invoice_and_Profit

Part 3 Step 12 — invoice and order profitability · Client spec §42 p.29–33 · 3 pictures

- `12.1_01_invoice_posted_6500.png`
- `12.1_02_garment_plan_closed_done.png`
- `12.2_03_profitability_panel.png`
