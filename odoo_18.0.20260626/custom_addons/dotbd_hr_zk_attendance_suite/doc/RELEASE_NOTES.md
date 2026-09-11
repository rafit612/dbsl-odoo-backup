## Module <hr_zk_attendance>

#### 10.09.2026
#### Version 18.0.5.12.0
##### ADD

- **New Connection Mode: BioTime Server (Pull)**, ported from the 19.0 branch.
  Odoo authenticates against a client's existing ZKTeco BioTime server
  (`/jwt-api-token-auth/`) and polls `/iclock/api/transactions/` for a
  device's mapped terminal serial on a 15-minute cron. Punches are converted
  to pyzk-shaped stand-ins and run through the existing
  `_process_attendance_from_list()` pipeline, so employee matching,
  duplicates and hr.attendance pairing behave identically across
  Direct/ADMS/BioTime.
- **Hybrid + BioTime**: new "Also Pull From BioTime" toggle lets a Hybrid
  device also be polled via BioTime at the same time.
- New fields on `biometric.device.details`: `biotime_server_url`,
  `biotime_email`, `biotime_password`, `biotime_company`,
  `biotime_terminal_sn`, `biotime_fetch_days`, `biotime_last_sync`,
  `biotime_last_error`, `hybrid_enable_biotime`. New buttons: Test Connection,
  Fetch Now.

## Module <hr_zk_attendance>

#### 26.03.2025
#### Version 18.0.1.0.0
##### ADD

- Initial commit for Biometric Device Integration
