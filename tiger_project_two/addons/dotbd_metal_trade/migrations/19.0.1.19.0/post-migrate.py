def migrate(cr, version):
    # packing list names are "<packing no>-<quality>", e.g. T038A-7K: split the existing ones
    cr.execute("""
        UPDATE metal_packing_list
           SET packing_no = CASE WHEN name LIKE '%-%' THEN regexp_replace(name, '-[^-]*$', '') ELSE name END,
               quality = CASE WHEN name LIKE '%-%' THEN substring(name from '[^-]*$') END
         WHERE packing_no IS NULL AND quality IS NULL
    """)
    # a list whose coils all sit on one purchase order belongs to that order
    cr.execute("""
        UPDATE metal_packing_list p
           SET purchase_id = o.order_id
          FROM (SELECT packing_id, MIN(purchase_order_id) AS order_id
                  FROM metal_packing_list_line
                 WHERE purchase_order_id IS NOT NULL
                 GROUP BY packing_id
                HAVING COUNT(DISTINCT purchase_order_id) = 1) o
         WHERE o.packing_id = p.id AND p.purchase_id IS NULL
    """)
