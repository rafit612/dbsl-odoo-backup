## Module <hr_zk_attendance>

#### 21.08.2026
#### Version 18.0.5.11.16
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
