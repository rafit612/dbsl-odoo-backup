# -*- coding: utf-8 -*-
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2024 DOTSPRIME SYSTEM LLP
#    Email : sales@dotsprime.com / dotsprime@gmail.com
########################################################

from struct import pack  # , unpack
import codecs


class Face(object):
    """
    Simple container for an on-device face template (mirrors Finger structure style).
    Not strictly required for ADMS push, but useful if you later pull faces via sockets.
    """
    def __init__(self, uid, fid, valid, template):
        self.size = len(template)         # template only
        self.uid = int(uid)               # numeric on-device UID
        self.fid = int(fid)               # face index
        self.valid = int(valid)           # 1/0
        self.template = template          # bytes
        self.mark = codecs.encode(template[:8], 'hex') + b'...' + codecs.encode(template[-8:], 'hex')

    def repack(self):  # full
        return pack("HHbb%is" % (self.size), self.size + 6, self.uid, self.fid, self.valid, self.template)

    def repack_only(self):  # only template
        return pack("H%is" % (self.size), self.size, self.template)

    @staticmethod
    def json_unpack(json):
        return Face(
            uid=json['uid'],
            fid=json['fid'],
            valid=json['valid'],
            template=codecs.decode(json['template'], 'hex')
        )

    def json_pack(self):  # packs for json
        return {
            "size": self.size,
            "uid": self.uid,
            "fid": self.fid,
            "valid": self.valid,
            "template": codecs.encode(self.template, 'hex').decode('ascii')
        }

    def __eq__(self, other):
        return self.__dict__ == other.__dict__

    def __str__(self):
        return "<Face> [uid:{:>3}, fid:{}, size:{:>4} v:{} t:{}]".format(
            self.uid, self.fid, self.size, self.valid, self.mark
        )

    def __repr__(self):
        return "<Face> [uid:{:>3}, fid:{}, size:{:>4} v:{} t:{}]".format(
            self.uid, self.fid, self.size, self.valid, self.mark
        )
