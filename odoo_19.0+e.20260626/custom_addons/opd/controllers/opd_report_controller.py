# from odoo import http
# from odoo.http import request
# from odoo.addons.web.controllers.report import ReportController

# from odoo.exceptions import AccessError


# class OpdReportController(ReportController):
#     @http.route('/report/pdf/<string:report_name>/<int:docids>', type='http', auth="user", website=True)
#     def get_pdf_report_in_browser(self, report_name, docids, **kw):
#         try:
#             # Try to find the report by XML ID
#             report = request.env.ref(report_name)
#             if not report:
#                 return request.not_found()
            
#             # Render the PDF report
#             pdf_content, content_type = report._render_qweb_pdf(docids)
            
#             # Prepare the response headers
#             response = request.make_response(pdf_content, [
#                 ('Content-Type', 'application/pdf'),
#                 ('Content-Length', len(pdf_content)),
#                 ('Content-Disposition', 'inline; filename="report.pdf"')
#             ])
#             return response

#         except AccessError:
#             return request.not_found()
#         except Exception as e:
#             # Log the exception for debugging
#             error_message = f"Error generating PDF report: {str(e)}"
#             request.env.cr.rollback()
#             request.env['ir.logging'].sudo().create({
#                 'name': "PDF Report Error",
#                 'type': "server",
#                 'level': "error",
#                 'message': error_message,
#                 'path': "custom_report_controller.py",
#                 'func': "get_pdf_report_in_browser",
#                 'line': 20,
#             })
#             return request.not_found()
