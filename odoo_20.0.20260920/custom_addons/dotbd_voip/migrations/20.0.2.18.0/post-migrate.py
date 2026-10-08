# -*- coding: utf-8 -*-


def migrate(cr, version):
    """Stop offering G.729 on trunks that still have the old default codec list.

    Asterisk ships no G.729 encoder. A call that negotiated it (common between
    IP numbers) could play pre-encoded music but not the AI voice.
    """
    cr.execute("""
        UPDATE dotbd_voip_provider
           SET trunk_codecs = 'alaw,ulaw'
         WHERE replace(coalesce(trunk_codecs, ''), ' ', '') = 'alaw,ulaw,g729'
    """)
