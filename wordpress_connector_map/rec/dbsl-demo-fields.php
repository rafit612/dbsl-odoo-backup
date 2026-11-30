<?php
/**
 * Plugin Name: DBSL demo fields (local testing only)
 * Description: Stands in for the many plugins that keep data in WooCommerce
 *              meta: a "Gift message" checkout field saved as order meta
 *              `_gift_message`, a product GTIN kept in product meta `_gtin` and
 *              shown on the product page, a "Wholesale customer" role, a
 *              "VAT / Tax ID" checkout field (order meta `_billing_vat`, as EU
 *              VAT plugins store it), the optional Company field, and a
 *              "Shipment tracking" box on the order screen that stores
 *              `_wc_shipment_tracking_items` the way the WooCommerce Shipment
 *              Tracking plugin does.
 */
add_action( 'init', function () {
	if ( ! get_role( 'wholesale_customer' ) ) {
		add_role( 'wholesale_customer', 'Wholesale customer', array( 'read' => true ) );
	}
} );
add_filter( 'woocommerce_checkout_fields', function ( $fields ) {
	$fields['order']['gift_message'] = array(
		'type' => 'text', 'label' => 'Gift message', 'required' => false, 'priority' => 5,
		'placeholder' => 'Printed on the gift card',
	);
	return $fields;
} );
add_action( 'woocommerce_checkout_create_order', function ( $order, $data ) {
	if ( ! empty( $data['gift_message'] ) ) {
		$order->update_meta_data( '_gift_message', sanitize_text_field( $data['gift_message'] ) );
	}
}, 10, 2 );
add_action( 'woocommerce_product_meta_start', function () {
	global $product;
	$gtin = $product ? $product->get_meta( '_gtin' ) : '';
	if ( $gtin ) {
		echo '<span class="dbsl-gtin">GTIN: <strong>' . esc_html( $gtin ) . '</strong></span><br>';
	}
} );
// This test machine has no mail server: treat e-mails as sent, so order
// notes don't fill with "Email failed to send" (local testing only).
add_filter( 'pre_wp_mail', '__return_true' );

// Company name at checkout (WooCommerce hides it by default).
add_filter( 'option_woocommerce_checkout_company_field', function () { return 'optional'; } );
add_filter( 'woocommerce_checkout_fields', function ( $fields ) {
	$fields['billing']['billing_vat'] = array(
		'type' => 'text', 'label' => 'VAT / Tax ID', 'required' => false, 'priority' => 35,
		'class' => array( 'form-row-wide' ),
	);
	return $fields;
}, 20 );
add_action( 'woocommerce_checkout_create_order', function ( $order, $data ) {
	if ( ! empty( $data['billing_vat'] ) ) {
		$order->update_meta_data( '_billing_vat', sanitize_text_field( $data['billing_vat'] ) );
	}
}, 10, 2 );
// Shipment tracking box on the order screen (HPOS and legacy).
add_action( 'add_meta_boxes', function () {
	$screen = function_exists( 'wc_get_page_screen_id' ) ? wc_get_page_screen_id( 'shop-order' ) : 'shop_order';
	add_meta_box( 'dbsl-tracking', 'Shipment tracking', function ( $post_or_order ) {
		$order = $post_or_order instanceof WC_Order ? $post_or_order : wc_get_order( $post_or_order->ID );
		$items = $order ? $order->get_meta( '_wc_shipment_tracking_items' ) : array();
		$item  = is_array( $items ) && $items ? end( $items ) : array();
		echo '<p><label>Provider<br><input type="text" name="dbsl_tracking_provider" style="width:100%" value="' . esc_attr( $item['tracking_provider'] ?? '' ) . '"></label></p>';
		echo '<p><label>Tracking number<br><input type="text" name="dbsl_tracking_number" style="width:100%" value="' . esc_attr( $item['tracking_number'] ?? '' ) . '"></label></p>';
	}, $screen, 'side', 'high' );
} );
add_action( 'woocommerce_process_shop_order_meta', function ( $order_id ) {
	if ( ! isset( $_POST['dbsl_tracking_number'] ) ) {
		return;
	}
	$number = sanitize_text_field( wp_unslash( $_POST['dbsl_tracking_number'] ) );
	$order  = wc_get_order( $order_id );
	if ( ! $order || '' === $number ) {
		return;
	}
	$order->update_meta_data( '_wc_shipment_tracking_items', array( array(
		'tracking_provider' => sanitize_text_field( wp_unslash( $_POST['dbsl_tracking_provider'] ?? '' ) ),
		'tracking_number'   => $number,
		'date_shipped'      => time(),
		'tracking_id'       => md5( $number ),
	) ) );
	$order->save();
}, 60 );
