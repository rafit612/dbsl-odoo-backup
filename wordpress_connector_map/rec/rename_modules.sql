-- The connector modules were renamed dotbd_ecommerce_* -> dotbd_wordpress_*
-- (2026-11-30; Shopify goes to its own module). Model names (dotbd.ecommerce.*)
-- did not change, so a database only needs its module rows renamed; run
-- `-u dotbd_wordpress_connector` afterwards. Safe to run twice.
\set re '''^dotbd_ecommerce_(connector|stock|account|loyalty|delivery|mrp)$'''
UPDATE ir_module_module SET name = replace(name, 'dotbd_ecommerce_', 'dotbd_wordpress_') WHERE name ~ :re;
UPDATE ir_module_module_dependency SET name = replace(name, 'dotbd_ecommerce_', 'dotbd_wordpress_') WHERE name ~ :re;
UPDATE ir_model_data SET module = replace(module, 'dotbd_ecommerce_', 'dotbd_wordpress_') WHERE module ~ :re;
UPDATE ir_model_data SET name = replace(name, 'module_dotbd_ecommerce_', 'module_dotbd_wordpress_')
 WHERE module = 'base' AND model = 'ir.module.module'
   AND name ~ '^module_dotbd_ecommerce_(connector|stock|account|loyalty|delivery|mrp)$';
UPDATE ir_ui_view SET arch_fs = regexp_replace(arch_fs, '^dotbd_ecommerce_', 'dotbd_wordpress_')
 WHERE arch_fs ~ '^dotbd_ecommerce_(connector|stock|account|loyalty|delivery|mrp)/';
UPDATE ir_ui_menu SET web_icon = replace(web_icon, 'dotbd_ecommerce_connector,', 'dotbd_wordpress_connector,')
 WHERE web_icon LIKE 'dotbd_ecommerce_connector,%';
DELETE FROM ir_attachment WHERE url LIKE '/web/assets/%';
