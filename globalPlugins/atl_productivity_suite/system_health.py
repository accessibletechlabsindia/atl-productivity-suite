import ctypes
import os
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
import api
import gui
import tones
import ui
import wx


def _log_error(message):
	try:
		from logHandler import log
		log.error(f"ATL SystemHealth: {message}")
	except Exception:
		pass


def _powershell_path():
	system_root = os.environ.get("SystemRoot") or r"C:\Windows"
	candidate = os.path.join(system_root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
	if os.path.isfile(candidate):
		return candidate
	return "powershell.exe"


def _create_scan_dir():
	base = tempfile.gettempdir()
	path = os.path.join(base, f"atl_health_{uuid.uuid4().hex}")
	os.mkdir(path)
	return path


def ps_single_quote(value):
	return "'" + str(value).replace("'", "''") + "'"


def build_ps_script(out_path, done_path, is_deep):
	deep_literal = "$true" if is_deep else "$false"
	out_literal = ps_single_quote(out_path)
	done_literal = ps_single_quote(done_path)
	return rf"""$ErrorActionPreference = 'Stop'
$out = {out_literal}
$done = {done_literal}
$isDeep = {deep_literal}
$sb = New-Object System.Text.StringBuilder

function Add-Line([string]$text) {{
	[void]$sb.AppendLine($text)
}}

Add-Line "--- [ SYSTEM & OS ] ---"
$os = $null
try {{
	$os = Get-CimInstance Win32_OperatingSystem
	Add-Line ("OS Name: " + $os.Caption)
	Add-Line ("Version: " + $os.Version + " (Build " + $os.BuildNumber + ")")
	Add-Line ("Architecture: " + $os.OSArchitecture)
	Add-Line ("Install Date: " + $os.InstallDate)
	Add-Line ("Last Boot Time: " + $os.LastBootUpTime)
}} catch {{
	Add-Line "Operating system details unavailable."
}}
try {{
	$bootEvent = Get-WinEvent -FilterHashtable @{{LogName='Microsoft-Windows-Diagnostics-Performance/Operational'; Id=100}} -MaxEvents 1
	if ($bootEvent) {{
		$bootXml = [xml]$bootEvent.ToXml()
		$bootTimeMs = $bootXml.Event.EventData.Data | Where-Object {{ $_.Name -eq 'BootTime' }} | Select-Object -ExpandProperty '#text' -First 1
		if ($bootTimeMs) {{
			$bootTimeSec = [math]::Round([double]$bootTimeMs / 1000, 1)
			Add-Line ("Actual Boot Duration: " + $bootTimeSec + " seconds")
		}}
	}}
}} catch {{
	if (-not $isDeep) {{
		Add-Line "Actual Boot Duration: Requires Administrator privileges (run Deep Scan)."
	}} else {{
		Add-Line "Actual Boot Duration: Unavailable."
	}}
}}
Add-Line ("PC Name: " + $env:COMPUTERNAME)
Add-Line ("Current User: " + $env:USERNAME)
Add-Line ""

Add-Line "--- [ SYSTEM STABILITY & CRASH ANALYSIS ] ---"
if ($isDeep) {{
	try {{
		$stab = Get-CimInstance Win32_ReliabilityStabilityMetrics | Measure-Object -Average -Property SystemStabilityIndex
		if ($stab -and $null -ne $stab.Average) {{
			Add-Line ("Overall Reliability Score: " + [math]::Round($stab.Average, 2) + " / 10")
		}} else {{
			Add-Line "Overall Reliability Score: Data currently compiling."
		}}
	}} catch {{
		Add-Line "Overall Reliability Score: Unavailable."
	}}
	try {{
		$bsods = @(Get-WinEvent -FilterHashtable @{{LogName='System'; ProviderName='Microsoft-Windows-WER-SystemErrorReporting'; Id=1001; StartTime=(Get-Date).AddDays(-7)}} -MaxEvents 3)
		if ($bsods.Count -gt 0) {{
			Add-Line "CRITICAL: Blue Screen (BSOD) events detected in the last 7 days:"
			foreach ($b in $bsods) {{
				Add-Line (" - Crash Date: " + $b.TimeCreated)
				Add-Line ("   Details: " + ($b.Message -replace "`r?`n", " "))
			}}
		}} else {{
			Add-Line "System Stability: No BSOD BugCheck events detected in the last 7 days."
		}}
	}} catch [Exception] {{
		if ($_.Exception.Message -match 'No events were found') {{
			Add-Line "System Stability: No BSOD BugCheck events detected in the last 7 days."
		}} else {{
			Add-Line "BSOD Crash Logs: Unable to read event log."
		}}
	}}
}} else {{
	Add-Line "Deep Reliability Index & BSOD Logs: Requires Administrator privileges (run Deep Scan)."
}}
Add-Line ""

Add-Line "--- [ PROCESSOR (CPU) ] ---"
try {{
	$cpus = @(Get-CimInstance Win32_Processor)
	foreach ($cpu in $cpus) {{
		Add-Line ("Model: " + $cpu.Name)
		Add-Line ("Cores: " + $cpu.NumberOfCores + " / Threads: " + $cpu.NumberOfLogicalProcessors)
		Add-Line ("Base Speed: " + $cpu.MaxClockSpeed + " MHz")
		Add-Line ("Current Load: " + $cpu.LoadPercentage + " %")
		Add-Line ("Virtualization Enabled: " + $cpu.VirtualizationFirmwareEnabled)
	}}
}} catch {{
	Add-Line "Processor details unavailable."
}}
Add-Line ""

Add-Line "--- [ MEMORY (RAM) ] ---"
try {{
	if ($os) {{
		Add-Line ("Total RAM: " + [math]::Round($os.TotalVisibleMemorySize / 1MB, 2) + " GB")
		Add-Line ("Free RAM: " + [math]::Round($os.FreePhysicalMemory / 1MB, 2) + " GB")
	}}
	$mem = @(Get-CimInstance Win32_PhysicalMemory)
	Add-Line ("Installed Modules: " + $mem.Count)
	foreach ($m in $mem) {{
		Add-Line (" - " + [math]::Round($m.Capacity / 1GB, 2) + " GB @ " + $m.Speed + " MHz (" + $m.Manufacturer + ")")
	}}
}} catch {{
	Add-Line "RAM module details unavailable."
}}
Add-Line ""

Add-Line "--- [ MOTHERBOARD & BIOS ] ---"
try {{
	$mb = Get-CimInstance Win32_BaseBoard
	Add-Line ("Motherboard: " + $mb.Manufacturer + " " + $mb.Product)
}} catch {{
	Add-Line "Motherboard details unavailable."
}}
try {{
	$bios = Get-CimInstance Win32_BIOS
	Add-Line ("BIOS Version: " + $bios.Name)
	Add-Line ("Serial Number: " + $bios.SerialNumber)
}} catch {{
	Add-Line "BIOS details unavailable."
}}
if ($isDeep) {{
	try {{
		$sbStatus = Confirm-SecureBootUEFI
		Add-Line ("Secure Boot Status: " + $sbStatus)
	}} catch {{
		Add-Line "Secure Boot Status: Not supported or unavailable."
	}}
}} else {{
	Add-Line "Secure Boot Status: Requires Administrator privileges (run Deep Scan)."
}}
Add-Line ""

Add-Line "--- [ GRAPHICS (GPU) ] ---"
try {{
	$gpus = @(Get-CimInstance Win32_VideoController)
	$regEntries = @(Get-ItemProperty -Path 'HKLM:\SYSTEM\ControlSet001\Control\Class\{{4d36e968-e325-11ce-bfc1-08002be10318}}\00*' -ErrorAction SilentlyContinue)
	foreach ($g in $gpus) {{
		Add-Line ("Model: " + $g.Name)
		$vramBytes = [uint64]0
		$matchReg = $regEntries | Where-Object {{ $_.DriverDesc -eq $g.Name -and $null -ne $_.'HardwareInformation.qwMemorySize' }} | Select-Object -First 1
		if ($matchReg) {{
			$rawMem = $matchReg.'HardwareInformation.qwMemorySize'
			if ($rawMem -is [byte[]]) {{
				$padded = New-Object byte[] 8
				[Array]::Copy($rawMem, $padded, [Math]::Min($rawMem.Length, 8))
				$vramBytes = [BitConverter]::ToUInt64($padded, 0)
			}} else {{
				$vramBytes = [uint64]$rawMem
			}}
		}} elseif ($g.AdapterRAM) {{
			$vramBytes = [uint64]$g.AdapterRAM
		}}
		if ($vramBytes -gt 0) {{
			$vramMb = [math]::Round($vramBytes / 1MB, 2)
			$note = if (-not $matchReg -and $vramBytes -ge 4293918720) {{ " (32-bit WMI cap; actual may be higher)" }} else {{ "" }}
			Add-Line ("VRAM: " + $vramMb + " MB" + $note)
		}} else {{
			Add-Line "VRAM: Unavailable"
		}}
		Add-Line ("Driver Version: " + $g.DriverVersion)
	}}
}} catch {{
	Add-Line "Graphics details unavailable."
}}
Add-Line ""

Add-Line "--- [ STORAGE & S.M.A.R.T HEALTH ] ---"
try {{
	$disks = @(Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3")
	foreach ($d in $disks) {{
		Add-Line ("Drive " + $d.DeviceID + " (" + $d.FileSystem + "): " + [math]::Round($d.FreeSpace / 1GB, 2) + " GB Free / " + [math]::Round($d.Size / 1GB, 2) + " GB Total")
	}}
}} catch {{
	Add-Line "Logical disk details unavailable."
}}
try {{
	$pdisks = @(Get-CimInstance -Namespace 'Root\Microsoft\Windows\Storage' -Class MSFT_PhysicalDisk)
	if ($pdisks.Count -gt 0) {{
		Add-Line "Physical Drive Health:"
		foreach ($pd in $pdisks) {{
			$healthStr = switch ([int]$pd.HealthStatus) {{
				0 {{ "Healthy" }}
				1 {{ "Warning" }}
				2 {{ "Unhealthy" }}
				5 {{ "Unknown" }}
				default {{ "Unknown (" + $pd.HealthStatus + ")" }}
			}}
			$mediaStr = switch ([int]$pd.MediaType) {{
				3 {{ "HDD" }}
				4 {{ "SSD" }}
				5 {{ "SCM" }}
				default {{ "Unspecified" }}
			}}
			$opCodes = @($pd.OperationalStatus | ForEach-Object {{ [int]$_ }})
			if ($opCodes -contains 5) {{
				$opStr = "CRITICAL: Predictive Failure Detected!"
			}} elseif ($opCodes -contains 3) {{
				$opStr = "Warning: Degraded"
			}} elseif ($opCodes -contains 2) {{
				$opStr = "OK (No Predictive Failure)"
			}} elseif ($opCodes.Count -gt 0) {{
				$opStr = "OperationalStatus codes: " + ($opCodes -join ", ")
			}} else {{
				$opStr = "OperationalStatus unavailable"
			}}
			Add-Line (" - " + $pd.FriendlyName + " | Type: " + $mediaStr + " | Health: " + $healthStr + " | " + $opStr)
		}}
	}} else {{
		Add-Line "Physical Drive Health: No physical disk entries returned."
	}}
}} catch {{
	Add-Line "Physical Drive Health: Unavailable."
}}
if ($isDeep) {{
	try {{
		$smart = @(Get-CimInstance -Namespace 'root\wmi' -Class MSStorageDriver_FailurePredictStatus)
		if ($smart.Count -gt 0) {{
			Add-Line "Legacy S.M.A.R.T. Predictive Status:"
			foreach ($s in $smart) {{
				$flag = if ($s.PredictFailure -eq $true) {{ "CRITICAL: Predictive Failure Detected!" }} else {{ "Healthy (No Failure Predicted)" }}
				Add-Line (" - " + $s.InstanceName + ": " + $flag + " (Reason: " + $s.Reason + ")")
			}}
		}} else {{
			Add-Line "Legacy S.M.A.R.T.: Not reported by this storage controller."
		}}
	}} catch {{
		Add-Line "Legacy S.M.A.R.T.: Not supported by this drive or controller."
	}}
}} else {{
	Add-Line "Legacy S.M.A.R.T. Check: Requires Administrator privileges (run Deep Scan)."
}}
Add-Line ""

Add-Line "--- [ BATTERY & POWER ] ---"
$statusMap = @{{
	1 = "Discharging"
	2 = "On AC Power"
	3 = "Fully Charged"
	4 = "Low"
	5 = "Critical"
	6 = "Charging"
	7 = "Charging and High"
	8 = "Charging and Low"
	9 = "Charging and Critical"
	10 = "Undefined"
	11 = "Partially Charged"
}}
try {{
	$bats = @(Get-CimInstance Win32_Battery)
	if ($bats.Count -gt 0) {{
		$fullList = @()
		$designList = @()
		try {{ $fullList = @(Get-CimInstance -Namespace 'root\wmi' -Class BatteryFullChargedCapacity) }} catch {{}}
		try {{ $designList = @(Get-CimInstance -Namespace 'root\wmi' -Class BatteryStaticData) }} catch {{}}
		for ($i = 0; $i -lt $bats.Count; $i++) {{
			$b = $bats[$i]
			$code = [int]$b.BatteryStatus
			$label = if ($statusMap.ContainsKey($code)) {{ $statusMap[$code] }} else {{ "Unknown (" + $code + ")" }}
			Add-Line ("Battery " + ($i + 1) + " Status: " + $label)
			Add-Line ("Remaining Charge: " + $b.EstimatedChargeRemaining + " %")
			if ($i -lt $fullList.Count -and $i -lt $designList.Count) {{
				$full = [double]$fullList[$i].FullChargedCapacity
				$design = [double]$designList[$i].DesignedCapacity
				if ($full -gt 0 -and $design -gt 0) {{
					Add-Line ("Design Capacity: " + $design + " mWh")
					Add-Line ("Full Charged Capacity: " + $full + " mWh")
					$wear = 100 - [math]::Round(($full / $design) * 100, 2)
					if ($wear -lt 0) {{ $wear = 0 }}
					Add-Line ("Battery Wear Level: " + $wear + " % Degradation")
				}}
			}}
		}}
	}} else {{
		Add-Line "No Battery Detected (Desktop Environment)."
	}}
}} catch {{
	Add-Line "Battery details unavailable."
}}
Add-Line ""

Add-Line "--- [ NETWORK & CONNECTIVITY ] ---"
try {{
	$nets = @(Get-CimInstance Win32_NetworkAdapterConfiguration | Where-Object {{ $_.IPEnabled -eq $true }})
	if ($nets.Count -gt 0) {{
		foreach ($n in $nets) {{
			Add-Line ("Adapter: " + $n.Description)
			$ips = @($n.IPAddress)
			$ipv4 = @($ips | Where-Object {{ $_ -match '^\d{{1,3}}(\.\d{{1,3}}){{3}}$' }})
			$ipv6 = @($ips | Where-Object {{ $_ -match ':' }})
			Add-Line ("IPv4 Address: " + $(if ($ipv4.Count -gt 0) {{ $ipv4 -join ", " }} else {{ "Unavailable" }}))
			if ($ipv6.Count -gt 0) {{
				Add-Line ("IPv6 Address: " + ($ipv6 -join ", "))
			}}
			Add-Line ("MAC Address: " + $n.MACAddress)
		}}
	}} else {{
		Add-Line "No active IP-enabled network adapters found."
	}}
}} catch {{
	Add-Line "Network details unavailable."
}}
Add-Line ""

Add-Line "--- [ STARTUP APPS (BOOT BOTTLENECKS) ] ---"
try {{
	$allStartup = @(Get-CimInstance Win32_StartupCommand | Select-Object -ExpandProperty Name)
	if ($allStartup.Count -gt 0) {{
		$shown = @($allStartup | Select-Object -First 15)
		Add-Line ("Applications Loading at Boot (showing " + $shown.Count + " of " + $allStartup.Count + "):")
		foreach ($name in $shown) {{
			Add-Line (" - " + $name)
		}}
	}} else {{
		Add-Line "No startup applications reported."
	}}
}} catch {{
	Add-Line "Startup applications unavailable."
}}
Add-Line ""

Add-Line "--- [ SECURITY & ANTIVIRUS ] ---"
try {{
	$avs = @(Get-CimInstance -Namespace 'root\SecurityCenter2' -Class AntiVirusProduct)
	if ($avs.Count -gt 0) {{
		foreach ($a in $avs) {{
			Add-Line ("Antivirus Engine: " + $a.displayName)
		}}
	}} else {{
		Add-Line "Antivirus Engine: None reported (check Windows Security)."
	}}
}} catch {{
	Add-Line "Antivirus Engine: Unavailable (check Windows Security)."
}}
Add-Line ""
Add-Line "Privacy Notice: Review and remove sensitive values (BIOS serial number, PC name, username, IP, MAC address) before sharing this report."

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[IO.File]::WriteAllText($out, $sb.ToString(), $utf8NoBom)
[IO.File]::WriteAllText($done, "DONE", $utf8NoBom)
"""


def _configure_shell_execute():
	try:
		func = ctypes.windll.shell32.ShellExecuteW
		func.argtypes = [
			ctypes.c_void_p,
			ctypes.c_wchar_p,
			ctypes.c_wchar_p,
			ctypes.c_wchar_p,
			ctypes.c_wchar_p,
			ctypes.c_int,
		]
		func.restype = ctypes.c_void_p
		return func
	except Exception:
		return None


class LoadingDialog(wx.Dialog):
	def __init__(self, parent, title, message, on_cancel):
		super().__init__(parent, title=title, size=(420, 170), style=wx.CAPTION | wx.CLOSE_BOX)
		self._on_cancel = on_cancel
		sz = wx.BoxSizer(wx.VERTICAL)
		self.lbl = wx.StaticText(self, label=message)
		self.lbl.Wrap(380)
		font = self.lbl.GetFont()
		font.SetWeight(wx.FONTWEIGHT_BOLD)
		self.lbl.SetFont(font)
		sz.Add(self.lbl, 1, wx.ALL | wx.ALIGN_CENTER, 15)
		btn_cancel = wx.Button(self, wx.ID_CANCEL, label="Cancel Scan")
		btn_cancel.Bind(wx.EVT_BUTTON, self._handle_cancel)
		self.Bind(wx.EVT_CLOSE, self._handle_cancel)
		sz.Add(btn_cancel, 0, wx.BOTTOM | wx.ALIGN_CENTER, 15)
		self.SetSizer(sz)
		self.Fit()
		self.CenterOnScreen()

	def _handle_cancel(self, evt):
		self._on_cancel()
		self.Hide()


class ResultDialog(wx.Dialog):
	def __init__(self, parent, title, info):
		super().__init__(
			parent,
			title="ATL Enterprise System Dashboard",
			size=(680, 560),
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER | wx.MAXIMIZE_BOX,
		)
		sz = wx.BoxSizer(wx.VERTICAL)
		lbl = wx.StaticText(self, label=title)
		font = lbl.GetFont()
		font.SetWeight(wx.FONTWEIGHT_BOLD)
		lbl.SetFont(font)
		sz.Add(lbl, 0, wx.ALL | wx.ALIGN_CENTER, 10)
		self.tc = wx.TextCtrl(self, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2)
		self.tc.SetName(title)
		self.tc.SetValue(info)
		sz.Add(self.tc, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)
		bsz = wx.BoxSizer(wx.HORIZONTAL)
		cb = wx.Button(self, label="Copy Full Report")
		cb.Bind(wx.EVT_BUTTON, self.on_copy)
		clb = wx.Button(self, wx.ID_CANCEL, label="Close Dashboard")
		bsz.Add(cb, 0, wx.ALL, 10)
		bsz.Add(clb, 0, wx.ALL, 10)
		sz.Add(bsz, 0, wx.CENTER, 5)
		self.SetSizer(sz)
		self.CenterOnScreen()
		self.info = info

	def on_copy(self, evt):
		if api.copyToClip(self.info):
			tones.beep(600, 50)
			tones.beep(800, 80)
			ui.message("Complete system report copied to clipboard.")
		else:
			tones.beep(350, 120)
			ui.message("Failed to copy system report to clipboard.")


class SystemHealthManager:
	def __init__(self):
		self._lock = threading.Lock()
		self._scanning = False
		self._cancel_event = threading.Event()
		self._loading_dlg = None
		self._shell_execute = _configure_shell_execute()

	def open_menu(self):
		with self._lock:
			if self._scanning:
				ui.message("A diagnostic scan is already in progress.")
				return
		tones.beep(800, 50)
		msg = (
			"Do you want to run an Advanced Deep Health Scan?\n\n"
			"Selecting 'Yes' extracts deep telemetry including System Stability (Reliability Index), "
			"BSOD Crash Logs, Secure Boot, Battery Wear, and Legacy S.M.A.R.T. status. This requires Administrator privileges.\n\n"
			"Selecting 'No' runs a Standard Scan without Administrator privileges."
		)
		gui.mainFrame.prePopup()
		try:
			with wx.MessageDialog(
				None,
				msg,
				"ATL Enterprise System Scanner",
				wx.YES_NO | wx.CANCEL | wx.ICON_QUESTION,
			) as dlg:
				res = dlg.ShowModal()
		finally:
			gui.mainFrame.postPopup()
		if res == wx.ID_CANCEL:
			return
		with self._lock:
			if self._scanning:
				ui.message("A diagnostic scan is already in progress.")
				return
			self._scanning = True
			self._cancel_event = threading.Event()
			cancel_event = self._cancel_event
		is_admin = res == wx.ID_YES
		threading.Thread(target=self._run_scan, args=(is_admin, cancel_event), daemon=True).start()

	def _cancel_scan(self):
		with self._lock:
			self._cancel_event.set()
		ui.message("Diagnostic scan canceled.")

	def _show_loading(self, cancel_event):
		if cancel_event.is_set():
			return
		self._hide_loading()
		self._loading_dlg = LoadingDialog(
			None,
			"ATL System Analyzer",
			"Compiling diagnostic report. Please wait...",
			self._cancel_scan,
		)
		self._loading_dlg.Show()
		tones.beep(800, 100)

	def _hide_loading(self):
		dlg = self._loading_dlg
		self._loading_dlg = None
		if dlg is not None:
			try:
				dlg.Destroy()
			except Exception:
				pass

	def _read_report_with_retry(self, out_path):
		last_exc = None
		for _ in range(5):
			try:
				with open(out_path, "r", encoding="utf-8") as handle:
					return handle.read().strip(), None
			except Exception as exc:
				last_exc = exc
				time.sleep(0.2)
		return None, last_exc

	def _run_scan(self, is_admin, cancel_event):
		temp_dir = None
		report_data = None
		error_msg = None
		ps_exe = _powershell_path()
		try:
			wx.CallAfter(ui.message, "Initiating diagnostic engine.")
			temp_dir = _create_scan_dir()
			ps1_path = os.path.join(temp_dir, "scan.ps1")
			out_path = os.path.join(temp_dir, "report.txt")
			done_path = os.path.join(temp_dir, "done.txt")
			with open(ps1_path, "w", encoding="utf-8") as handle:
				handle.write(build_ps_script(out_path, done_path, is_admin))
			if cancel_event.is_set():
				return
			if is_admin:
				if self._shell_execute is None:
					_log_error("ShellExecuteW unavailable")
					error_msg = "Unable to launch elevated PowerShell."
					return
				params = f'-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{ps1_path}"'
				result = self._shell_execute(None, "runas", ps_exe, params, temp_dir, 0)
				if not result or int(result) <= 32:
					_log_error(f"ShellExecuteW returned {result}")
					error_msg = "Administrator permission was denied or canceled."
					return
				wx.CallAfter(self._show_loading, cancel_event)
			else:
				wx.CallAfter(self._show_loading, cancel_event)
				try:
					proc = subprocess.run(
						[
							ps_exe,
							"-NoProfile",
							"-ExecutionPolicy",
							"Bypass",
							"-WindowStyle",
							"Hidden",
							"-File",
							ps1_path,
						],
						stdin=subprocess.DEVNULL,
						stdout=subprocess.PIPE,
						stderr=subprocess.PIPE,
						text=True,
						creationflags=0x08000000,
						timeout=60,
						check=False,
					)
					if proc.returncode != 0:
						_log_error(f"Standard scan exited {proc.returncode}: {proc.stderr.strip()}")
				except subprocess.TimeoutExpired:
					_log_error("Standard diagnostic scan timed out")
					error_msg = "Standard diagnostic scan timed out."
					return
			wait_seconds = 120 if is_admin else 60
			deadline = time.monotonic() + wait_seconds
			while not os.path.exists(done_path):
				if cancel_event.is_set():
					return
				if time.monotonic() >= deadline:
					_log_error(f"Timed out waiting for done.txt (admin={is_admin})")
					error_msg = "Diagnostics timed out or permission was denied."
					return
				cancel_event.wait(0.5)
			if cancel_event.is_set():
				return
			report_data, read_exc = self._read_report_with_retry(out_path)
			if read_exc is not None:
				_log_error(f"Failed reading report {out_path}: {read_exc!r}")
				error_msg = "Error reading the generated report."
		except Exception as exc:
			_log_error(f"Scan execution exception: {exc!r}")
			error_msg = "Failed to execute the diagnostic scan."
		finally:
			wx.CallAfter(self._hide_loading)
			with self._lock:
				self._scanning = False
			if temp_dir and os.path.isdir(temp_dir):
				shutil.rmtree(temp_dir, ignore_errors=True)
		if cancel_event.is_set():
			return
		if error_msg:
			wx.CallAfter(tones.beep, 400, 150)
			wx.CallAfter(ui.message, error_msg)
			return
		if report_data:
			wx.CallAfter(tones.beep, 1000, 150)
			wx.CallAfter(ui.message, "Diagnostics complete.")
			title = "Deep Diagnostic Scan Report" if is_admin else "Standard Diagnostic Scan Report"
			wx.CallAfter(self._show_dialog, title, report_data)

	def _show_dialog(self, title, data):
		gui.mainFrame.prePopup()
		try:
			with ResultDialog(None, title, data) as dlg:
				dlg.ShowModal()
		finally:
			gui.mainFrame.postPopup()

	def terminate(self):
		with self._lock:
			self._cancel_event.set()
		wx.CallAfter(self._hide_loading)
