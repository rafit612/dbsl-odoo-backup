<?php
/**
 * Plugin Name:       DBSL Odoo Connector
 * Description:       Companion for the Wordpress Connector DBSL Odoo module: choose how products created by Odoo appear (draft or published), and keep an "odoo-sync" log in WooCommerce of everything Odoo changes on the shop and every webhook the shop sends to Odoo.
 * Version:           1.1.0
 * Author:            Dot BD Solutions Limited
 * Author URI:        https://dotbdsolutions.com
 * Requires Plugins:  woocommerce
 * Requires PHP:      7.4
 * License:           LGPL-3.0-or-later
 * Text Domain:       dbsl-odoo-connector
 *
 * Odoo marks every request it makes with the header "X-DBSL-Source: odoo", and
 * a product it creates automatically (not through Export to Shop) with
 * "X-DBSL-Auto: 1". Nothing else is needed from the shop: Odoo uses the normal
 * WooCommerce REST API keys.
 */

defined( 'ABSPATH' ) || exit;

final class DBSL_Odoo_Connector {

	const LOG_SOURCE     = 'odoo-sync';
	const OPTION_STATUS  = 'dbsl_odoo_new_product_status';
	const OPTION_LOGGING = 'dbsl_odoo_logging';
	const OPTION_UPSELLS = 'dbsl_odoo_block_upsells';

	public static function init() {
		add_filter( 'woocommerce_get_sections_products', array( __CLASS__, 'settings_section' ) );
		add_filter( 'woocommerce_get_settings_products', array( __CLASS__, 'settings' ), 10, 2 );

		// Status of products Odoo creates automatically.
		add_filter( 'woocommerce_rest_pre_insert_product_object', array( __CLASS__, 'apply_status' ), 10, 3 );

		// Log: everything Odoo writes through the REST API, and every error.
		add_filter( 'rest_post_dispatch', array( __CLASS__, 'log_rest' ), 10, 3 );
		// Log: every webhook delivery to Odoo, success or failure.
		add_action( 'woocommerce_webhook_delivery', array( __CLASS__, 'log_webhook' ), 10, 5 );

		add_filter( 'plugin_action_links_' . plugin_basename( __FILE__ ), array( __CLASS__, 'action_links' ) );

		// Upsells set in Odoo: block themes' product page has no upsells section.
		add_filter( 'render_block_woocommerce/product-details', array( __CLASS__, 'block_upsells' ), 10, 2 );
	}

	/**
	 * "You may also like…" after the product details, on a block theme whose
	 * single-product template has no upsells section of its own. Classic
	 * themes already show them (woocommerce_after_single_product_summary).
	 */
	public static function block_upsells( $content, $block ) {
		static $done = false;
		if ( $done || 'yes' !== get_option( self::OPTION_UPSELLS, 'yes' ) || ! wp_is_block_theme() || ! is_product() ) {
			return $content;
		}
		$done    = true;
		$product = wc_get_product( get_queried_object_id() );
		if ( ! $product || ! $product->get_upsell_ids() ) {
			return $content;
		}
		ob_start();
		woocommerce_upsell_display( 4, 4 );
		$upsells = ob_get_clean();
		return $content . ( $upsells ? '<div class="dbsl-upsells alignwide">' . $upsells . '</div>' : '' );
	}

	// ------------------------------------------------------------ settings --
	public static function settings_section( $sections ) {
		$sections['dbsl_odoo'] = __( 'Odoo', 'dbsl-odoo-connector' );
		return $sections;
	}

	public static function settings( $settings, $current_section ) {
		if ( 'dbsl_odoo' !== $current_section ) {
			return $settings;
		}
		$logs = admin_url( 'admin.php?page=wc-status&tab=logs&source=' . self::LOG_SOURCE );
		return array(
			array(
				'title' => __( 'Odoo connector', 'dbsl-odoo-connector' ),
				'type'  => 'title',
				'desc'  => sprintf(
					/* translators: %s: link to the log */
					__( 'Products, stock, prices, categories, attributes and coupons are kept in step with Odoo. Every change Odoo makes here, and every update this shop sends to Odoo, is written to the <a href="%s">odoo-sync log</a>.', 'dbsl-odoo-connector' ),
					esc_url( $logs )
				),
				'id'    => 'dbsl_odoo_options',
			),
			array(
				'title'    => __( 'New products from Odoo', 'dbsl-odoo-connector' ),
				'desc'     => __( 'How a product created in Odoo arrives here when Odoo sends it automatically. A product exported by hand keeps the choice made in Odoo.', 'dbsl-odoo-connector' ),
				'id'       => self::OPTION_STATUS,
				'type'     => 'select',
				'default'  => 'draft',
				'options'  => array(
					'draft'   => __( 'Draft — review before it goes on sale', 'dbsl-odoo-connector' ),
					'publish' => __( 'Published — on sale immediately', 'dbsl-odoo-connector' ),
				),
				'desc_tip' => true,
			),
			array(
				'title'   => __( 'Sync log', 'dbsl-odoo-connector' ),
				'desc'    => __( 'Keep the odoo-sync log', 'dbsl-odoo-connector' ),
				'id'      => self::OPTION_LOGGING,
				'type'    => 'checkbox',
				'default' => 'yes',
			),
			array(
				'title'   => __( 'Upsells', 'dbsl-odoo-connector' ),
				'desc'    => __( 'Show the upsells set in Odoo on the product page of a block theme ("You may also like…"). Cross-sells show in the cart.', 'dbsl-odoo-connector' ),
				'id'      => self::OPTION_UPSELLS,
				'type'    => 'checkbox',
				'default' => 'yes',
			),
			array( 'type' => 'sectionend', 'id' => 'dbsl_odoo_options' ),
		);
	}

	public static function action_links( $links ) {
		array_unshift( $links, '<a href="' . esc_url( admin_url( 'admin.php?page=wc-settings&tab=products&section=dbsl_odoo' ) ) . '">' . esc_html__( 'Settings', 'dbsl-odoo-connector' ) . '</a>' );
		return $links;
	}

	// ------------------------------------------------------------- helpers --
	private static function header( $name ) {
		$key = 'HTTP_' . strtoupper( str_replace( '-', '_', $name ) );
		return isset( $_SERVER[ $key ] ) ? sanitize_text_field( wp_unslash( $_SERVER[ $key ] ) ) : '';
	}

	private static function from_odoo() {
		return 'odoo' === self::header( 'X-DBSL-Source' );
	}

	private static function log( $level, $message, $context = array() ) {
		if ( 'no' === get_option( self::OPTION_LOGGING, 'yes' ) || ! function_exists( 'wc_get_logger' ) ) {
			return;
		}
		wc_get_logger()->log( $level, $message, array_merge( array( 'source' => self::LOG_SOURCE ), $context ) );
	}

	// -------------------------------------------------------------- status --
	public static function apply_status( $product, $request, $creating ) {
		if ( $creating && self::from_odoo() && '1' === self::header( 'X-DBSL-Auto' ) ) {
			$product->set_status( 'publish' === get_option( self::OPTION_STATUS, 'draft' ) ? 'publish' : 'draft' );
		}
		return $product;
	}

	// ----------------------------------------------------------------- log --
	/** One line per write Odoo makes (and per failed request of any kind). */
	public static function log_rest( $response, $server, $request ) {
		$route  = $request->get_route();
		if ( 0 !== strpos( $route, '/wc/' ) ) {
			return $response;
		}
		$method = $request->get_method();
		$status = $response instanceof WP_HTTP_Response ? $response->get_status() : 200;
		$odoo   = self::from_odoo();
		if ( ! $odoo && $status < 400 ) {
			return $response;
		}
		if ( $odoo && 'GET' === $method && $status < 400 ) {
			return $response;      // Odoo reading is not worth a log line.
		}
		$data    = $response instanceof WP_HTTP_Response ? $response->get_data() : array();
		$summary = self::summarise( $method, $route, $request, $data );
		$who     = $odoo ? 'Odoo' : 'API client';
		if ( $status >= 400 ) {
			$error = is_array( $data ) && isset( $data['message'] ) ? $data['message'] : '';
			self::log( 'error', sprintf( '%s %s %s failed (HTTP %d): %s', $who, $method, $route, $status, $error ) );
		} else {
			self::log( 'info', sprintf( '%s: %s', $who, $summary ) );
		}
		return $response;
	}

	private static function summarise( $method, $route, $request, $data ) {
		$verb = array( 'POST' => 'created', 'PUT' => 'updated', 'PATCH' => 'updated', 'DELETE' => 'deleted' );
		$verb = isset( $verb[ $method ] ) ? $verb[ $method ] : $method;
		$name = is_array( $data ) && isset( $data['name'] ) ? ' "' . $data['name'] . '"' : '';
		$id   = is_array( $data ) && isset( $data['id'] ) ? ' #' . $data['id'] : '';
		if ( preg_match( '#/products/batch$#', $route ) || preg_match( '#/variations/batch$#', $route ) ) {
			$count = 0;
			foreach ( array( 'create', 'update', 'delete' ) as $k ) {
				$count += is_array( $request[ $k ] ) ? count( $request[ $k ] ) : 0;
			}
			$stock = is_array( $request['update'] ) && isset( $request['update'][0]['stock_quantity'] ) ? ' (stock)' : '';
			return sprintf( 'batch %s, %d item(s)%s', $route, $count, $stock );
		}
		if ( preg_match( '#/orders/(\d+)/notes$#', $route, $m ) ) {
			return sprintf( 'note on order #%d: %s', $m[1], (string) $request['note'] );
		}
		if ( preg_match( '#/orders/(\d+)/refunds$#', $route, $m ) ) {
			return sprintf( 'refund recorded on order #%d: %s', $m[1], (string) $request['amount'] );
		}
		$extra = array();
		foreach ( array( 'status', 'regular_price', 'stock_quantity', 'code', 'amount' ) as $k ) {
			if ( isset( $request[ $k ] ) && '' !== $request[ $k ] ) {
				$extra[] = $k . '=' . ( is_scalar( $request[ $k ] ) ? $request[ $k ] : wp_json_encode( $request[ $k ] ) );
			}
		}
		if ( ! empty( $request['images'] ) ) {
			$extra[] = 'image';
		}
		return trim( sprintf( '%s %s%s%s %s', $verb, $route, $id, $name, $extra ? '(' . implode( ', ', $extra ) . ')' : '' ) );
	}

	/** Every update the shop sends to Odoo. A failure is not lost: Odoo's
	 *  scheduled sync picks the change up when it is reachable again. */
	public static function log_webhook( $http_args, $response, $duration, $arg, $webhook_id ) {
		$webhook = wc_get_webhook( $webhook_id );
		if ( ! $webhook || false === strpos( $webhook->get_delivery_url(), '/dotbd_ecommerce/' ) ) {
			return;
		}
		$topic = $webhook->get_topic();
		if ( is_wp_error( $response ) ) {
			self::log( 'warning', sprintf( 'Sent %s #%s to Odoo: FAILED (%s). Odoo is offline or unreachable; its scheduled sync will pick this up when it is back.', $topic, $arg, $response->get_error_message() ) );
			return;
		}
		$code = (int) wp_remote_retrieve_response_code( $response );
		if ( $code >= 200 && $code < 300 ) {
			self::log( 'info', sprintf( 'Sent %s #%s to Odoo: OK (%.2fs).', $topic, $arg, $duration ) );
		} else {
			self::log( 'warning', sprintf( 'Sent %s #%s to Odoo: HTTP %d. Odoo will catch up through its scheduled sync.', $topic, $arg, $code ) );
		}
	}
}

add_action( 'plugins_loaded', array( 'DBSL_Odoo_Connector', 'init' ) );
