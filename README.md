# ATL Productivity Suite (v2.2.0)

**Engineered by:** Krishna Kumar, Accessible Tech Labs India (ATLI)  
**Copyright:** © 2026 Krishna Kumar (Accessible Tech Labs India)  
**License:** GNU General Public License v2.0  
**Compatibility:** NVDA 2021.1 to 2026.3 (tested on NVDA 2026.3.3 64-bit)

## Screen-Reader-First Productivity Toolkit

The **ATL Productivity Suite** is a privacy-first global plugin for NVDA designed for visually impaired professionals, students, and power users. Version 2.2.0 brings 7 streamlined local utilities plus a built-in **View Shortcuts** viewer under a single Master Menu (`NVDA+Shift+M`), keeping all settings inside NVDA's own user configuration directory so your data persists across add-on updates.

---

## What's New in Version 2.2.0

* **Streamlined Suite:** Removed the Sentinel Security Scanner and About Manager modules, and removed the duplicate Stopwatch shortcut from Alarm Manager (Stopwatch remains cleanly in Master Menu item 2).
* **Built-In View Shortcuts Hub:** Added **View Shortcuts** directly inside the ATL Master Menu (`NVDA+Shift+M`) and mapped to `NVDA+Shift+O`.
* **Centralized Settings & Quick Menu Button:** Added an **Open ATL Master Menu** button and moved all official website, donation/support, community, and email links directly into **NVDA Menu -> Preferences -> Settings -> ATL Productivity Suite**.
* **Updated Official Domain & Fixed Support Link:** Migrated links to [Visit Official Website](https://accessibletechlabsindia.org/), updated the donation URL to [Support Us / Donate (UPI - India only)](https://accessibletechlabsindia.org/support) so it opens the Support Us page directly, and updated helpdesk to [Contact & Support Helpdesk](https://accessibletechlabsindia.org/contact).
* **Clean Package Structure:** Reorganized plugin files under `globalPlugins/atl_productivity_suite/` to remove the NVDA startup import error (`atl_logic`) and follow standard Python module naming.
* **Safe Persistent Settings:** Migrated configuration to `atl_productivity_suite.json` inside NVDA's `userConfigPath` with thread-safe, atomic UTF-8 JSON writes, corrupt-file backup (`.corrupt`), and automatic one-time import of compatible legacy keys.
* **Major Reliability & Safety Fixes:**
  * **Smart Workspace Launcher:** Fixed crash caused by missing `tones` import, improved URL/file/localhost classification (avoiding NVDA working-directory collisions), added failure reporting, removed redundant reload in item saving, and added **View / Remove Items** inside each slot.
  * **Power Manager:** Fixed future `"Once"` tasks being deleted immediately, added midnight warning handling, added **Cancel This Task** and **Cancel Action Now** (`Esc`) dialogs with live per-second countdown text, fixed false `"aborted."` speech on natural execution, improved `Once` vs `Weekly`/`Monthly` conflict checks, added weekday/monthday pickers, defaulted to graceful shutdown/restart (optional force-close checkbox), added `shutdown`/`Sleep` error logging, and switched to 64-bit safe `SetSuspendState(0, 0, 0)`.
  * **Alarm Manager:** Fixed custom MP3 validation crash, preserved non-default ringtones when editing, prevented unstopped `"Once"` alarms from repeating the next day, cleaned up missed `"Once"` alarms, stopped active audio when editing, fixed midnight warning alerts, added a short initial TTS grace delay and auto-stopped TTS when alarm duration ends, added weekday/monthday pickers with month-end clamping, and added accessible labels for all controls.
  * **System Health Dashboard:** Fixed elevated report `PermissionError` on standard Windows accounts by inheriting user ACLs cleanly via `os.mkdir()` inside `%TEMP%`, kept UAC prompts in the foreground (`hwnd=None`), showed `LoadingDialog` only after UAC approval, added report-read retries, used full `powershell.exe` path with GUI-safe stdio handles, added `nvda.log` error logging, implemented real `MSFT_PhysicalDisk` (`Type: SSD`, `OK (No Predictive Failure)`) and legacy `MSStorageDriver_FailurePredictStatus` S.M.A.R.T. checks, separated Standard vs Deep Scan honesty messages, prevented overlapping scans, and fixed RAM/VRAM/battery/IPv4/BSOD reporting.
  * **Precision Stopwatch:** Unified into a single shared instance, switched both Standard and Pomodoro durations to `time.monotonic()`, fixed rapid Pomodoro stop/start duplicate threads, added **Check Elapsed Time** / **Check Remaining Time**, and saved Pomodoro sessions to history.
  * **Smart Search Hub:** Fixed false direct-URL detection (e.g., `python3.13`, `node.js`, `v2.1.0`, emails), persisted **Clear History** immediately, replaced silent clipboard auto-fill with an explicit **Paste Clipboard** button, updated `X (Twitter)` (`t:` / `x:`), and used `quote_plus` URL encoding.
  * **Weather Assistant:** Added 7 missing WMO winter weather codes (`56, 57, 66, 67, 77, 85, 86`), fixed `None` crashes on calm winds, added city disambiguation (`count=5`), distinguished network errors from missing cities, validated default cities before saving, localized both messages and UI menus/dialogs in English and Hindi, fixed line breaks for city names containing `". "` (such as `"St. Louis"`), defaulted to NVDA language (or English), and added a browseable copyable report dialog from the menu.
  * **Startup & Shutdown Hygiene:** Properly terminates all background threads and stops active audio on plugin reload/exit, guards secure screens, sets `scriptCategory = "ATL Productivity Suite"` for Input Gestures, and adds proper `prePopup()`/`postPopup()` focus handling.
* **Package Cleanup:** Removed unused `addonIcon.png` and moved `readme.html` to `doc/en/readme.html`.

---

## Core Utilities (7 Tools + View Shortcuts)

1. **Alarm Manager:** Custom MP3 ringtones, snooze, repeat schedules (Once, Daily, Weekly with weekday picker, Monthly with day-of-month picker), optional 1-minute warning alert, and voice-assisted (TTS) announcements.
2. **ATL Precision Stopwatch:** Shared Standard Stopwatch with laps and elapsed-time checks, plus Pomodoro Focus Mode (25m work / 5m break) with remaining-time checks and session history.
3. **ATL Smart Search Hub:** Search across 10 engines (Google, YouTube, Wikipedia, Amazon, Stack Overflow, GitHub, Bing, DuckDuckGo, Reddit, X/Twitter) using prefixes (`g:`, `yt:`, `w:`, `a:`, `so:`, `gh:`, `b:`, `ddg:`, `r:`, `t:`, `x:`) with optional **Paste Clipboard** button and persistent history.
4. **ATL Smart Weather Assistant:** Global weather powered by Open-Meteo with bilingual English/Hindi reports, city selection disambiguation, saved default city coordinates, and browseable copyable output from the menu.
5. **ATL System Health Dashboard:** Standard and Administrator Deep Scan modes covering OS, CPU, RAM, motherboard/BIOS, GPU VRAM, storage and S.M.A.R.T. health, battery wear, network IPv4/IPv6, startup apps, and antivirus engines.
6. **Power Manager:** Schedule Shutdown, Restart, or Sleep with warning alerts, a 5-minute scheduling conflict check, an interactive 10-second abortable countdown, and optional force-close control.
7. **Smart Workspace Launcher (10 Slots):** Attach applications, folders, web links, and 49 Windows Settings URIs to slots `0`–`9`. Launch items sequentially with a 1-second gap, inspect or remove individual items, and receive feedback if any item fails to launch.
8. **View Shortcuts:** Open the complete, up-to-date keyboard shortcuts list directly from the Master Menu or via `NVDA+Shift+O`.

---

## Keyboard Shortcuts & Gestures

### Master Menu
* **Open ATL Master Menu:** `NVDA+Shift+M`

### Direct Tool Shortcuts
* **Alarm Manager:** `NVDA+Shift+A`
* **ATL Smart Search Hub:** `NVDA+Shift+G`
* **ATL System Health Dashboard:** `NVDA+Shift+H`
* **View Shortcuts:** `NVDA+Shift+O`
* **Power Manager:** `NVDA+Shift+P`
* **Smart Workspace Launcher Config:** `NVDA+Shift+Q`
* **ATL Smart Weather Assistant:** `NVDA+Shift+W`

### Smart Workspace Slots
* **Launch Slots 1 to 9:** `NVDA+Windows+1` to `NVDA+Windows+9`
* **Launch Slot 10 (0):** `NVDA+Windows+0`

*(Note: ATL Precision Stopwatch is accessed via the Master Menu item 2. All shortcuts can be customized under **NVDA Menu -> Preferences -> Input Gestures -> ATL Productivity Suite**.)*

---

## Support, Community & Contact

Access all links directly inside NVDA under **NVDA Menu -> Preferences -> Settings -> ATL Productivity Suite**:

* [Visit Official Website](https://accessibletechlabsindia.org/)
* [Support Us / Donate (UPI - India only)](https://accessibletechlabsindia.org/support)
* [Contact & Support Helpdesk](https://accessibletechlabsindia.org/contact)
* [Accessible Tech Labs India YouTube Channel](https://www.youtube.com/channel/UCMEfIGRzJdBMYqWVaUhEnFw)
* [Join Official Telegram Channel](https://telegram.me/+9hXlRWT6SVVhMjY9)
* [Contact Developer on Telegram](https://telegram.me/+919352815634)
* [Contact via WhatsApp](https://wa.me/919352815634)
* [Email Developer (Gmail)](mailto:kirshnakumar6644@gmail.com)
* [Email Support (Outlook)](mailto:accessibletechlabsindia@outlook.com)

**© 2026 Accessible Tech Labs India. Pioneering digital inclusion.**
