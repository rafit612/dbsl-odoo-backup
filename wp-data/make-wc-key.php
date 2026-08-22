<?php
/**
 * Run with:  wp eval-file wp-data/make-wc-key.php
 *
 * Creates (or reuses) a read_write WooCommerce REST key pair for the Odoo
 * connector and prints:
 *   line 1 = consumer key   (ck_...)
 *   line 2 = consumer secret(cs_...)
 *
 * Mirrors WC_Auth::create_keys() in
 * wp-content/plugins/woocommerce/includes/class-wc-auth.php — the consumer
 * key is stored HMAC-hashed, so the plaintext exists only right here.
 */
global $wpdb;

$user = get_user_by( 'login', 'admin' );
if ( ! $user ) {
    WP_CLI::error( 'WordPress user "admin" not found.' );
}

$description = 'Odoo 19 Connector';
$table       = $wpdb->prefix . 'woocommerce_api_keys';

// One key per description — drop the old row so re-running always yields
// a usable plaintext pair instead of an unrecoverable hash.
$wpdb->delete( $table, array( 'description' => $description ), array( '%s' ) );

$consumer_key    = 'ck_' . wc_rand_hash();
$consumer_secret = 'cs_' . wc_rand_hash();

$ok = $wpdb->insert(
    $table,
    array(
        'user_id'         => $user->ID,
        'description'     => $description,
        'permissions'     => 'read_write',
        'consumer_key'    => wc_api_hash( $consumer_key ),
        'consumer_secret' => $consumer_secret,
        'truncated_key'   => substr( $consumer_key, -7 ),
    ),
    array( '%d', '%s', '%s', '%s', '%s', '%s' )
);

if ( ! $ok ) {
    WP_CLI::error( 'Insert into ' . $table . ' failed: ' . $wpdb->last_error );
}

echo $consumer_key . "\n";
echo $consumer_secret . "\n";
