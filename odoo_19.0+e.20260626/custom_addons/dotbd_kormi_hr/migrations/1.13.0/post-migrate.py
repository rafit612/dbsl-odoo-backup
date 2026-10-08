# -*- coding: utf-8 -*-
"""Manager grants may read everything in their scope.

1.13.0 made the manager roles' presets switch on every read-only window
(scoped time off, attendance review, reports, expenses, approvals). Grants
made before then had them off, so portal managers saw much less than
internal managers. Only view switches are turned on here; nothing that
writes (edit attendance, approve leave, fix review) is touched.
"""


def migrate(cr, version):
    cr.execute("""
        UPDATE kormi_access_grant
           SET can_view_leave = TRUE,
               can_view_review = TRUE,
               can_download_reports = TRUE,
               can_view_expenses = TRUE,
               can_view_approvals = TRUE
         WHERE role IN ('manager_read', 'manager_write')
    """)
