# -*- coding: utf-8 -*-
"""Give the estate a survey sheet and a place on the earth.

19.0.2.1.96 adds three things to the map page: the approved survey drawing
shipped inside the module, coordinates so the Location tab can open on the
site, and the tab switcher between them.

The fields have to be filled for anyone to see any of it, and only one project
can honestly claim this particular drawing — it is Maryland Homes' approved
topographical survey of the Ghoramara / Sirajdikhan estate, not a generic
backdrop. So this stamps exactly one project: the largest land project that
has no survey image of its own. Every other project is left blank, because a
blank map page is correct and someone else's site plan is not.

Nothing is overwritten. A project that already has an uploaded image or its
own coordinates keeps them.
"""
import logging

_logger = logging.getLogger(__name__)

ASSET = '/installment_management/static/src/img/estate/maryland_survey_plan.webp'

# From the client's own Google Maps pin for Maryland Homes LTD — the place
# marker, not the viewport centre, which sits ~1 km west of it.
LAT = 23.6310608
LNG = 90.3528776


def migrate(cr, version):
    if not version:
        return
    # `map_background` is a Binary and Odoo stores it as an attachment, so
    # there is no column to test — an uploaded image is checked through
    # ir_attachment. `_survey_plan_url()` prefers an upload over the bundled
    # asset anyway, so this only avoids writing where it would never be read.
    env_projects = (
        "SELECT p.id FROM project_project p "
        " WHERE p.map_survey_asset IS NULL "
        "   AND (p.map_lat IS NULL OR p.map_lat = 0) "
        "   AND NOT EXISTS (SELECT 1 FROM ir_attachment a "
        "                    WHERE a.res_model = 'project.project' "
        "                      AND a.res_id = p.id "
        "                      AND a.res_field = 'map_background') "
        " ORDER BY p.id"
    )
    cr.execute(env_projects)
    candidates = [row[0] for row in cr.fetchall()]
    if not candidates:
        _logger.info('survey plan: every project already configured, nothing to do')
        return

    # The largest by plot count — the estate the drawing actually depicts.
    cr.execute(
        "SELECT real_estate_project_id, count(*) FROM product_template "
        "WHERE real_estate_project_id = ANY(%s) "
        "GROUP BY 1 ORDER BY 2 DESC LIMIT 1",
        (candidates,),
    )
    row = cr.fetchone()
    if not row:
        _logger.info('survey plan: no project holds any plot, nothing to do')
        return

    project_id = row[0]
    cr.execute(
        "UPDATE project_project SET map_survey_asset = %s, map_lat = %s, "
        "map_lng = %s, map_geo_zoom = 15, map_geo_span = 0.035 WHERE id = %s",
        (ASSET, LAT, LNG, project_id),
    )
    _logger.info('survey plan and coordinates set on project %s (%s plots)',
                 project_id, row[1])
