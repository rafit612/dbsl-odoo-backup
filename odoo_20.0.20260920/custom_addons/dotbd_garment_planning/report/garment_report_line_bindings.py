"""Print the stage reports from the analysis menus.

The Reporting menus open line models (dyeing lines, cutting lines, cost lines, T&A tasks, purchase order
lines), but the PDF layouts are written for their parent documents. Odoo only offers a report in the Print
menu of the model the report is bound to, so each of these reports gets a second binding on the line model
that maps the selected rows back to their parent records and renders the same layout.
"""
from odoo import api, models


class GarmentLineReport(models.AbstractModel):
    """Map selected lines to the parent documents the layout expects."""
    _name = 'report.garment.line.mixin'
    _description = 'Garment report from selected lines'

    _garment_parent_model = None

    def _garment_parents(self, lines):
        raise NotImplementedError

    @api.model
    def _get_report_values(self, docids, data=None):
        lines = self.env[self._garment_line_model].browse(docids)
        parents = self._garment_parents(lines)
        return {
            'doc_ids': parents.ids,
            'doc_model': self._garment_parent_model,
            'docs': parents,
        }


class ReportDyeingFromLines(models.AbstractModel):
    _name = 'report.dotbd_garment_planning.report_gp_dyeing_lines'
    _inherit = ['report.garment.line.mixin']
    _description = 'Dyeing Planning from colour lines'

    _garment_line_model = 'garment.dyeing.plan.line'
    _garment_parent_model = 'garment.dyeing.plan'

    def _garment_parents(self, lines):
        return lines.dyeing_plan_id


class ReportCuttingFromLines(models.AbstractModel):
    _name = 'report.dotbd_garment_planning.report_gp_cutting_lines'
    _inherit = ['report.garment.line.mixin']
    _description = 'Cutting from colour x size lines'

    _garment_line_model = 'garment.cutting.plan.line'
    _garment_parent_model = 'garment.cutting.plan'

    def _garment_parents(self, lines):
        return lines.cutting_plan_id


class ReportBomCostFromLines(models.AbstractModel):
    _name = 'report.dotbd_garment_planning.report_gp_bom_cost_lines'
    _inherit = ['report.garment.line.mixin']
    _description = 'BOM Cost from cost lines'

    _garment_line_model = 'garment.bom.cost.line'
    _garment_parent_model = 'garment.final.bom'

    def _garment_parents(self, lines):
        return lines.final_bom_id


class ReportTnaFromTasks(models.AbstractModel):
    _name = 'report.dotbd_garment_planning.report_gp_tna_tasks'
    _inherit = ['report.garment.line.mixin']
    _description = 'Time & Action from activities'

    _garment_line_model = 'project.task'
    _garment_parent_model = 'garment.plan'

    def _garment_parents(self, lines):
        return lines.garment_plan_id


class ReportYarnProcurementFromPoLines(models.AbstractModel):
    _name = 'report.dotbd_garment_planning.report_gp_yarn_procurement_lines'
    _inherit = ['report.garment.line.mixin']
    _description = 'Yarn Procurement from purchase order lines'

    _garment_line_model = 'purchase.order.line'
    _garment_parent_model = 'garment.fabric.plan'

    def _garment_parents(self, lines):
        return lines.order_id.garment_fabric_plan_id


class ReportEmbroideryFromLines(models.AbstractModel):
    _name = 'report.dotbd_garment_planning.report_gp_embroidery_lines'
    _inherit = ['report.garment.line.mixin']
    _description = 'Embroidery / Printing from colour x size lines'

    _garment_line_model = 'garment.embroidery.plan.line'
    _garment_parent_model = 'garment.embroidery.plan'

    def _garment_parents(self, lines):
        return lines.embroidery_plan_id


class ReportPackingFromCartons(models.AbstractModel):
    _name = 'report.dotbd_garment_planning.report_gp_packing_list_cartons'
    _inherit = ['report.garment.line.mixin']
    _description = 'Packing list from cartons'

    _garment_line_model = 'garment.packing.carton'
    _garment_parent_model = 'garment.packing.plan'

    def _garment_parents(self, lines):
        return lines.packing_plan_id
