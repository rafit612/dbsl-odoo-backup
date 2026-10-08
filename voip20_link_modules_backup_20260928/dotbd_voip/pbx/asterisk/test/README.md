# Local Asterisk for the live test (no root needed)

`tests/test_live_pbx.py` and `tests/selenium_walkthrough.py` were run against
this configuration: Asterisk 22 LTS from the Ubuntu 26.04 packages, unpacked
without installing, listening on 127.0.0.1 only.

```bash
T=$HOME/asterisk-test            # any folder
mkdir -p $T/debs $T/etc $T/run $T/log $T/lib $T/spool $T/keys && cd $T/debs
apt-get download asterisk asterisk-modules asterisk-core-sounds-en asterisk-core-sounds-en-gsm \
    libgmime-3.0-0t64 libiksemel3 libjack-jackd2-0 libjwt2 liblua5.1-0 libopusenc0 \
    libopusfile0 libradcli4 libresample1 libsybdb5 libunbound8
for d in *.deb; do dpkg -x "$d" $T/root; done
for f in /path/to/dotbd_voip/pbx/asterisk/test/*.conf; do sed "s#@TESTDIR@#$T#g" $f > $T/etc/$(basename $f); done
sed -i "s#@ROOT@#$T/root#g" $T/etc/asterisk.conf
cat > $T/run.sh <<EOS            # used by extension 700 to call back
#!/bin/bash
export LD_LIBRARY_PATH=$T/root/usr/lib/x86_64-linux-gnu
exec $T/root/usr/sbin/asterisk -C $T/etc/asterisk.conf "\$@"
EOS
chmod +x $T/run.sh && $T/run.sh -F
```

Test numbers: 600 / 601 answer and echo (the Echo test hangs up on "#"),
700 hangs up and calls extension 1001 back 2 s later, *45 / *46 join and
leave the "support" queue. Extension 1001, password test-1001, WebRTC over
ws://127.0.0.1:8088/ws. Then:

```bash
DOTBD_VOIP_LIVE_WS=ws://127.0.0.1:8088/ws \
DOTBD_VOIP_LIVE_CLI="env LD_LIBRARY_PATH=$T/root/usr/lib/x86_64-linux-gnu $T/root/usr/sbin/asterisk -C $T/etc/asterisk.conf" \
odoo -d <db> --test-tags=/dotbd_voip:TestLivePbx --stop-after-init
```
