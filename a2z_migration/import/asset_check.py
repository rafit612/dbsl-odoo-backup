# Force the backend bundle to compile. A libsass error in any .scss in the
# bundle breaks the WHOLE stylesheet, and it fails at request time, not at
# module-upgrade time — which is how a bad `min()` took this project's UI down
# once already. Compiling it here surfaces that now.
from odoo.addons.base.models.assetsbundle import AssetsBundle
try:
    bundles = env['ir.qweb']._get_asset_bundle('web.assets_backend', assets_params={})
    css = bundles.css()
    print('bundle compiled OK')
    print('css attachments: %s' % len(css))
    for att in css:
        print('   %s  %s bytes' % (att.name, att.file_size))
except Exception as exc:
    import traceback; traceback.print_exc()
    print('BUNDLE FAILED: %s' % exc)
