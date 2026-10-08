# -*- coding: utf-8 -*-
from . import models
from . import controllers


def post_init_hook(env):
    env['kormi.config']._chat_ensure_ice()
