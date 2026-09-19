# Local WordPress + WooCommerce (dev shop for the Odoo 19 connector)

A self-contained WooCommerce store that runs next to the Odoo instances in this
workspace, so the connector module can be developed against a real shop instead
of a staging site.

Built the same way as the PostgreSQL setup here: **its own data directory, its
own port, started and stopped by scripts, no sudo at runtime.**

## Layout

| Path | What it is | In git? |
|---|---|---|
| `wordpress/` | WordPress core + `wp-content` (the web root) | no — re-downloadable |
| `wp-data/mysql/` | MariaDB data directory for this shop only | no |
| `wp-data/bin/` | `wp-cli.phar` + downloaded archives | no |
| `wp-data/logs/` | mysqld + PHP server logs | no |
| `wp-data/router.php` | routes `php -S` requests like Apache would | yes |
| `wp-data/make-wc-key.php` | issues the WooCommerce REST key for Odoo | yes |
| `wp-env.sh` | shared settings (ports, paths, credentials) | yes |
| `wp-bootstrap.sh` | one-time setup | yes |
| `wp-start.sh` / `wp-stop.sh` / `wp-status.sh` | daily use | yes |
| `shopify/` | Shopify notes + offline Admin-API mock | yes |

## Ports

| Service | Port | Why |
|---|---|---|
| WordPress | 8090 | 80 is already taken by nginx on this machine |
| MariaDB (this shop) | 3307 | leaves 3306 free for any system MySQL |
| PostgreSQL (Odoo) | 5432 | unchanged |
| Odoo | 8069 | unchanged |
| Shopify mock | 8095 | only while you run it by hand |

## First run

```bash
./wp-bootstrap.sh
```

It will:

1. `apt install` PHP 8.5 + MariaDB — **the only step that asks for sudo**, and
   it disables the system-wide `mariadb` service, because this stack runs its
   own `mariadbd` out of `wp-data/mysql`;
2. download WordPress, WooCommerce and wp-cli if they are not there yet;
3. initialise the MariaDB data directory and create `wordpress` / `wordpress`;
4. install WordPress, activate WooCommerce, set store defaults (BDT, Dhaka) and
   skip the onboarding wizard;
5. create three demo products, so the first import has something to move;
6. generate a **read_write WooCommerce REST key pair** plus a WordPress
   application password and write them to
   `wp-data/woocommerce-api-keys.txt` (chmod 600, git-ignored).

## Daily use

```bash
./wp-start.sh     # MariaDB + WordPress
./wp-status.sh    # what is up, plus the REST keys
./wp-stop.sh      # stops both

./run-odoo.sh 5   # starts PostgreSQL, WordPress AND Odoo 19 CE
./run-odoo.sh 5 --no-wp   # ...without the shop
```

`run-odoo.sh` starts the shop only if it has been bootstrapped, and stops it
again on Ctrl+C **only when it was the one that started it** — a shop you
started yourself with `wp-start.sh` keeps running.

| Where | URL | Login |
|---|---|---|
| Storefront | http://localhost:8090 | — |
| Admin | http://localhost:8090/wp-admin | `admin` / `admin` |
| WooCommerce REST | http://localhost:8090/wp-json/wc/v3/ | ck/cs from the keys file |

## Wiring it to Odoo 19

Module: `odoo_19.0.20260626/custom_addons/dotbd_ecommerce_connector`
(see its `doc/README.md`).

```
Odoo → Apps → update list → install "DotBD E-commerce Connector"
Odoo → E-commerce → Shops → New
      Platform  WooCommerce
      Shop URL  http://localhost:8090
      Key/Secret from wp-data/woocommerce-api-keys.txt
      Test Connection → Import Products
```

## Notes and limits

* The web server is PHP's built-in one (`php -S`) with
  `PHP_CLI_SERVER_WORKERS=8`. That is fine for development — Odoo calling the
  shop while the shop renders a page needs more than one worker — but it is not
  a production server. There is no nginx/Apache vhost to maintain.
* The shop is plain HTTP on localhost, so the connector signs every call with
  OAuth 1.0a (HMAC-SHA256): WooCommerce only accepts a plain key/secret over
  HTTPS, and answers 401 "Sorry, you cannot list resources" otherwise. Over
  HTTPS the client switches to HTTP Basic by itself.
* Ubuntu's AppArmor profile confines `mariadbd` to `/var/lib/mysql`, so the
  private datadir needs a one-time override — `./wp-apparmor-fix.sh` (the only
  command in the stack that needs root). Without it `mariadb-install-db` fails
  with Errcode 13 even though the files are yours.
* PHP extensions in use: mysqli, curl, gd, mbstring, xml, zip, intl, bcmath —
  all present. `php -S` loads extensions at start, so after installing one,
  restart the shop (`./wp-stop.sh && ./wp-start.sh`) before WooCommerce sees it.
* `./wp-bootstrap.sh --reset` destroys the shop database and starts over.
  `./wp-bootstrap.sh --keys` only re-issues the API credentials.
* Shopify cannot be installed locally. Use a free Shopify development store, or
  `python3 shopify/mock_server.py` for offline work — see `shopify/README.md`.
