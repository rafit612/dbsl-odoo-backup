from odoo import models, api, fields
from datetime import datetime, timedelta
from calendar import monthrange


class PosDashboard(models.Model):
    _name = "pos.sales.dashboard"
    _description = "POS Dashboard"

    def _resolve_date_range(self, filter_type, date_from=False, date_to=False):
        """Return (date_from, date_to) date objects for presets or a custom range."""
        today = fields.Date.context_today(self)
        if filter_type == "custom" and date_from and date_to:
            df = fields.Date.to_date(date_from)
            dt = fields.Date.to_date(date_to)
            if df and dt and df > dt:
                df, dt = dt, df
            return df, dt
        if filter_type == "week":
            return today - timedelta(days=7), today
        if filter_type == "month":
            return today.replace(day=1), today
        if filter_type == "year":
            return today.replace(month=1, day=1), today
        # today / default
        return today, today

    @api.model
    def get_dashboard_data(self, filter_type="today", session_id=False,
                           date_from=False, date_to=False,
                           company_id=False, config_id=False):

        today = datetime.today()
        company_id = company_id or False

        # -----------------------------
        # DATE FILTER (presets + custom range)
        # -----------------------------
        date_from, date_to = self._resolve_date_range(filter_type, date_from, date_to)
        # reusable SQL date window for every query below
        date_cond = "DATE(po.date_order) >= %s AND DATE(po.date_order) <= %s"

        # -----------------------------
        # COMPANY (main) > BRANCH (child company) resolution
        #   `config_id` param now carries the selected BRANCH (child company) id
        # -----------------------------
        Company = self.env['res.company']
        if config_id:                       # a specific branch (child company)
            comp_ids = [config_id]
        elif company_id:                    # a main company -> itself + all its branches
            comp_ids = Company.search([('id', 'child_of', company_id)]).ids
        else:                               # All Companies -> everything the user can access
            comp_ids = self.env.user.company_ids.ids
        comp_ids = comp_ids or [self.env.company.id]

        # SESSION filter reused by every query
        extra_cond = ""
        extra_params = []
        if session_id:
            extra_cond += " AND po.session_id = %s"
            extra_params.append(session_id)

        # -----------------------------
        # ORDER DOMAIN (DATE + COMPANY/BRANCH + SESSION)
        # -----------------------------
        domain = [
            ('date_order', '>=', datetime.combine(date_from, datetime.min.time())),
            ('date_order', '<=', datetime.combine(date_to, datetime.max.time())),
            ('company_id', 'in', comp_ids),
        ]
        if session_id:
            domain.append(('session_id', '=', session_id))

        orders = self.env['pos.order'].search(domain)

        total_sales = sum(orders.mapped("amount_total"))
        total_order_count = len(orders)

        lang = self.env.lang or 'en_US'

        # ---------------------------------------------------------
        # TOP PRODUCTS
        # ---------------------------------------------------------
        product_query = f"""
            SELECT pol.product_id,
                   SUM(pol.qty),
                   SUM(pol.qty * pol.price_unit)
            FROM pos_order_line pol
            JOIN pos_order po ON pol.order_id = po.id
            JOIN pos_session psx ON po.session_id = psx.id
            WHERE {date_cond}
            AND po.company_id = ANY(%s)
            {extra_cond}
        """

        params = [date_from, date_to, comp_ids] + extra_params

        product_query += """
            GROUP BY pol.product_id
            ORDER BY SUM(pol.qty) DESC
            LIMIT 10
        """

        self.env.cr.execute(product_query, tuple(params))
        product_rows = self.env.cr.fetchall()

        product_ids = [r[0] for r in product_rows]

        products = []

        if product_ids:
            product_records = self.env['product.product'].browse(product_ids)

            qty_map = {r[0]: r[1] for r in product_rows}
            amount_map = {r[0]: r[2] for r in product_rows}

            for product in product_records:
                products.append(
                    (
                        product.display_name,
                        qty_map.get(product.id, 0),
                        product.id,
                        amount_map.get(product.id, 0)
                    )
                )

        # ---------------------------------------------------------
        # STORE PERFORMANCE
        # ---------------------------------------------------------
        store_query = f"""
            SELECT pc.name,
                   COUNT(po.id),
                   SUM(po.amount_total)
            FROM pos_order po
            JOIN pos_session psx ON po.session_id = psx.id
            JOIN pos_config pc ON psx.config_id = pc.id
            WHERE {date_cond}
            AND po.company_id = ANY(%s)
            {extra_cond}
        """

        params = [date_from, date_to, comp_ids] + extra_params

        store_query += """
            GROUP BY pc.name
            ORDER BY SUM(po.amount_total) DESC
        """

        self.env.cr.execute(store_query, tuple(params))
        stores = self.env.cr.fetchall()

        # STORE RANKING
        store_ranking = []
        rank = 1

        for store in stores:
            store_ranking.append({
                "rank": rank,
                "store": store[0],
                "orders": store[1],
                "sales": store[2] or 0,
            })
            rank += 1

        # ---------------------------------------------------------
        # PAYMENT METHODS
        # ---------------------------------------------------------
        payment_query = f"""
            SELECT ppm.name->>'{lang}' AS name,
                   SUM(pp.amount) AS total
            FROM pos_payment pp
            JOIN pos_payment_method ppm ON pp.payment_method_id = ppm.id
            JOIN pos_order po ON pp.pos_order_id = po.id
            JOIN pos_session psx ON po.session_id = psx.id
            WHERE {date_cond}
            AND po.company_id = ANY(%s)
            {extra_cond}
        """

        params = [date_from, date_to, comp_ids] + extra_params

        payment_query += f"""
            GROUP BY ppm.name->>'{lang}'
            ORDER BY total DESC
        """

        self.env.cr.execute(payment_query, tuple(params))
        payments = self.env.cr.fetchall()

        # ---------------------------------------------------------
        # TOP CUSTOMERS
        # ---------------------------------------------------------
        customer_query = f"""
            SELECT rp.id,
                   rp.name,
                   SUM(po.amount_total) AS total
            FROM pos_order po
            JOIN res_partner rp ON po.partner_id = rp.id
            WHERE po.partner_id IS NOT NULL
            AND {date_cond}
            AND po.company_id = ANY(%s)
            {extra_cond}
        """

        params = [date_from, date_to, comp_ids] + extra_params

        customer_query += """
            GROUP BY rp.id, rp.name
            ORDER BY total DESC
            LIMIT 10
        """

        self.env.cr.execute(customer_query, tuple(params))
        customers = self.env.cr.fetchall()

        # ---------------------------------------------------------
        # USER INFO
        # ---------------------------------------------------------

        user = self.env.user

        user_data = {
            "name": user.name,
            "image": f"/web/image/res.users/{user.id}/image_128"
        }


        # ---------------------------------------------------------
        # POS SESSION STATUS COUNTS
        # ---------------------------------------------------------

        open_session_domain = [
            ('state', '=', 'opened'),
            ('company_id', 'in', comp_ids)
        ]

        closed_session_domain = [
            ('state', '=', 'closed'),
            ('company_id', 'in', comp_ids)
        ]

        if session_id:
            open_session_domain.append(('id', '=', session_id))
            closed_session_domain.append(('id', '=', session_id))

        open_sessions = self.env['pos.session'].search_count(open_session_domain)
        closed_sessions = self.env['pos.session'].search_count(closed_session_domain)

        # ---------------------------------------------------------
        # ACTIVE POS SESSIONS
        # ---------------------------------------------------------

        session_domain = [
            ('state', '=', 'opened'),
            ('company_id', 'in', comp_ids)
        ]

        if session_id:
            session_domain.append(('id', '=', session_id))

        sessions = self.env['pos.session'].search(session_domain)

        session_data = [{
            "id": s.id,
            "name": s.config_id.name,
            "session": s.name,
            "user": s.user_id.name,
            "config": s.config_id.name,
            "start_at":s.start_at,
        } for s in sessions]


        # currency — follow the selected company/branch (falls back to current)
        cur_company = Company.browse(comp_ids[0]) if comp_ids else self.env.company
        currency = cur_company.currency_id or self.env.company.currency_id

        currency_data = {
            "symbol": currency.symbol,
            "position": currency.position,  # before / after
        }

        # ---------------------------------------------------------
        # FILTER DROPDOWN DATA (Company [main] > Branch [child company] > Session)
        # ---------------------------------------------------------
        def _root(c):
            while c.parent_id:
                c = c.parent_id
            return c

        user_companies = self.env.user.company_ids
        roots = user_companies.filtered(lambda c: not c.parent_id) or user_companies
        companies_data = [{"id": c.id, "name": c.name} for c in roots]

        # branches = child companies (the ones that have a parent)
        branch_companies = user_companies.filtered(lambda c: c.parent_id)
        branches_data = [{
            "id": c.id, "name": c.name, "root_id": _root(c).id,
        } for c in branch_companies]

        open_sess = self.env['pos.session'].search(
            [('state', '=', 'opened'), ('company_id', 'in', user_companies.ids)])
        open_sessions_data = [{
            "id": s.id, "name": s.name, "config": s.config_id.name,
            "company_id": s.company_id.id, "root_id": _root(s.company_id).id,
        } for s in open_sess]

        closed_sess = self.env['pos.session'].search(
            [('state', '=', 'closed'), ('company_id', 'in', user_companies.ids)],
            order="stop_at desc", limit=200)
        closed_sessions_data = [{
            "id": s.id, "name": s.name, "config": s.config_id.name,
            "company_id": s.company_id.id, "root_id": _root(s.company_id).id,
        } for s in closed_sess]

        # kept for backward compatibility (old single session dropdown)
        all_session_data = open_sessions_data


        # ---------------------------------------------------------
        # ---------------------------------------------------------
        # TOP POS CATEGORIES
        # ---------------------------------------------------------
        # POS category link: Odoo 17+ uses m2m pos_categ_ids;
        # Odoo 15/16 use the single m2o pos_categ_id.
        PT = self.env['product.template']
        if 'pos_categ_ids' in PT._fields:
            _f = PT._fields['pos_categ_ids']
            cat_join = (f"JOIN {_f.relation} rel ON rel.{_f.column1} = pt.id "
                        f"JOIN pos_category pc ON pc.id = rel.{_f.column2}")
        else:
            cat_join = "JOIN pos_category pc ON pc.id = pt.pos_categ_id"
        category_query = f"""
            SELECT pc.id,
                   pc.name,
                   SUM(pol.qty) AS qty_sold
            FROM pos_order_line pol
            JOIN pos_order po ON pol.order_id = po.id
            JOIN pos_session psx ON po.session_id = psx.id
            JOIN product_product pp ON pol.product_id = pp.id
            JOIN product_template pt ON pp.product_tmpl_id = pt.id
            {cat_join}
            WHERE {date_cond}
            AND po.company_id = ANY(%s)
            {extra_cond}
        """

        params = [date_from, date_to, comp_ids] + extra_params

        category_query += """
            GROUP BY pc.id, pc.name
            ORDER BY SUM(pol.qty) DESC
            LIMIT 10
        """

        self.env.cr.execute(category_query, tuple(params))
        rows = self.env.cr.fetchall()

        categories = []

        for r in rows:
            name = r[1]

            if isinstance(name, dict):
                name = name.get(self.env.lang, list(name.values())[0])

            categories.append({
                "id": r[0],
                "name": name,
                "qty": r[2],
            })



        # ---------------------------------------------------------
        # TOP CASHIERS (Employee)
        # ---------------------------------------------------------

        top_cashiers = []

        cashier_query = f"""
            SELECT
                he.id,
                he.name,
                COUNT(po.id) AS orders,
                COALESCE(SUM(po.amount_total), 0) AS sales
            FROM pos_order po
            JOIN hr_employee he ON po.employee_id = he.id
            WHERE {date_cond}
            AND po.company_id = ANY(%s)
            {extra_cond}
        """

        params = [date_from, date_to, comp_ids] + extra_params

        cashier_query += """
            GROUP BY he.id, he.name
            ORDER BY sales DESC
            LIMIT 10
        """

        self.env.cr.execute(cashier_query, tuple(params))
        cashier_rows = self.env.cr.fetchall()
        rank = 1
        for row in cashier_rows:
            top_cashiers.append({
                "rank": rank,
                "id": row[0],
                "name": row[1],
                "orders": row[2],
                "sales": float(row[3] or 0),
            })
            rank += 1

        # ---------------------------------------------------------
        # STORE SALES COMPARISON (BASED ON FILTER)
        # ---------------------------------------------------------
        if filter_type == "month":
            # -------------------------
            # CURRENT MONTH
            # -------------------------
            current_start = today.replace(day=1).date()

            # full month end
            last_day = monthrange(today.year, today.month)[1]
            current_end = today.replace(day=last_day).date()

            # -------------------------
            # PREVIOUS MONTH
            # -------------------------
            prev_month_date = current_start - timedelta(days=1)

            previous_start = prev_month_date.replace(day=1)

            prev_last_day = monthrange(prev_month_date.year, prev_month_date.month)[1]
            previous_end = prev_month_date.replace(day=prev_last_day)

        elif filter_type == "year":

            current_start = today.replace(month=1, day=1).date()
            current_end = today.date()

            previous_start = current_start.replace(year=current_start.year - 1)
            previous_end = current_start

        else:
            period_days = (date_to - date_from).days + 1

            current_start = date_from
            current_end = date_to

            previous_start = current_start - timedelta(days=period_days)
            previous_end = current_start


        # ---------------------------------------------------------
        # DATETIME CONVERSION
        # ---------------------------------------------------------

        current_start_dt = datetime.combine(current_start, datetime.min.time())
        current_end_dt = datetime.combine(current_end, datetime.max.time())
        previous_start_dt = datetime.combine(previous_start, datetime.min.time())
        previous_end_dt = datetime.combine(previous_end, datetime.max.time())
        cmp_config = self.env['pos.session'].browse(session_id).config_id.id if session_id else False
        if cmp_config:
            current_session_filter = "AND psx.config_id = %s"
            previous_session_filter = "AND psx.config_id = %s"
        else:
            current_session_filter = ""
            previous_session_filter = ""


        comparison_query = """
            SELECT pc.name,

                SUM(CASE 
                    WHEN po.date_order >= %s 
                    AND po.date_order <= %s
                    {current_session_filter}
                    THEN po.amount_total ELSE 0
                END) AS current_sales,

                SUM(CASE 
                    WHEN po.date_order >= %s 
                    AND po.date_order <= %s
                    {previous_session_filter}
                    THEN po.amount_total ELSE 0
                END) AS previous_sales

            FROM pos_order po
            JOIN pos_session psx ON po.session_id = psx.id
            JOIN pos_config pc ON psx.config_id = pc.id
            WHERE po.company_id = ANY(%s)
        """

        comparison_query = comparison_query.format(
            current_session_filter=current_session_filter,
            previous_session_filter=previous_session_filter
        )

        # ---------------------------------------------------------
        # PARAMS (UPDATED)
        # ---------------------------------------------------------

        params = [
            current_start_dt,
            current_end_dt,
        ]

        if cmp_config:
            params.append(cmp_config)

        params += [
            previous_start_dt,
            previous_end_dt,
        ]

        if cmp_config:
            params.append(cmp_config)

        params.append(comp_ids)
        comparison_query += """
            GROUP BY pc.name
            ORDER BY pc.name
        """

        self.env.cr.execute(comparison_query, tuple(params))
        rows = self.env.cr.fetchall()
        store_comparison = []
        for r in rows:
            store_comparison.append({
                "store": r[0],
                "current": r[1] or 0,
                "previous": r[2] or 0,
            })
        # ---------------------------------------------------------
        # NOTIFICATIONS
        # ---------------------------------------------------------

        today_date = datetime.today().date()

        param_key = f"pos_dashboard_last_seen_{user.id}"

        last_seen_id = int(
            self.env['ir.config_parameter'].sudo().get_param(param_key, 0)
        )

        notification_query = """
            SELECT id, name, amount_total
            FROM pos_order
            WHERE DATE(date_order) = %s
            AND id > %s
            AND company_id = ANY(%s)
        """

        params = [today_date, last_seen_id, comp_ids]

        if session_id:
            notification_query += " AND session_id = %s"
            params.append(session_id)

        notification_query += """
            ORDER BY id DESC
            LIMIT 10
        """

        self.env.cr.execute(notification_query, tuple(params))
        notification_orders = self.env.cr.fetchall()
        notification_count = len(notification_orders)

        # ---------------------------------------------------------
        # SALES BY OUTLET + DISCOUNT / CANCELLED grids
        # ---------------------------------------------------------
        store_report = self._store_report(date_from, date_to, comp_ids,
                                          extra_cond, extra_params)
        discount_orders = self._discount_orders(date_from, date_to, comp_ids,
                                                extra_cond, extra_params, lang)
        cancelled_orders = self._cancelled_orders(date_from, date_to, comp_ids,
                                                  extra_cond, extra_params, lang)

        return {
            "total_sales": round(total_sales, 2),
            "store_report": store_report,
            "discount_orders": discount_orders,
            "cancelled_orders": cancelled_orders,
            "companies": companies_data,
            "branches": branches_data,
            "open_sessions_list": open_sessions_data,
            "closed_sessions_list": closed_sessions_data,
            "products": products,
            "stores": stores,
            "store_ranking": store_ranking,
            "payments": payments,
            "customers": customers,
            "total_order_count": total_order_count,
            "sessions": session_data,
            "all_sessions": all_session_data,
            "user": user_data,
            "notifications": notification_orders,
            "categories": categories,
            "notification_count": notification_count,
            "currency": currency_data,
            "open_sessions": open_sessions,
            "closed_sessions": closed_sessions,
            "store_comparison": store_comparison,
            "top_cashiers": top_cashiers,
        }

    # ---------------------------------------------------------
    # SALES BY OUTLET — one row per POS / store, many metrics
    # ---------------------------------------------------------
    def _store_report(self, date_from, date_to, comp_ids, extra_cond="", extra_params=None):
        date_cond = "DATE(po.date_order) >= %s AND DATE(po.date_order) <= %s"
        extra_params = list(extra_params or [])

        lang = self.env.lang or 'en_US'
        # Guests only exist when pos_restaurant is installed
        has_guests = 'customer_count' in self.env['pos.order']._fields
        guest_col = ", COALESCE(SUM(po.customer_count), 0) AS guests" if has_guests else ", 0 AS guests"
        # amount_difference (cash rounding) only exists on pos.order in Odoo 18+
        has_rounding = 'amount_difference' in self.env['pos.order']._fields
        rounding_col = (
            "COALESCE(SUM(po.amount_difference), 0) AS rounding"
            if has_rounding else "0 AS rounding"
        )

        # Order-level: orders, gross, tax, customers, tips, guests per store
        base_query = f"""
            SELECT pc.id,
                   pc.name,
                   COUNT(DISTINCT po.id) AS orders,
                   COALESCE(SUM(po.amount_total), 0) AS gross,
                   COALESCE(SUM(po.amount_tax), 0) AS tax,
                   COUNT(DISTINCT po.partner_id) AS customers,
                   COALESCE(SUM(po.tip_amount), 0) AS tips,
                   {rounding_col}
                   {guest_col}
            FROM pos_order po
            JOIN pos_session psx ON po.session_id = psx.id
            JOIN pos_config pc ON psx.config_id = pc.id
            WHERE {date_cond}
            AND po.company_id = ANY(%s)
            {extra_cond}
            GROUP BY pc.id, pc.name
        """
        self.env.cr.execute(base_query, tuple([date_from, date_to, comp_ids] + extra_params))
        base_rows = self.env.cr.fetchall()
        # indices: 0 id, 1 name, 2 orders, 3 gross, 4 tax, 5 customers, 6 tips, 7 rounding, 8 guests

        # Line-level: items (net qty), discount, cost, untaxed, returns
        line_query = f"""
            SELECT psx.config_id,
                   COALESCE(SUM(pol.qty), 0) AS items,
                   COALESCE(SUM(pol.price_unit * pol.qty * pol.discount / 100.0), 0) AS discount,
                   COALESCE(SUM(pol.total_cost), 0) AS cost,
                   COALESCE(SUM(pol.price_subtotal), 0) AS untaxed,
                   COALESCE(SUM(CASE WHEN pol.qty < 0 THEN -pol.qty ELSE 0 END), 0) AS ret_qty,
                   COALESCE(SUM(CASE WHEN pol.qty < 0 THEN -pol.price_subtotal ELSE 0 END), 0) AS ret_amt
            FROM pos_order_line pol
            JOIN pos_order po ON pol.order_id = po.id
            JOIN pos_session psx ON po.session_id = psx.id
            WHERE {date_cond}
            AND po.company_id = ANY(%s)
            {extra_cond}
            GROUP BY psx.config_id
        """
        self.env.cr.execute(line_query, tuple([date_from, date_to, comp_ids] + extra_params))
        line_map = {r[0]: r for r in self.env.cr.fetchall()}

        # Payment breakdown per store (bucketed into cash / card / other)
        pay_query = f"""
            SELECT psx.config_id,
                   ppm.name,
                   COALESCE(SUM(pp.amount), 0) AS amount
            FROM pos_payment pp
            JOIN pos_order po ON pp.pos_order_id = po.id
            JOIN pos_session psx ON po.session_id = psx.id
            JOIN pos_payment_method ppm ON pp.payment_method_id = ppm.id
            WHERE {date_cond}
            AND po.company_id = ANY(%s)
            {extra_cond}
            GROUP BY psx.config_id, ppm.name
        """
        self.env.cr.execute(pay_query, tuple([date_from, date_to, comp_ids] + extra_params))
        pay_map = {}
        for cfg, name, amount in self.env.cr.fetchall():
            if isinstance(name, dict):
                name = name.get(lang) or (next(iter(name.values())) if name else "")
            label = (name or "").lower()
            bucket = pay_map.setdefault(cfg, {"cash": 0.0, "card": 0.0, "other": 0.0})
            if "cash" in label:
                bucket["cash"] += amount or 0
            elif "card" in label:
                bucket["card"] += amount or 0
            else:
                bucket["other"] += amount or 0

        total_gross = sum(r[3] or 0 for r in base_rows) or 0

        report = []
        for r in base_rows:
            cfg = r[0]
            orders = r[2] or 0
            gross = r[3] or 0
            tax = r[4] or 0
            customers = r[5] or 0
            tips = r[6] or 0
            rounding = r[7] or 0
            guests = r[8] or 0
            ln = line_map.get(cfg)
            items = (ln[1] if ln else 0) or 0
            discount = (ln[2] if ln else 0) or 0
            cost = (ln[3] if ln else 0) or 0
            untaxed = (ln[4] if ln else (gross - tax)) or 0
            ret_qty = (ln[5] if ln else 0) or 0
            ret_amt = (ln[6] if ln else 0) or 0
            pay = pay_map.get(cfg, {"cash": 0.0, "card": 0.0, "other": 0.0})
            report.append({
                "store": r[1],
                "orders": orders,
                "guests": guests,
                "gross": round(gross, 2),
                "untaxed": round(untaxed, 2),
                "tax": round(tax, 2),
                "discount": round(discount, 2),
                "ret_amt": round(ret_amt, 2),
                "ret_qty": ret_qty,
                "avg_order": round(gross / orders, 2) if orders else 0,
                "avg_guest": round(gross / guests, 2) if guests else 0,
                "items": items,
                "customers": customers,
                "cost": round(cost, 2),
                "profit": round(untaxed - cost, 2),
                "cash": round(pay["cash"], 2),
                "card": round(pay["card"], 2),
                "other": round(pay["other"], 2),
                "tips": round(tips, 2),
                "rounding": round(rounding, 2),
                "share": round((gross / total_gross) * 100, 1) if total_gross else 0,
            })

        # Best performing store first
        report.sort(key=lambda x: x["gross"], reverse=True)
        return report

    # ---------------------------------------------------------
    # ORDERS WITH DISCOUNT (grid)
    # ---------------------------------------------------------
    def _discount_orders(self, date_from, date_to, comp_ids,
                         extra_cond="", extra_params=None, lang="en_US"):
        extra_params = list(extra_params or [])
        date_cond = "DATE(po.date_order) >= %s AND DATE(po.date_order) <= %s"
        disc_expr = "COALESCE(SUM(pol.price_unit * pol.qty * pol.discount / 100.0), 0)"
        query = f"""
            SELECT po.name,
                   po.date_order,
                   pc.name AS branch,
                   ps.name AS session,
                   ps.state AS session_state,
                   COALESCE(rp.name, 'Walk-in') AS customer,
                   {disc_expr} AS discount,
                   po.amount_total
            FROM pos_order po
            JOIN pos_order_line pol ON pol.order_id = po.id
            JOIN pos_session psx ON po.session_id = psx.id
            JOIN pos_config pc ON psx.config_id = pc.id
            LEFT JOIN pos_session ps ON po.session_id = ps.id
            LEFT JOIN res_partner rp ON po.partner_id = rp.id
            WHERE {date_cond}
            AND po.company_id = ANY(%s)
            {extra_cond}
            GROUP BY po.id, po.name, po.date_order, pc.name, ps.name, ps.state, rp.name, po.amount_total
            HAVING {disc_expr} > 0
            ORDER BY discount DESC
            LIMIT 200
        """
        self.env.cr.execute(query, tuple([date_from, date_to, comp_ids] + extra_params))
        return [{
            "order": r[0],
            "date": r[1],
            "branch": r[2],
            "session": r[3],
            "session_state": r[4],
            "customer": r[5],
            "discount": round(r[6] or 0, 2),
            "total": round(r[7] or 0, 2),
        } for r in self.env.cr.fetchall()]

    # ---------------------------------------------------------
    # CANCELLED ORDERS (grid)
    # ---------------------------------------------------------
    def _cancelled_orders(self, date_from, date_to, comp_ids,
                          extra_cond="", extra_params=None, lang="en_US"):
        extra_params = list(extra_params or [])
        date_cond = "DATE(po.date_order) >= %s AND DATE(po.date_order) <= %s"
        query = f"""
            SELECT po.name,
                   po.date_order,
                   pc.name AS branch,
                   ps.name AS session,
                   ps.state AS session_state,
                   COALESCE(rp.name, 'Walk-in') AS customer,
                   COALESCE(he.name, '') AS cashier,
                   po.amount_total
            FROM pos_order po
            JOIN pos_session psx ON po.session_id = psx.id
            JOIN pos_config pc ON psx.config_id = pc.id
            LEFT JOIN pos_session ps ON po.session_id = ps.id
            LEFT JOIN res_partner rp ON po.partner_id = rp.id
            LEFT JOIN hr_employee he ON po.employee_id = he.id
            WHERE po.state = 'cancel'
            AND {date_cond}
            AND po.company_id = ANY(%s)
            {extra_cond}
            ORDER BY po.date_order DESC
            LIMIT 200
        """
        self.env.cr.execute(query, tuple([date_from, date_to, comp_ids] + extra_params))
        return [{
            "order": r[0],
            "date": r[1],
            "branch": r[2],
            "session": r[3],
            "session_state": r[4],
            "customer": r[5],
            "cashier": r[6],
            "total": round(r[7] or 0, 2),
        } for r in self.env.cr.fetchall()]

    # Product Details
    @api.model
    def get_product_sales_details(self, product_id, filter_type="today", session_id=False,
                                  date_from=False, date_to=False):

        comp_ids = self.env.user.company_ids.ids
        date_from, date_to = self._resolve_date_range(filter_type, date_from, date_to)

        query = """
            SELECT pol.id,
                   po.name,
                   po.date_order,
                   pol.qty,
                   pol.price_unit,
                   pol.qty * pol.price_unit
            FROM pos_order_line pol
            JOIN pos_order po ON pol.order_id = po.id
            JOIN pos_session psx ON po.session_id = psx.id
            WHERE pol.product_id = %s
            AND DATE(po.date_order) >= %s
            AND DATE(po.date_order) <= %s
            AND po.company_id = ANY(%s)
        """

        params = [product_id, date_from, date_to, comp_ids]

        if session_id:
            query += " AND po.session_id = %s"
            params.append(session_id)

        query += """
            ORDER BY po.date_order DESC
            LIMIT 30
        """

        self.env.cr.execute(query, tuple(params))
        rows = self.env.cr.fetchall()

        result = []

        for r in rows:
            result.append({
                "id": r[0],
                "order": r[1],
                "date": r[2],
                "qty": r[3],
                "price": r[4],
                "total": r[5],
            })

        return result


    @api.model
    def mark_notifications_read(self):

        user = self.env.user

        last_order = self.env['pos.order'].search(
            [('company_id', '=', self.env.company.id)],
            order="id desc",
            limit=1
        )

        param_key = f"pos_dashboard_last_seen_{user.id}"

        self.env['ir.config_parameter'].sudo().set_param(
            param_key,
            last_order.id if last_order else 0
        )

        return True

    # category related product
    @api.model
    def get_category_products(self, category_id, filter_type="today", session_id=False,
                              date_from=False, date_to=False):

        company_id = self.env.company.id
        date_from, date_to = self._resolve_date_range(filter_type, date_from, date_to)

        domain = [
            ('order_id.date_order', '>=', datetime.combine(date_from, datetime.min.time())),
            ('order_id.date_order', '<=', datetime.combine(date_to, datetime.max.time())),
            ('order_id.company_id', '=', company_id),
            (('product_id.product_tmpl_id.pos_categ_ids' if 'pos_categ_ids' in self.env['product.template']._fields else 'product_id.product_tmpl_id.pos_categ_id'), 'in', [category_id]),
        ]

        if session_id:
            domain.append(('order_id.session_id', '=', session_id))

        lines = self.env['pos.order.line'].search(domain)

        products = {}

        for line in lines:
            product = line.product_id
            qty = line.qty

            if product.id not in products:
                products[product.id] = {
                    "id": product.id,
                    "name": product.display_name,
                    "qty": 0
                }

            products[product.id]["qty"] += qty

        result = sorted(
            products.values(),
            key=lambda x: x["qty"],
            reverse=True
        )[:30]

        return result
