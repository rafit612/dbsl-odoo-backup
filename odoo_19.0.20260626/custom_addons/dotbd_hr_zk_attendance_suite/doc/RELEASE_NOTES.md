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
