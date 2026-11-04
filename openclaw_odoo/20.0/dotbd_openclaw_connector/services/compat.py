"""Small helpers that hide differences between the supported Odoo versions."""


def get_param(env, key, default=False):
    """ir.config_parameter read: get_param up to 19, typed get_str from 20."""
    ICP = env['ir.config_parameter'].sudo()
    if hasattr(ICP, 'get_str'):
        return ICP.get_str(key) or default
    return ICP.get_param(key, default)


def set_param(env, key, value):
    ICP = env['ir.config_parameter'].sudo()
    if hasattr(ICP, 'set_str'):
        return ICP.set_str(key, value)
    return ICP.set_param(key, value)


def clear_caches(env):
    """Drop ormcache entries (registry.clear_cache up to 19, transaction cache in 20)."""
    if hasattr(env.registry, 'clear_cache'):
        env.registry.clear_cache()
    else:
        env.transaction.invalidate_ormcache()
