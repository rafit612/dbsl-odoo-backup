<?php
/**
 * Router for `php -S` so WordPress behaves like it does under Apache/nginx:
 *  - real files (css/js/images/php) are served straight from the docroot
 *  - directories fall back to their index.php  (e.g. /wp-admin/)
 *  - everything else goes to WordPress' front controller, so pretty
 *    permalinks and the /wp-json/ REST routes work.
 */
$root = rtrim($_SERVER['DOCUMENT_ROOT'], '/');
$path = urldecode(parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH));
$file = $root . $path;

// Directory request -> index.php inside it.
if (is_dir($file)) {
    $index = rtrim($file, '/') . '/index.php';
    if (is_file($index)) {
        $_SERVER['SCRIPT_NAME'] = rtrim($path, '/') . '/index.php';
        require $index;
        return true;
    }
}

// Existing PHP file -> run it.
if (is_file($file) && substr($file, -4) === '.php') {
    $_SERVER['SCRIPT_NAME'] = $path;
    require $file;
    return true;
}

// Existing static asset -> let the built-in server stream it.
if (is_file($file)) {
    return false;
}

// Anything else -> WordPress front controller (permalinks, /wp-json/, ...).
$_SERVER['SCRIPT_NAME'] = '/index.php';
require $root . '/index.php';
