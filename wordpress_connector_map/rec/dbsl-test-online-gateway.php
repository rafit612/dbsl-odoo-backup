<?php
/**
 * Plugin Name: DBSL Test Online Gateway (local testing only)
 * Description: Stands in for a real online gateway (card, bKash, Stripe…) on the
 *              local shop: checkout completes the payment immediately, exactly the
 *              way a real gateway's callback does (payment_complete() → status
 *              "processing", a transaction id, date_paid). Never install on a real shop.
 *
 * Lives in wp-content/mu-plugins; source kept in wordpress_connector_map/rec/.
 */
add_action( 'plugins_loaded', function () {
	if ( ! class_exists( 'WC_Payment_Gateway' ) ) {
		return;
	}

	class DBSL_Test_Online_Gateway extends WC_Payment_Gateway {
		public function __construct() {
			$this->id                 = 'dbsl_online';
			$this->method_title       = 'Online payment (test)';
			$this->method_description = 'Local stand-in for a real online gateway. Marks the order paid at checkout.';
			$this->has_fields         = false;
			$this->title              = 'Online payment (card / mobile wallet)';
			$this->description        = 'Pay now online. (Test gateway: the payment is approved instantly.)';
			$this->enabled            = 'yes';
			$this->supports           = array( 'products' );
		}

		public function process_payment( $order_id ) {
			$order = wc_get_order( $order_id );
			$order->payment_complete( 'TEST-' . strtoupper( wp_generate_password( 10, false ) ) );
			$order->add_order_note( 'Paid online (test gateway).' );
			WC()->cart->empty_cart();
			return array( 'result' => 'success', 'redirect' => $this->get_return_url( $order ) );
		}
	}

	add_filter( 'woocommerce_payment_gateways', function ( $gateways ) {
		$gateways[] = 'DBSL_Test_Online_Gateway';
		return $gateways;
	} );
} );
