/** @odoo-module **/
import { registry } from "@web/core/registry";
import { download } from "@web/core/network/download";
/**XLSX HandlerThis handler is responsible for generating XLSX reports.
It sends a request to the server to generate the report in XLSX format and
downloads the generated file.@param {Object} action - The action object
containing the report details.@returns {Promise} - A promise that resolves
when the report generation is complete.*/
registry.category("ir.actions.report handlers").add("xlsx", async function (action, options, env) {
   if (action.report_type === 'xlsx') {
        try {
            await download({
                url: '/xlsx_reports',
                data: action.data,
            });
        } catch (error) {
            env.services.notification.add(error.message || String(error), { type: 'danger' });
        }
        return true;
   }});
