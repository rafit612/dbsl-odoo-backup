<?php
/**
 * Seed the local WooCommerce shop for the live Odoo connector test.
 * Run:  wp eval-file wordpress_connector_map/rec/wp_seed.php
 *
 * Store: USD, United States, no tax rates (an untaxed shop — the case that
 * used to pick up Odoo's default sales tax). Catalogue:
 *   Apparel     → Cotton T-Shirt (variable: Color Red/Blue × Size M/L)
 *   Kitchen     → Ceramic Coffee Mug (simple)
 *   Accessories → Leather Wallet (simple), Canvas Tote Bag (simple)
 * Stock is managed on every product/variation; Odoo will push the real
 * quantities later, so the values here are placeholders.
 * Customer: jane@example.com / Customer#2026 (registered user orders).
 * Classic [woocommerce_cart] / [woocommerce_checkout] pages, so the
 * classic-API test gateway (mu-plugin) shows at checkout.
 */

// ---- store settings
update_option( 'woocommerce_currency', 'USD' );
update_option( 'woocommerce_default_country', 'US:CA' );
update_option( 'woocommerce_store_address', '1 Market Street' );
update_option( 'woocommerce_store_city', 'San Francisco' );
update_option( 'woocommerce_store_postcode', '94105' );
update_option( 'woocommerce_calc_taxes', 'no' );
update_option( 'woocommerce_manage_stock', 'yes' );
update_option( 'woocommerce_notify_no_stock_amount', '0' );
update_option( 'woocommerce_hide_out_of_stock_items', 'no' );
update_option( 'woocommerce_enable_guest_checkout', 'yes' );
update_option( 'woocommerce_enable_checkout_login_reminder', 'yes' );
update_option( 'woocommerce_coming_soon', 'no' );
update_option( 'woocommerce_store_pages_only', 'no' );
update_option( 'woocommerce_feature_order_attribution_enabled', 'no' );
update_option( 'blogname', 'DBSL Demo Store' );
update_option( 'blogdescription', 'Live WooCommerce ⇄ Odoo test shop' );

// ---- payment: Cash on Delivery
update_option( 'woocommerce_cod_settings', array(
	'enabled' => 'yes', 'title' => 'Cash on delivery',
	'description' => 'Pay with cash when your order is delivered.',
	'instructions' => 'Pay with cash upon delivery.', 'enable_for_methods' => array(),
	'enable_for_virtual' => 'yes',
) );

// ---- shipping: one zone, flat rate 5.00 everywhere
global $wpdb;
if ( ! $wpdb->get_var( "SELECT COUNT(*) FROM {$wpdb->prefix}woocommerce_shipping_zones WHERE zone_name='Everywhere'" ) ) {
	$zone = new WC_Shipping_Zone();
	$zone->set_zone_name( 'Everywhere' );
	$zone->save();
	$instance_id = $zone->add_shipping_method( 'flat_rate' );
	update_option( 'woocommerce_flat_rate_' . $instance_id . '_settings', array(
		'title' => 'Flat rate', 'tax_status' => 'none', 'cost' => '5.00',
	) );
}
// The "Rest of the world" zone (id 0) gets the same flat rate.
$rest = new WC_Shipping_Zone( 0 );
if ( ! $rest->get_shipping_methods() ) {
	$iid = $rest->add_shipping_method( 'flat_rate' );
	update_option( 'woocommerce_flat_rate_' . $iid . '_settings', array(
		'title' => 'Flat rate', 'tax_status' => 'none', 'cost' => '5.00',
	) );
}

// ---- classic cart / checkout pages
foreach ( array( 'cart' => '[woocommerce_cart]', 'checkout' => '[woocommerce_checkout]' ) as $key => $shortcode ) {
	$page_id = wc_get_page_id( $key );
	if ( $page_id > 0 ) {
		wp_update_post( array( 'ID' => $page_id, 'post_content' => '<!-- wp:shortcode -->' . $shortcode . '<!-- /wp:shortcode -->' ) );
	}
}

// ---- remove the bootstrap's placeholder products
foreach ( wc_get_products( array( 'limit' => -1, 'status' => 'any' ) ) as $old ) {
	$old->delete( true );
}

// ---- categories
function dbsl_cat( $name ) {
	$term = term_exists( $name, 'product_cat' );
	if ( ! $term ) {
		$term = wp_insert_term( $name, 'product_cat' );
	}
	return (int) $term['term_id'];
}
$apparel     = dbsl_cat( 'Apparel' );
$kitchen     = dbsl_cat( 'Kitchen' );
$accessories = dbsl_cat( 'Accessories' );

// ---- simple products
function dbsl_simple( $name, $sku, $price, $cat, $qty, $desc ) {
	$p = new WC_Product_Simple();
	$p->set_name( $name );
	$p->set_sku( $sku );
	$p->set_regular_price( $price );
	$p->set_category_ids( array( $cat ) );
	$p->set_manage_stock( true );
	$p->set_stock_quantity( $qty );
	$p->set_description( $desc );
	$p->set_status( 'publish' );
	return $p->save();
}
dbsl_simple( 'Ceramic Coffee Mug', 'MUG-001', '12.00', $kitchen, 50, 'A 350 ml stoneware mug.' );
dbsl_simple( 'Leather Wallet', 'WAL-001', '45.00', $accessories, 20, 'Full-grain leather, 8 card slots.' );
dbsl_simple( 'Canvas Tote Bag', 'TOTE-001', '18.00', $accessories, 30, 'Heavy cotton canvas.' );

// ---- global attributes + variable product
function dbsl_attr( $label, $slug, $terms ) {
	$id = wc_attribute_taxonomy_id_by_name( $slug );
	if ( ! $id ) {
		$id = wc_create_attribute( array( 'name' => $label, 'slug' => $slug, 'type' => 'select' ) );
	}
	$tax = wc_attribute_taxonomy_name( $slug );
	register_taxonomy( $tax, array( 'product' ), array() );
	foreach ( $terms as $t ) {
		if ( ! term_exists( $t, $tax ) ) {
			wp_insert_term( $t, $tax );
		}
	}
	return array( $id, $tax );
}
list( $color_id, $color_tax ) = dbsl_attr( 'Color', 'color', array( 'Red', 'Blue' ) );
list( $size_id, $size_tax )   = dbsl_attr( 'Size', 'size', array( 'M', 'L' ) );

$shirt = new WC_Product_Variable();
$shirt->set_name( 'Cotton T-Shirt' );
$shirt->set_sku( 'TSH-001' );
$shirt->set_category_ids( array( $apparel ) );
$shirt->set_description( '100% organic cotton crew-neck.' );
$attrs = array();
foreach ( array( array( $color_id, $color_tax, array( 'Red', 'Blue' ) ), array( $size_id, $size_tax, array( 'M', 'L' ) ) ) as $i => $def ) {
	$a = new WC_Product_Attribute();
	$a->set_id( $def[0] );
	$a->set_name( $def[1] );
	$a->set_options( array_map( function ( $n ) use ( $def ) { return get_term_by( 'name', $n, $def[1] )->term_id; }, $def[2] ) );
	$a->set_position( $i );
	$a->set_visible( true );
	$a->set_variation( true );
	$attrs[] = $a;
}
$shirt->set_attributes( $attrs );
$shirt->set_status( 'publish' );
$shirt_id = $shirt->save();

foreach ( array( 'Red', 'Blue' ) as $c ) {
	foreach ( array( 'M', 'L' ) as $s ) {
		$v = new WC_Product_Variation();
		$v->set_parent_id( $shirt_id );
		$v->set_attributes( array(
			$color_tax => get_term_by( 'name', $c, $color_tax )->slug,
			$size_tax  => get_term_by( 'name', $s, $size_tax )->slug,
		) );
		$v->set_sku( 'TSH-001-' . strtoupper( substr( $c, 0, 1 ) ) . $s );
		$v->set_regular_price( '20.00' );
		$v->set_manage_stock( true );
		$v->set_stock_quantity( 10 );
		$v->set_status( 'publish' );
		$v->save();
	}
}
WC_Product_Variable::sync( $shirt_id );

// ---- registered customer
if ( ! email_exists( 'jane@example.com' ) ) {
	$uid = wc_create_new_customer( 'jane@example.com', 'jane', 'Customer#2026' );
	$customer = new WC_Customer( $uid );
	$customer->set_first_name( 'Jane' );
	$customer->set_last_name( 'Cooper' );
	$customer->set_billing_first_name( 'Jane' );
	$customer->set_billing_last_name( 'Cooper' );
	$customer->set_billing_email( 'jane@example.com' );
	$customer->set_billing_phone( '+1 415 555 0134' );
	$customer->set_billing_address_1( '742 Evergreen Terrace' );
	$customer->set_billing_city( 'Springfield' );
	$customer->set_billing_postcode( '62704' );
	$customer->set_billing_country( 'US' );
	$customer->set_billing_state( 'IL' );
	$customer->save();
}

flush_rewrite_rules();
WP_CLI::success( 'Shop seeded: ' . count( wc_get_products( array( 'limit' => -1 ) ) ) . ' products.' );
