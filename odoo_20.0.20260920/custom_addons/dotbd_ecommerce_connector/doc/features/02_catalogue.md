# 02 · Catalogue — products, variants, categories, tags, images

Module: `dotbd_ecommerce_connector` (depends only on `product`).

## F-02.1 Variable products → variants

**User sees:** a WooCommerce T-shirt with Size × Colour arrives as one Odoo
product with its variants, each with the right SKU and price.

**Odoo 19 connection:**

| WooCommerce | Odoo 19 | Binding |
|---|---|---|
| global attribute `products/attributes/<id>` | `product.attribute` (`create_variant='always'`) | `product.attribute` ↔ attr id |
| term `products/attributes/<id>/terms` | `product.attribute.value` | value ↔ term id |
| local (custom) attribute | `product.attribute` matched by name | none (no id on the shop) |
| variable product | `product.template` + `attribute_line_ids` | template ↔ product id |
| variation `products/<id>/variations` | `product.product` found through `product_template_attribute_value_ids` | variant ↔ variation id |

Steps:
1. Create/find attributes and values (batched per page).
2. Write `attribute_line_ids` once, so Odoo generates the variants.
3. For each variation, find the variant whose attribute values match. Set
   `default_code`, `lst_price` extra via `price_extra` on
   `product.template.attribute.value`, `barcode` from `global_unique_id` when set.
4. Variations with "Any Size" (empty option) → log a warning and bind to
   the first matching variant. Odoo has no "any" variant.

Watch out: rewriting `attribute_line_ids` on an existing template archives
variants. Only **add** lines/values on re-import, never remove them.

## F-02.2 Categories, tags, images

| WooCommerce | Odoo 19 | Note |
|---|---|---|
| `products/categories` (tree via `parent`) | `product.category` under the backend's root category, or `product.public.category` if `website_sale` is installed (bridge) | import parents first |
| `products/tags` | `product.tag` (`product_tag_ids`) | |
| `images[0]` | `product.template.image_1920` | download with timeout + max 5 MB; skip unchanged `src` (store hash on binding) |
| `images[1:]` | `product.image` only with `website_sale` | bridge module, optional |

## F-02.3 Export Odoo → WooCommerce

**User sees:** on a product, **Publish to shop** (select shop). The product goes out as
`status=draft` first; **Publish** / **Unpublish** buttons after that.

- `product.template` smart button *Shops (n)* → its bindings.
- Server action (list view, multi-select) **Export to shop…** opens a wizard
  (`TransientModel`) to pick shop + status.
- Payload built by `_woo_product_payload(template)`; variants go through
  `products/<id>/variations/batch` (≤ 100 per call).
- Binding `sync_direction='export'`. A re-export sends `PUT`, never a second `POST`.

## F-02.4 Exclude from sync

`product.template.ecommerce_exclude_ids` (Many2many backends). The importer skips a
product that is bound and excluded; stock/price export ignores it.

## Views (Odoo 19 XML)

- Product form: `<xpath expr="//div[@name='button_box']" position="inside">`
  smart button; never replace the arch.
- Search filter *Not on any shop*: domain on a **stored** computed
  `ecommerce_binding_count`. Non-stored computed fields cannot group_by in 19.

## WooCommerce API

`GET products?per_page=100&page=n&modified_after=`, `GET products/<id>/variations`,
`GET products/attributes`, `.../terms`, `GET products/categories`, `GET products/tags`,
`POST products`, `PUT products/<id>`, `POST products/<id>/variations/batch`.

## Tests

Fixtures `tests/fixtures/woo/product_variable.json`, `variations.json`:
- 2×3 attributes → 6 variants, SKUs set, re-import creates nothing new.
- Rename a term on the shop → value renamed, variant kept.
- Export draft → payload `status == 'draft'`, binding created with export direction.

## Skills used

`odoo-development` (variant generation, inheritance, stored computed for search),
`api-and-interface-design` (batch limits, pagination), `ux-interface-design`
(wizard only for the one-off export choice).
