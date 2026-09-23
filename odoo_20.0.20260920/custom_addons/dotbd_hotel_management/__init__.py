# -*- coding: utf-8 -*-
from . import models
from . import wizard
from . import controllers


def post_init_hook(env):
    """Runs once, right after a fresh install finishes loading -- including
    demo data, if ``--with-demo`` was in play. See
    hotel.property._ensure_bootstrap_property for why that ordering matters.
    """
    env['hotel.property']._ensure_bootstrap_property()
