# Free PBX for the Odoo softphone (Asterisk)

The browser softphone speaks SIP over secure WebSocket (WebRTC). Carriers
such as the one the GXP1620 is registered to (`202.40.176.2`) do not offer
that, so a PBX sits in the middle:

```
Odoo softphone (browser) --wss--> Asterisk --udp--> carrier 202.40.176.2
GXP1620 desk phone -------udp----> Asterisk
```

Asterisk is free and open source (GPL). Use a current LTS release (22 LTS at
the time of writing) on any small Linux machine or VM on the office LAN.

## Install (Ubuntu / Debian)

```bash
sudo apt install asterisk ffmpeg   # or build the current LTS from asterisk.org
sudo cp http.conf rtp.conf pjsip.conf extensions.conf queues.conf /etc/asterisk/
sudo nano /etc/asterisk/pjsip.conf # replace every CHANGE_ME_ password
# Certificate for wss:// (use the PBX host name):
sudo mkdir -p /etc/asterisk/keys
sudo certbot certonly --standalone -d pbx.example.com
sudo ln -s /etc/letsencrypt/live/pbx.example.com/fullchain.pem /etc/asterisk/keys/asterisk.crt
sudo ln -s /etc/letsencrypt/live/pbx.example.com/privkey.pem   /etc/asterisk/keys/asterisk.key
sudo systemctl restart asterisk
sudo asterisk -rx "pjsip show registrations"   # carrier must say Registered
```

Open UDP 5060, TCP 8089 and UDP 10000-20000 on the PBX firewall.

The managed Odoo configuration fetcher downloads and converts uploaded WAVs
to mono 8 kHz PCM before Asterisk playback. Install `ffmpeg` on the PBX (or
`sox` as an alternative); without one, uploaded greetings and generated voice
audio may fail to play.

## Odoo

1. Phone > Configuration > PBX Providers: mode **Production**,
   WebSocket URL `wss://pbx.example.com:8089/ws`, SIP Domain `pbx.example.com`.
2. Each user, Preferences > VoIP: Make Calls With **Softphone**, SIP
   Extension `1001`, SIP Password as in `pjsip.conf`.
3. Odoo itself must be opened over **https**, or the browser blocks the
   microphone.

## Desk phone

Move the GXP1620's Account 1 from the carrier to Asterisk: SIP Server =
Asterisk IP, SIP User ID and Authenticate ID `1002`, password as in
`pjsip.conf`. Click-to-dial and the Action URLs from the desk phone record in
Odoo keep working unchanged.
