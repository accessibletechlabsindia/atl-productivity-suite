import threading
import time
from datetime import datetime
import api
import gui
import tones
import ui
import wx

from .config_store import store as default_store


def format_duration(total_seconds):
	total = max(0, int(total_seconds))
	hours, rem = divmod(total, 3600)
	minutes, seconds = divmod(rem, 60)
	parts = []
	if hours > 0:
		parts.append(f"{hours} {'Hour' if hours == 1 else 'Hours'}")
	if minutes > 0 or hours > 0:
		parts.append(f"{minutes} {'Minute' if minutes == 1 else 'Minutes'}")
	parts.append(f"{seconds} {'Second' if seconds == 1 else 'Seconds'}")
	return ", ".join(parts)


class ReportDialog(wx.Dialog):
	def __init__(self, parent, title, info):
		super().__init__(parent, title=title, size=(480, 360), style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
		sz = wx.BoxSizer(wx.VERTICAL)
		lbl = wx.StaticText(self, label="Detailed Session Report:")
		sz.Add(lbl, 0, wx.ALL, 5)
		self.tc = wx.TextCtrl(self, style=wx.TE_MULTILINE | wx.TE_READONLY)
		self.tc.SetName("Detailed Session Report")
		self.tc.SetValue(info)
		sz.Add(self.tc, 1, wx.EXPAND | wx.ALL, 5)
		bsz = wx.BoxSizer(wx.HORIZONTAL)
		cb = wx.Button(self, label="Copy Information")
		cb.Bind(wx.EVT_BUTTON, self.on_copy)
		clb = wx.Button(self, wx.ID_CANCEL, label="Close")
		bsz.Add(cb, 0, wx.ALL, 5)
		bsz.Add(clb, 0, wx.ALL, 5)
		sz.Add(bsz, 0, wx.CENTER | wx.ALL, 5)
		self.SetSizer(sz)
		self.CenterOnScreen()
		self.info = info

	def on_copy(self, evt):
		if api.copyToClip(self.info):
			tones.beep(600, 50)
			tones.beep(800, 80)
			ui.message("Information copied to clipboard.")
		else:
			tones.beep(350, 120)
			ui.message("Failed to copy information to clipboard.")


class StopwatchManager:
	POMO_WORK_SECONDS = 25 * 60
	POMO_BREAK_SECONDS = 5 * 60

	def __init__(self, config_store=None):
		self._store = config_store or default_store
		self._lock = threading.RLock()
		self.mode = None
		self.is_paused = False
		self.start_mono = 0.0
		self.elapsed_time = 0.0
		self.start_dt = None
		self.laps = []
		self.last_lap_total = 0.0
		self._pomo_event = None
		self._pomo_start_mono = 0.0
		self._pomo_phase = None
		self._pomo_phase_end = 0.0
		self._pomo_cycles = 0

	def _load_history(self):
		history = self._store.get("stopwatch_history", [])
		return history if isinstance(history, list) else []

	def _append_history(self, date_str, report_text):
		def updater(data):
			history = data.get("stopwatch_history", [])
			if not isinstance(history, list):
				history = []
			history.insert(0, {"date": date_str, "report": report_text})
			data["stopwatch_history"] = history[:20]
			return data
		self._store.update(updater)

	def _clear_history(self):
		self._store.set("stopwatch_history", [])

	def _format_time(self, total_seconds):
		return format_duration(total_seconds)

	def _current_elapsed_unlocked(self):
		total = self.elapsed_time
		if not self.is_paused and self.mode == "standard":
			total += time.monotonic() - self.start_mono
		return max(0.0, total)

	def open_menu(self):
		tones.beep(800, 50)
		with self._lock:
			current_mode = self.mode
			paused = self.is_paused
		gui.mainFrame.prePopup()
		try:
			if current_mode is None:
				opts = [
					"1. Standard Precision Stopwatch",
					"2. Pomodoro Focus Mode (25m Work / 5m Break)",
					"3. View Session History",
				]
				with wx.SingleChoiceDialog(None, "Select Stopwatch Mode:", "ATL Precision Stopwatch", opts) as dlg:
					if dlg.ShowModal() == wx.ID_OK:
						sel = dlg.GetSelection()
						if sel == 0:
							self._start_standard()
						elif sel == 1:
							self._start_pomodoro()
						elif sel == 2:
							self._view_history()
			elif current_mode == "standard":
				if not paused:
					opts = ["Check Elapsed Time", "Pause Session", "Record Lap", "Stop and Save Report", "Cancel Session"]
				else:
					opts = ["Check Elapsed Time", "Resume Session", "Stop and Save Report", "Cancel Session"]
				with wx.SingleChoiceDialog(None, "Standard Stopwatch is active:", "Stopwatch Controls", opts) as dlg:
					if dlg.ShowModal() == wx.ID_OK:
						opt = opts[dlg.GetSelection()]
						if opt == "Check Elapsed Time":
							self._check_elapsed()
						elif opt == "Pause Session":
							self._pause_standard()
						elif opt == "Resume Session":
							self._resume_standard()
						elif opt == "Record Lap":
							self._record_lap()
						elif opt == "Stop and Save Report":
							self._stop_standard()
						elif opt == "Cancel Session":
							self._cancel_session()
			elif current_mode == "pomodoro":
				opts = ["Check Remaining Time", "Stop and Save Pomodoro Session", "Cancel Pomodoro Session"]
				with wx.SingleChoiceDialog(None, "Pomodoro Mode is active:", "Pomodoro Controls", opts) as dlg:
					if dlg.ShowModal() == wx.ID_OK:
						sel = dlg.GetSelection()
						if sel == 0:
							self._check_pomodoro_remaining()
						elif sel == 1:
							self._stop_pomodoro(save_report=True)
						elif sel == 2:
							self._stop_pomodoro(save_report=False)
		finally:
			gui.mainFrame.postPopup()

	def _start_standard(self):
		with self._lock:
			self.mode = "standard"
			self.is_paused = False
			self.elapsed_time = 0.0
			self.start_mono = time.monotonic()
			self.start_dt = datetime.now()
			self.laps = []
			self.last_lap_total = 0.0
		tones.beep(800, 100)
		tones.beep(1200, 150)
		wx.CallAfter(ui.message, "Stopwatch started.")

	def _check_elapsed(self):
		with self._lock:
			if self.mode != "standard":
				return
			total = self._current_elapsed_unlocked()
			state = "paused" if self.is_paused else "running"
		wx.CallAfter(ui.message, f"Stopwatch is {state}. Elapsed time: {self._format_time(total)}.")

	def _pause_standard(self):
		with self._lock:
			if self.mode != "standard" or self.is_paused:
				return
			self.elapsed_time += time.monotonic() - self.start_mono
			self.is_paused = True
		tones.beep(600, 100)
		wx.CallAfter(ui.message, "Stopwatch paused.")

	def _resume_standard(self):
		with self._lock:
			if self.mode != "standard" or not self.is_paused:
				return
			self.start_mono = time.monotonic()
			self.is_paused = False
		tones.beep(800, 100)
		wx.CallAfter(ui.message, "Stopwatch resumed.")

	def _record_lap(self):
		with self._lock:
			if self.mode != "standard":
				return
			current_total = self._current_elapsed_unlocked()
			lap_duration = max(0.0, current_total - self.last_lap_total)
			self.laps.append(lap_duration)
			self.last_lap_total = current_total
			lap_count = len(self.laps)
		tones.beep(1000, 80)
		wx.CallAfter(ui.message, f"Lap {lap_count} recorded: {self._format_time(lap_duration)}.")

	def _stop_standard(self):
		with self._lock:
			if self.mode != "standard":
				return
			current_total = self._current_elapsed_unlocked()
			start_dt = self.start_dt or datetime.now()
			laps = list(self.laps)
			self.mode = None
			self.is_paused = False
			self.elapsed_time = 0.0
			self.laps = []
			self.last_lap_total = 0.0
			self.start_dt = None
		end_dt = datetime.now()
		report_lines = [
			"ATL Precision Session Report",
			"-----------------------------",
			"Mode: Standard Stopwatch",
			f"Date: {start_dt.strftime('%d-%m-%Y')}",
			f"Started: {start_dt.strftime('%I:%M:%S %p')}",
			f"Finished: {end_dt.strftime('%I:%M:%S %p')}",
			f"Total Duration: {self._format_time(current_total)}",
		]
		if laps:
			report_lines.append("")
			report_lines.append("Lap Details:")
			for idx, lap_dur in enumerate(laps, 1):
				report_lines.append(f"Lap {idx}: {self._format_time(lap_dur)}")
		full_report = "\n".join(report_lines)
		self._append_history(start_dt.strftime("%Y-%m-%d %H:%M:%S"), full_report)
		tones.beep(1200, 100)
		tones.beep(800, 150)
		with ReportDialog(None, "Session Complete", full_report) as dlg:
			dlg.ShowModal()

	def _cancel_session(self):
		with self._lock:
			self.mode = None
			self.is_paused = False
			self.elapsed_time = 0.0
			self.laps = []
			self.last_lap_total = 0.0
			self.start_dt = None
		tones.beep(400, 150)
		wx.CallAfter(ui.message, "Session canceled.")

	def _start_pomodoro(self):
		with self._lock:
			if self._pomo_event is not None:
				self._pomo_event.set()
			stop_event = threading.Event()
			self._pomo_event = stop_event
			self.mode = "pomodoro"
			self.start_dt = datetime.now()
			self._pomo_start_mono = time.monotonic()
			self._pomo_phase = "Focus"
			self._pomo_phase_end = time.monotonic() + self.POMO_WORK_SECONDS
			self._pomo_cycles = 0
		threading.Thread(target=self._pomo_worker, args=(stop_event,), daemon=True).start()
		tones.beep(800, 100)
		tones.beep(1200, 150)
		wx.CallAfter(ui.message, "Pomodoro session started. Please focus for 25 minutes.")

	def _check_pomodoro_remaining(self):
		with self._lock:
			if self.mode != "pomodoro":
				return
			phase = self._pomo_phase or "Focus"
			remaining = max(0.0, self._pomo_phase_end - time.monotonic())
			cycles = self._pomo_cycles
		wx.CallAfter(
			ui.message,
			f"Pomodoro {phase} phase. Remaining: {self._format_time(remaining)}. Completed focus cycles: {cycles}.",
		)

	def _stop_pomodoro(self, save_report=False):
		with self._lock:
			event = self._pomo_event
			self._pomo_event = None
			start_dt = self.start_dt
			start_mono = self._pomo_start_mono
			cycles = self._pomo_cycles
			self.mode = None
			self.start_dt = None
			self._pomo_start_mono = 0.0
			self._pomo_phase = None
			self._pomo_phase_end = 0.0
			self._pomo_cycles = 0
		if event is not None:
			event.set()
		if save_report and start_dt is not None:
			end_dt = datetime.now()
			total_seconds = max(0.0, time.monotonic() - start_mono) if start_mono > 0 else max(0.0, (end_dt - start_dt).total_seconds())
			report_lines = [
				"ATL Precision Session Report",
				"-----------------------------",
				"Mode: Pomodoro Focus",
				f"Date: {start_dt.strftime('%d-%m-%Y')}",
				f"Started: {start_dt.strftime('%I:%M:%S %p')}",
				f"Finished: {end_dt.strftime('%I:%M:%S %p')}",
				f"Total Duration: {self._format_time(total_seconds)}",
				f"Completed Focus Cycles: {cycles}",
			]
			full_report = "\n".join(report_lines)
			self._append_history(start_dt.strftime("%Y-%m-%d %H:%M:%S"), full_report)
			tones.beep(1200, 100)
			tones.beep(800, 150)
			with ReportDialog(None, "Pomodoro Complete", full_report) as dlg:
				dlg.ShowModal()
		else:
			tones.beep(400, 150)
			wx.CallAfter(ui.message, "Pomodoro session stopped.")

	def _pomo_worker(self, stop_event):
		while not stop_event.is_set():
			with self._lock:
				if self._pomo_event is not stop_event:
					return
				self._pomo_phase = "Focus"
				self._pomo_phase_end = time.monotonic() + self.POMO_WORK_SECONDS
			if stop_event.wait(self.POMO_WORK_SECONDS):
				return
			with self._lock:
				if self._pomo_event is not stop_event:
					return
				self._pomo_cycles += 1
				self._pomo_phase = "Break"
				self._pomo_phase_end = time.monotonic() + self.POMO_BREAK_SECONDS
			wx.CallAfter(tones.beep, 1000, 200)
			wx.CallAfter(tones.beep, 1200, 200)
			wx.CallAfter(ui.message, "Focus session complete. Please take a 5-minute break.")
			if stop_event.wait(self.POMO_BREAK_SECONDS):
				return
			wx.CallAfter(tones.beep, 1200, 200)
			wx.CallAfter(tones.beep, 1000, 200)
			wx.CallAfter(ui.message, "Break over. Time to get back to work.")

	def _view_history(self):
		history = self._load_history()
		if not history:
			wx.CallAfter(ui.message, "No session history found.")
			return
		opts = ["Clear All History"] + [f"Session from {item.get('date', 'Unknown')}" for item in history]
		with wx.SingleChoiceDialog(None, "Select a session to view or clear history:", "Session History", opts) as dlg:
			if dlg.ShowModal() == wx.ID_OK:
				sel = dlg.GetSelection()
				if sel == 0:
					self._clear_history()
					tones.beep(500, 100)
					wx.CallAfter(ui.message, "Session history cleared.")
				else:
					report_text = history[sel - 1].get("report", "Error loading report.")
					with ReportDialog(None, "Saved Session Report", report_text) as report_dlg:
						report_dlg.ShowModal()

	def terminate(self):
		with self._lock:
			event = self._pomo_event
			self._pomo_event = None
			self.mode = None
			self.is_paused = False
		if event is not None:
			event.set()
