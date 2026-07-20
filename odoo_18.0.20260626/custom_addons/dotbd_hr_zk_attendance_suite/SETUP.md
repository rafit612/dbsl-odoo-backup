# ZKteco HR Attendance Suite — Setup Guide

## 1. Installation

1. Copy the `dotbd_hr_zk_attendance_suite` folder to your Odoo addons path.
2. Restart Odoo and update the app list.
3. Install the module from **Apps**.

## 2. PyZK Connection (Direct TCP/IP)

1. Go to **Attendance → Biometric Device → New**.
2. Enter the device **IP address** and **port** (default: `4370`).
3. Set **Connection Mode** to `PyZK (Direct)`.
4. Click **Test Connection**.

## 3. ADMS Cloud Push Protocol

Use this mode when the device connects to Odoo over the internet (no direct network access required).

### 3.1 Configure the Device

On the ZKteco device:
- Go to **Menu → Communication → Cloud Server Settings**
- Set **Server Address** to your Odoo domain (e.g. `admin.dotbdsolutions.com`)
- Set **Server Port** to `80` (or `443` if using HTTPS)
- Set **Protocol** to `ADMS`
- Enable **Push Mode**

### 3.2 Configure Odoo

1. Go to **Attendance → Biometric Device → New**.
2. Set **Connection Mode** to `ADMS (Cloud Push)`.
3. Enter the device **Serial Number** (printed on device label, e.g. `BAY5234201363`).
4. Set **Custom Timezone** to the timezone the device clock is set to (e.g. `Asia/Dhaka`).
5. Save. The device will connect automatically within a few seconds.

### 3.3 Nginx Configuration (Recommended)

If your Odoo server runs behind an **nginx reverse proxy**, add a dedicated location block
for the ADMS endpoints. This is important to prevent nginx from sending an HTTP `Date` header
that some ZKteco firmware versions use to sync the device clock.

Add the following block to your nginx site config **before** the `location /` block:

```nginx
location /iclock/ {
    proxy_pass http://127.0.0.1:8069;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_redirect off;

    # Suppress Date header — some ZKteco firmware uses it to sync device clock
    proxy_hide_header Date;
    more_clear_headers Date;
}
```

The `more_clear_headers` directive requires the headers-more nginx module:

```bash
sudo apt install libnginx-mod-http-headers-more-filter
sudo nginx -t && sudo systemctl reload nginx
```

### 3.4 Timezone Handling

The module operates in **receive-only** mode by default:
- Odoo never sends `ServerLocalTime` or `TimeZone` to the device.
- The device clock is never modified by Odoo.
- All attendance timestamps are converted using the **Custom Timezone** field on the device record.

Example: Device clock is set to `Asia/Shanghai` (UTC+8). Employee punches at `17:00` on the device.
Set **Custom Timezone** to `Asia/Shanghai` → Odoo stores the attendance as `17:00 UTC+8` = `11:00 UTC`.

## 4. Attendance Download Wizard

Go to **Attendance → Biometric Device → Download Attendance** to manually pull attendance records from a PyZK-connected device for a selected date range.

## 5. Requirements

- Odoo 18.0 Community or Enterprise
- Python packages: `pyzk`, `xlsxwriter`
- nginx (optional, for ADMS behind reverse proxy): `libnginx-mod-http-headers-more-filter`

## 6. Support

- Email: info@dotbdsolutions.com
- Website: https://dotbdsolutions.com
