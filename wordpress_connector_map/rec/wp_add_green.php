<?php
// Shop admin adds colour "Green" to the T-shirt plus a Green / M variation.
$tax  = 'pa_color';
$term = term_exists( 'Green', $tax ) ?: wp_insert_term( 'Green', $tax );
$green_id = (int) $term['term_id'];
$shirt_id = wc_get_product_id_by_sku( 'TSH-001' );
wp_set_object_terms( $shirt_id, $green_id, $tax, true );         // product ↔ term relation
$shirt = wc_get_product( $shirt_id );
$attrs = $shirt->get_attributes();
$color = $attrs[ $tax ];
$opts  = array_map( 'intval', $color->get_options() );
if ( ! in_array( $green_id, $opts, true ) ) { $opts[] = $green_id; }
$color->set_options( $opts );
$attrs[ $tax ] = $color;
$shirt->set_attributes( $attrs );
$shirt->save();
if ( ! wc_get_product_id_by_sku( 'TSH-001-GM' ) ) {
	$v = new WC_Product_Variation();
	$v->set_parent_id( $shirt_id );
	$v->set_attributes( array( $tax => 'green', 'pa_size' => 'm' ) );
	$v->set_sku( 'TSH-001-GM' ); $v->set_regular_price( '22.00' );
	$v->set_manage_stock( true ); $v->set_stock_quantity( 5 ); $v->save();
}
WC_Product_Variable::sync( $shirt_id );
wc_get_product( $shirt_id )->save();   // product.updated for the parent
echo "options now: ", implode( ',', wc_get_product( $shirt_id )->get_attribute( 'pa_color' ) ? array( wc_get_product( $shirt_id )->get_attribute( 'pa_color' ) ) : array() ), "\n";
