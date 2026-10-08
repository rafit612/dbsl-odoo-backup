## Module <hr_zk_attendance>

#### 10.09.2026
#### Version 19.0.8.13.0
##### ADD

- **New Connection Mode: BioTime Server (Pull)**. For clients who already run
  a ZKTeco BioTime server and want Odoo to pull from it instead of switching
  devices to push via ADMS. Odoo authenticates against BioTime's
  `/jwt-api-token-auth/` endpoint and polls `/iclock/api/transactions/` for a
  device's mapped terminal serial on a 15-minute cron (`_cron_fetch_biotime`)
  — far tighter than Odoo Enterprise's own equivalent module
  (`hr_attendance_zkteco`), which polls every 12h and requires a manual
  "Process" click before punches become attendance records. Punches pulled
  from BioTime are converted to pyzk-shaped stand-ins and run through the
  exact same `_process_attendance_from_list()` pipeline Direct-mode uses, so
  employee matching, duplicate handling and hr.attendance pairing behave
  identically across Direct/ADMS/BioTime.
- **Hybrid + BioTime**: a new "Also Pull From BioTime" toggle lets a device in
  Hybrid mode (ADMS push + PyZK control) also be polled via BioTime at the
  same time, for sites where the same physical device already reports to an
  existing BioTime server.
- New fields on `biometric.device.details`: `biotime_server_url`,
  `biotime_email`, `biotime_password`, `biotime_company`,
  `biotime_terminal_sn`, `biotime_fetch_days`, `biotime_last_sync`,
  `biotime_last_error`, `hybrid_enable_biotime`. New buttons: Test Connection,
  Fetch Now.

## Module <hr_zk_attendance>

#### 22.08.2026
#### Version 19.0.8.12.0
##### ADD / FIX

- **Create/Sync User on Device**: a new button on the employee form queues
  the ADMS command to create or update just that one employee's PIN and
  name on their ZKTeco device(s), instead of only being able to push the
  entire company roster at once from the device form's "Sync Users" button.
- **Retry**: a command the device explicitly rejected (a non-zero Return
  code on /iclock/devicecmd) previously had no way to be retried — the
  automatic sweeper only re-queues commands that timed out waiting for
  acknowledgement, a different failure mode. A new Retry button (list and
  form) gives a rejected command a fresh dispatch attempt budget.
- **Fixed**: "Sync Users" on the device form (and the new per-employee
  button) now only queues commands for employees in that device's own
  company. Previously it queued a sync command for every employee in the
  database with any Device User ID set, regardless of company.

## Module <hr_zk_attendance>

#### 21.08.2026
#### Version 19.0.8.11.16
##### FIX

- **Device timezone detection no longer drifts with DST.** The offset a device
  reports is a fixed number of hours and carries no daylight-saving rule, but
  it was being mapped onto DST-observing city zones (UTC-6 became
  America/Chicago, which is UTC-6 in January and UTC-5 in July). Any site whose
  detected offset landed on such a zone had its punches read an hour out for
  half the year. The map now uses fixed Etc/GMT zones; the half-hour zones that
  have no Etc/GMT equivalent were checked and none of them observes DST.
- **Copy Users Between Devices works on a pyzk2 install.** The wizard imported
  only `pyzk`, with no fallback to the maintained `pyzk2` fork that
  requirements.txt actually asks for — so on a normal install the device layer
  worked while the transfer wizard silently disabled itself and logged "pyzk
  library not installed". It now accepts either, and says so accurately when
  neither is present.

#### 26.03.2025
#### Version 18.0.1.0.0
##### ADD

- Initial commit for Biometric Device Integration
