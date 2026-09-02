# -*- coding: utf-8 -*-
"""Interactive estate map: plots, roads, reserved areas, blocks (v19.0.2.1.95).

WHERE THE GEOMETRY COMES FROM — read this before trusting a shape.

There is no survey geometry in the business data. What exists per plot is
`re_block_sector`, `re_road_number`, `re_plot_number` and `re_size` — enough to
say *where a plot sits in the estate's addressing scheme*, not where it sits on
the ground. So the map works in two layers, and they are deliberately kept
apart:

  * **Surveyed** — `map_shape` holds real polygon points traced from the
    approved survey plan (or exported from the CAD file). Authoritative.
  * **Schematic** — generated from block / road / plot number by
    `project.project.action_generate_schematic_map()`. Every plot on a road
    becomes a rectangle in a row, roads stack down the block. It is a
    *diagram*, not a survey: adjacency and ordering are true, shapes and
    distances are not.

`map_is_schematic` records which one a plot is using, the UI labels it, and a
schematic shape is never written over a surveyed one. Anything else would put an
invented boundary in front of someone selling land, which is the one thing a
map like this must not do.

Real-world coordinates (`map_lat` / `map_lng`) are separate again and optional —
they exist so a future tile-based view can pin the estate on OpenStreetMap
without any of the above changing.
"""
import json
import logging
import math

from odoo import _, api, fields, models

_logger = logging.getLogger(__name__)

# Status colours are defined once, here, and shipped to the client with the
# data — so the legend, the plots and any future export can never disagree.
MAP_STATUS = [
    ('available', 'Available', '#2E7D32'),
    ('booked',    'Booked',    '#F9A825'),
    ('sold',      'Sold',      '#C62828'),
    ('reserved',  'Reserved',  '#6A1B9A'),
]
STATUS_COLOUR = {code: colour for code, _label, colour in MAP_STATUS}


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    # ── geometry ──────────────────────────────────────────────────────
    map_shape = fields.Text(
        string='Map Shape',
        help='Polygon points in the project\'s own coordinate space, as '
             '"x,y x,y x,y". Empty means this plot has no shape yet and will '
             'be laid out schematically.')
    map_is_schematic = fields.Boolean(
        string='Shape is Schematic', default=False, readonly=True,
        help='True when the shape was generated from block/road/plot number '
             'rather than traced from the survey plan. A schematic shape shows '
             'the plot in the right place in the sequence, not its real '
             'boundary or size.')
    map_lat = fields.Float(string='Latitude', digits=(10, 7))
    map_lng = fields.Float(string='Longitude', digits=(10, 7))

    map_status = fields.Selection(
        [(code, label) for code, label, _c in MAP_STATUS],
        string='Map Status', compute='_compute_map_status',
        help='What the map paints this plot. Derived from the plans it appears '
             'on — never set by hand, so the map cannot drift from the sales.')

    # Deliberately NOT stored. The value depends on the STATE of a plan two
    # relations away, and there is no dependency path from here that Odoo would
    # invalidate when that plan is confirmed — a stored field would keep saying
    # "available" about a plot sold last week, which is the single worst thing
    # this map could do. Computed in one batched query instead, so drawing 2,800
    # plots still costs one search rather than 2,800.
    def _compute_map_status(self):
        """Sold / booked / available, straight from the plans.

        A plot is SOLD once it sits on a confirmed, running or completed plan;
        BOOKED while that plan is still a draft; RESERVED when the product is
        marked unavailable with no plan behind it; AVAILABLE otherwise. Reading
        it from the plans rather than storing a flag is what stops the map
        saying "available" about a plot somebody bought last week.
        """
        Line = self.env['installment.plan.line']
        templates = self.filtered(lambda t: t.id)
        if not templates:
            return
        sold_states = ('confirmed', 'in_progress', 'completed')
        by_template = {}
        # Domain traverses product_id (stored) to reach the template: the line's
        # own product_tmpl_id is a non-stored related field and cannot be
        # searched on.
        for line in Line.sudo().search([
            ('product_id.product_tmpl_id', 'in', templates.ids),
        ]):
            state = line.plan_id.state
            rank = 2 if state in sold_states else (1 if state == 'draft' else 0)
            key = line.product_id.product_tmpl_id.id
            by_template[key] = max(by_template.get(key, 0), rank)
        for template in self:
            rank = by_template.get(template.id, 0)
            if rank == 2:
                template.map_status = 'sold'
            elif rank == 1:
                template.map_status = 'booked'
            elif template.re_availability and template.re_availability not in (
                    'available', 'ready'):
                template.map_status = 'reserved'
            else:
                template.map_status = 'available'


class ProjectProject(models.Model):
    _inherit = 'project.project'

    map_background = fields.Binary(
        string='Survey Plan Image',
        help='The approved layout drawing, shown underneath the plots so a '
             'schematic can be checked against the real plan by eye.')
    map_background_filename = fields.Char()
    map_width = fields.Integer(string='Map Width', default=1600)
    map_height = fields.Integer(string='Map Height', default=1200)
    map_plot_count = fields.Integer(compute='_compute_map_plot_count')

    # The survey plan the client actually approved ships with the module, so a
    # fresh database shows the real drawing instead of an empty canvas. An
    # uploaded `map_background` always wins — this is only the fallback.
    map_survey_asset = fields.Char(
        string='Bundled Survey Plan',
        help='Path of a survey drawing shipped inside the module, used when no '
             'image has been uploaded on this project.')

    # Where the estate is on the earth. Filled in per project so the OSM view
    # opens on the site instead of on a hardcoded guess; a project with no
    # coordinates simply shows no location tab.
    map_lat = fields.Float(string='Latitude', digits=(10, 7))
    map_lng = fields.Float(string='Longitude', digits=(10, 7))
    map_geo_zoom = fields.Integer(string='Map Zoom', default=15)
    map_geo_span = fields.Float(
        string='Map Span (degrees)', default=0.035,
        help='Half-width of the box the embedded OpenStreetMap opens on. '
             '0.035 is roughly 4 km — about the width of this estate.')

    def _survey_plan_url(self):
        """The full-resolution survey drawing for this project, or ''.

        An image uploaded on the project always wins over the bundled one: the
        module ships Maryland's approved plan, but every other estate has its
        own drawing and must be able to replace it without touching code.
        """
        self.ensure_one()
        if self.map_background:
            return '/web/image/project.project/%s/map_background' % self.id
        return self.map_survey_asset or ''

    def _geo_payload(self):
        """What the OpenStreetMap tab needs, or False when the site has no
        coordinates yet — better an absent tab than a map of the wrong place."""
        self.ensure_one()
        if not (self.map_lat and self.map_lng):
            return False
        span = self.map_geo_span or 0.035
        return {
            'lat': self.map_lat,
            'lng': self.map_lng,
            'zoom': self.map_geo_zoom or 15,
            # OpenStreetMap's embed endpoint takes a bounding box, not a
            # centre+zoom, so the box is derived here rather than in JS.
            'bbox': '%s,%s,%s,%s' % (
                round(self.map_lng - span, 6), round(self.map_lat - span * 0.75, 6),
                round(self.map_lng + span, 6), round(self.map_lat + span * 0.75, 6),
            ),
        }

    def _compute_map_plot_count(self):
        Product = self.env['product.template']
        for project in self:
            project.map_plot_count = Product.search_count(
                [('real_estate_project_id', '=', project.id)])

    # ── schematic layout ──────────────────────────────────────────────

    def action_generate_schematic_map(self):
        """Lay every unshaped plot out by block -> road -> plot number.

        Deterministic: the same data always produces the same picture, so the
        map does not reshuffle between page loads. Only touches plots whose
        shape is missing or was itself generated — a traced survey shape is
        never overwritten.
        """
        self.ensure_one()
        Product = self.env['product.template'].sudo()
        plots = Product.search([
            ('real_estate_project_id', '=', self.id),
        ], order='re_block_sector, re_road_number, re_plot_number, id')
        candidates = plots.filtered(lambda p: not p.map_shape or p.map_is_schematic)
        if not candidates:
            return self._map_notification(
                _('Nothing to lay out'),
                _('Every plot in this project already has a surveyed shape.'))

        # group: block -> road -> [plots]
        blocks = {}
        for plot in candidates:
            block = (plot.re_block_sector or '').strip() or _('Unblocked')
            road = (plot.re_road_number or '').strip() or _('—')
            blocks.setdefault(block, {}).setdefault(road, []).append(plot)

        # A road is drawn as a strip of cells. Nothing caps how many cells a
        # strip may hold, so a road carrying 120 plots became a single strip
        # 5,700px wide — and fitted to a screen alongside the survey image it
        # rendered as one long solid bar. Wrapping is what makes the diagram
        # readable: a long road becomes several short lines instead of one
        # unreadable ribbon.
        PLOT_W, PLOT_H = 46.0, 34.0
        GAP, LINE_GAP = 4.0, 6.0
        ROAD_GAP, BLOCK_GAP = 30.0, 46.0
        MARGIN, ROAD_LABEL_W, BLOCK_LABEL_H = 48.0, 128.0, 34.0
        PER_LINE = 20          # cells before a road wraps onto the next line

        # Measure every block before placing anything. Stacking all of them
        # straight down gave Sector-1 a canvas of 1,220 x 19,394 — a 1:16
        # ribbon, and fitted to a screen every cell in it is an invisible
        # sliver. That is the same failure the previous algorithm's own
        # comment warned about, and stacking by block reintroduced it.
        # Blocks are packed into columns instead, the column count chosen so
        # the finished canvas lands near 4:3.
        measured = []
        for block in sorted(blocks):
            roads = sorted(blocks[block], key=_road_sort_key)
            height = BLOCK_LABEL_H
            width = 0.0
            for road in roads:
                count = len(blocks[block][road])
                lines = math.ceil(count / PER_LINE) or 1
                per_line = min(count, PER_LINE)
                height += lines * (PLOT_H + LINE_GAP) + ROAD_GAP
                width = max(width, ROAD_LABEL_W + per_line * (PLOT_W + GAP))
            measured.append({'block': block, 'roads': roads,
                             'w': width, 'h': height + BLOCK_GAP})

        col_w = max(b['w'] for b in measured) + BLOCK_GAP
        total_h = sum(b['h'] for b in measured)
        best, columns = None, 1
        for candidate in range(1, len(measured) + 1):
            # blocks are whole; a column holds as many as fit under the target
            target_h = total_h / candidate
            height = 0.0
            running = 0.0
            for b in measured:
                if running and running + b['h'] > target_h:
                    height = max(height, running)
                    running = 0.0
                running += b['h']
            height = max(height, running)
            width = candidate * col_w
            score = abs((width / max(height, 1.0)) - 4.0 / 3.0)
            if best is None or score < best:
                best, columns = score, candidate
            if width > 8000:
                break
        target_h = total_h / columns

        placed = 0
        x_max = y_max = 0.0
        col = 0
        y = MARGIN
        running = 0.0

        for measure in measured:
            block = measure['block']
            if running and running + measure['h'] > target_h and col < columns - 1:
                col += 1
                y = MARGIN
                running = 0.0
            running += measure['h']
            x0 = MARGIN + col * col_w

            y += BLOCK_LABEL_H
            block_top = y
            for road in measure['roads']:
                road_plots = blocks[block][road]
                lines = math.ceil(len(road_plots) / PER_LINE) or 1
                for index, plot in enumerate(road_plots):
                    line = index // PER_LINE
                    column = index % PER_LINE
                    x = x0 + ROAD_LABEL_W + column * (PLOT_W + GAP)
                    top = y + line * (PLOT_H + LINE_GAP)
                    points = '%.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f' % (
                        x, top, x + PLOT_W, top,
                        x + PLOT_W, top + PLOT_H, x, top + PLOT_H)
                    plot.write({'map_shape': points, 'map_is_schematic': True})
                    placed += 1
                    x_max = max(x_max, x + PLOT_W)
                    y_max = max(y_max, top + PLOT_H)
                y += lines * (PLOT_H + LINE_GAP) + ROAD_GAP
            # A block that somehow held no road must still advance, or the
            # next block would be drawn on top of this one.
            if y == block_top:
                y += PLOT_H
            y += BLOCK_GAP

        width_needed = x_max
        height_needed = y_max

        self.map_width = int(max(width_needed + MARGIN, 800))
        self.map_height = int(max(height_needed + MARGIN, 600))
        _logger.info('Estate map: laid out %s plots for project %s',
                     len(candidates), self.display_name)
        return self._map_notification(
            _('Schematic map generated'),
            _('%(count)s plots laid out by block, road and plot number. These '
              'are diagram positions, not survey boundaries — upload the '
              'survey plan image to check them against the real layout.',
              count=len(candidates)))

    def _map_notification(self, title, message):
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'title': title, 'message': message,
                       'type': 'info', 'sticky': False},
        }

    def action_open_estate_map(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'estate_map_page_action',
            'name': _('Plot Map — %s', self.display_name),
            'target': 'current',
            'context': {'default_project_id': self.id, 'active_id': self.id},
        }


class EstateMap(models.Model):
    """Read side of the map.

    A concrete model with an access line rather than an AbstractModel, matching
    commission.dashboard: the page calls these methods over RPC, and an RPC call
    is access-checked against a real model. It still stores nothing — every
    number below is read from the plots and plans at the moment it is asked, so
    the map cannot disagree with the sales.
    """
    _name = 'estate.map'
    _description = 'Estate Map Data'

    name = fields.Char(default='Estate Map')

    @api.model
    def get_projects(self):
        """Projects that can be mapped, newest-first by plot count."""
        Project = self.env['project.project']
        projects = Project.search([('is_real_estate', '=', True)])
        if not projects:
            projects = Project.search([])
        out = []
        for project in projects:
            count = self.env['product.template'].search_count(
                [('real_estate_project_id', '=', project.id)])
            if not count:
                continue
            out.append({
                'id': project.id,
                'name': project.display_name,
                'plot_count': count,
            })
        return sorted(out, key=lambda p: -p['plot_count'])

    @api.model
    def get_map_data(self, project_id=None):
        """Everything the map page draws, in one call.

        One call rather than one per plot: 2,800 plots is a normal estate, and
        a request per plot would make the page unusable. The payload is plain
        JSON-able types so the client never has to know about Odoo records.
        """
        Project = self.env['project.project']
        project = Project.browse(project_id).exists() if project_id else Project
        if not project:
            candidates = self.get_projects()
            if not candidates:
                return {'project': False, 'plots': [], 'stats': {},
                        'legend': self._legend()}
            project = Project.browse(candidates[0]['id'])

        plots = self.env['product.template'].search(
            [('real_estate_project_id', '=', project.id)],
            order='re_block_sector, re_road_number, re_plot_number, id')

        # One query for the plans behind every plot, instead of walking each
        # plot's own lines — the difference between one query and 2,800.
        plan_by_template = {}
        for line in self.env['installment.plan.line'].sudo().search(
                [('product_id.product_tmpl_id', 'in', plots.ids)]):
            plan = line.plan_id
            key = line.product_id.product_tmpl_id.id
            best = plan_by_template.get(key)
            if best is None or _plan_rank(plan) > _plan_rank(best):
                plan_by_template[key] = plan

        # Paid-to-date is not on the plan; it is the sum of its schedule rows.
        # One grouped query for every plan on the map, rather than one per plot.
        paid_by_plan = {}
        plan_ids = [p.id for p in plan_by_template.values()]
        if plan_ids:
            for plan, amount in self.env['installment.schedule'].sudo()._read_group(
                    [('plan_id', 'in', plan_ids)], ['plan_id'], ['paid_amount:sum']):
                paid_by_plan[plan.id] = amount or 0.0

        currency = project.company_id.currency_id or self.env.company.currency_id
        records, stats = [], {
            'total': 0, 'available': 0, 'booked': 0, 'sold': 0, 'reserved': 0,
            'value_total': 0.0, 'value_sold': 0.0, 'value_available': 0.0,
            'schematic': 0, 'unshaped': 0,
        }
        for plot in plots:
            plan = plan_by_template.get(plot.id)
            status = plot.map_status or 'available'
            price = plot.re_total_selling_price or plot.list_price or 0.0
            stats['total'] += 1
            stats[status] = stats.get(status, 0) + 1
            stats['value_total'] += price
            if status == 'sold':
                stats['value_sold'] += price
            elif status == 'available':
                stats['value_available'] += price
            if plot.map_is_schematic:
                stats['schematic'] += 1
            if not plot.map_shape:
                stats['unshaped'] += 1
            records.append({
                'id': plot.id,
                'name': plot.name,
                'plot_no': plot.re_plot_number or '',
                'road': plot.re_road_number or '',
                'block': (plot.re_block_sector or '').strip(),
                'size': plot.re_size or 0.0,
                'size_unit': plot.re_size_unit_id.name or '',
                'facing': plot.re_facing or '',
                'type': plot.real_estate_type or '',
                'floor': plot.re_floor_number or 0,
                'unit_no': plot.re_unit_number or '',
                'price': price,
                'status': status,
                'colour': STATUS_COLOUR.get(status, '#607D8B'),
                'shape': plot.map_shape or '',
                'schematic': bool(plot.map_is_schematic),
                'lat': plot.map_lat or 0.0,
                'lng': plot.map_lng or 0.0,
                'plan': {
                    'id': plan.id,
                    'name': plan.name,
                    'state': plan.state,
                    'customer': plan.partner_id.display_name or '',
                    'total': plan.total_amount or 0.0,
                    'paid': paid_by_plan.get(plan.id, 0.0),
                    'due': (plan.total_amount or 0.0) - paid_by_plan.get(plan.id, 0.0),
                } if plan else False,
            })

        return {
            'project': {
                'id': project.id,
                'name': project.display_name,
                'width': project.map_width or 1600,
                'height': project.map_height or 1200,
                'has_background': bool(project.map_background or project.map_survey_asset),
                'background_url': (
                    '/web/image/project.project/%s/map_background' % project.id
                    if project.map_background else (project.map_survey_asset or '')),
                'survey_url': project._survey_plan_url(),
                'geo': project._geo_payload(),
            },
            'projects': self.get_projects(),
            'plots': records,
            'stats': stats,
            'legend': self._legend(),
            'currency': {
                'symbol': currency.symbol or '',
                'position': currency.position or 'before',
            },
        }

    @api.model
    def get_vertical_readiness(self):
        """How close the data actually is to a flat map / 3D view.

        The two vertical pages are placeholders, and a placeholder that states
        the gap as a number is worth more than one that says "coming soon".
        Counted live, so it improves on its own as flats get surveyed.
        """
        Product = self.env['product.template']
        vertical = ['apartment', 'flat', 'ready_flat',
                    'under_construction_flat', 'duplex', 'condominium']
        base = [('real_estate_type', 'in', vertical)]
        return {
            'flats': Product.search_count(base),
            'with_floor': Product.search_count(base + [('re_floor_number', '>', 0)]),
            'with_unit': Product.search_count(base + [('re_unit_number', '!=', False)]),
            'with_shape': Product.search_count(base + [('map_shape', '!=', False)]),
        }

    def _legend(self):
        return [{'code': code, 'label': label, 'colour': colour}
                for code, label, colour in MAP_STATUS]


def _plan_rank(plan):
    return {'completed': 4, 'in_progress': 3, 'confirmed': 2,
            'draft': 1}.get(plan.state, 0)


def _road_sort_key(road):
    """Sort "Road 2" before "Road 10" — plain string order puts 10 first, which
    makes a map of a real estate look shuffled."""
    digits = ''.join(ch for ch in road if ch.isdigit())
    return (int(digits) if digits else math.inf, road)
