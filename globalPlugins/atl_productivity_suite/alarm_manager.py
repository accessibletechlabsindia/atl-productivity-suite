import calendar
import os
import threading
import time
import uuid
from datetime import datetime, timedelta
import gui
import tones
import ui
import wx

from .config_store import store as default_store
from .media_player import player as default_player


RINGTONES = (
	("Xiaomi Remix", "xiaomi_original_remix.mp3"),
	("Infinix", "infinix_ringtone.mp3"),
	("Samsung S24", "samsung_s24_ultra.mp3"),
	("Subhanallah", "subhanallah.mp3"),
	("Custom...", "CUSTOM"),
)

RINGTONE_NAME_TO_FILE = {name: filename for name, filename in RINGTONES}
RINGTONE_FILE_TO_NAME = {filename: name for name, filename in RINGTONES if filename != "CUSTOM"}

WEEKDAYS = (
	"Monday",
	"Tuesday",
	"Wednesday",
	"Thursday",
	"Friday",
	"Saturday",
	"Sunday",
)

DURATION_MAP = {
	"30 Seconds": 30,
	"1 Minute": 60,
	"2 Minutes": 120,
	"3 Minutes": 180,
	"4 Minutes": 240,
	"5 Minutes": 300,
}

TTS_PRESETS = (
	"Attention! It is time for your scheduled task.",
	"Reminder: Your upcoming meeting is starting soon.",
	"Please take a moment to review your schedule.",
	"Time to take a short break and relax.",
	"Important reminder: Check your pending emails.",
	"Wake up! It is time to start your day.",
	"Reminder: Time to take your medication.",
	"Attention: Shift transition or shift end time.",
	"System alert: Scheduled maintenance or backup time.",
	"Reminder: Please drink water and stay hydrated.",
)


def parse_iso_datetime(value):
	if not value or not isinstance(value, str):
		return None
	try:
		return datetime.fromisoformat(value)
	except (ValueError, TypeError):
		return None


def next_once_datetime(hour, minute, now):
	candidate = now.replace(hour=int(hour), minute=int(minute), second=0, microsecond=0)
	if candidate <= now:
		candidate += timedelta(days=1)
	return candidate


def _matches_monthly(day_value, target_day):
	last_day = calendar.monthrange(day_value.year, day_value.month)[1]
	effective_day = min(max(1, int(target_day)), last_day)
	return day_value.day == effective_day


def compute_alarm_occurrences(alarm, now):
	repeat = alarm.get("repeat", "Once")
	if repeat == "Once":
		if alarm.get("once_done"):
			return []
		run_at = parse_iso_datetime(alarm.get("run_at"))
		if run_at is not None:
			return [run_at]
		try:
			hour = int(alarm["hour"])
			minute = int(alarm["minute"])
		except (KeyError, ValueError, TypeError):
			return []
		return [now.replace(hour=hour, minute=minute, second=0, microsecond=0)]
	try:
		hour = int(alarm["hour"])
		minute = int(alarm["minute"])
	except (KeyError, ValueError, TypeError):
		return []
	results = []
	for offset in (0, 1):
		day_dt = now + timedelta(days=offset)
		if repeat == "Daily":
			matches = True
		elif repeat == "Weekly":
			try:
				target_wd = int(alarm.get("weekday", 0))
			except (ValueError, TypeError):
				target_wd = 0
			matches = day_dt.weekday() == target_wd
		elif repeat == "Monthly":
			try:
				target_md = int(alarm.get("monthday", 1))
			except (ValueError, TypeError):
				target_md = 1
			matches = _matches_monthly(day_dt, target_md)
		else:
			matches = False
		if matches:
			results.append(day_dt.replace(hour=hour, minute=minute, second=0, microsecond=0))
	return results


def _normalize_alarm(raw):
	if not isinstance(raw, dict):
		return None
	try:
		hour = str(max(0, min(23, int(raw.get("hour", 8))))).zfill(2)
		minute = str(max(0, min(59, int(raw.get("minute", 0))))).zfill(2)
	except (ValueError, TypeError):
		return None
	repeat = raw.get("repeat", "Daily")
	if repeat not in ("Once", "Daily", "Weekly", "Monthly"):
		repeat = "Daily"
	duration = raw.get("duration", "1 Minute")
	if duration not in DURATION_MAP:
		duration = "1 Minute"
	snooze_time = raw.get("snooze_time", "5 Minutes")
	if not isinstance(snooze_time, str) or not snooze_time.split()[0].isdigit():
		snooze_time = "5 Minutes"
	try:
		weekday = max(0, min(6, int(raw.get("weekday", datetime.now().weekday()))))
	except (ValueError, TypeError):
		weekday = datetime.now().weekday()
	try:
		monthday = max(1, min(31, int(raw.get("monthday", datetime.now().day))))
	except (ValueError, TypeError):
		monthday = datetime.now().day
	alarm_id = raw.get("id")
	if not alarm_id or not isinstance(alarm_id, str):
		alarm_id = uuid.uuid4().hex
	path = raw.get("path")
	if not isinstance(path, str) or not path or path == "CUSTOM":
		path = "xiaomi_original_remix.mp3"
	return {
		"id": alarm_id,
		"hour": hour,
		"minute": minute,
		"label": str(raw.get("label", "Alarm")).strip() or "Alarm",
		"repeat": repeat,
		"duration": duration,
		"snooze_time": snooze_time,
		"path": path,
		"use_alert": bool(raw.get("use_alert", False)),
		"use_tts": bool(raw.get("use_tts", False)),
		"tts_msg": str(raw.get("tts_msg", "")).strip(),
		"weekday": weekday,
		"monthday": monthday,
		"run_at": raw.get("run_at") if isinstance(raw.get("run_at"), str) else None,
		"once_done": bool(raw.get("once_done", False)),
		"snooze_until": raw.get("snooze_until") if isinstance(raw.get("snooze_until"), str) else None,
		"last_triggered_key": str(raw.get("last_triggered_key", raw.get("last_triggered_date", ""))),
		"last_alert_key": str(raw.get("last_alert_key", "")),
	}


class AlarmManager:
	def __init__(self, config_store=None, media_player=None):
		self._store = config_store or default_store
		self._player = media_player or default_player
		self.addon_dir = os.path.dirname(__file__)
		self.sounds_dir = os.path.join(self.addon_dir, "Sounds")
		self._lock = threading.RLock()
		self._stop_event = threading.Event()
		self._active_events = {}
		self.alarms = self.load_alarms()
		self.monitor_thread = threading.Thread(target=self._monitor_logic, daemon=True)
		self.monitor_thread.start()

	def load_alarms(self):
		raw_list = self._store.get("alarms", [])
		if not isinstance(raw_list, list):
			return []
		cleaned = []
		for item in raw_list:
			alarm = _normalize_alarm(item)
			if alarm is not None:
				cleaned.append(alarm)
		return cleaned

	def save_alarms(self):
		with self._lock:
			snapshot = [dict(alarm) for alarm in self.alarms]
		self._store.set("alarms", snapshot)

	def _find_alarm_index(self, alarm_id):
		for idx, alarm in enumerate(self.alarms):
			if alarm["id"] == alarm_id:
				return idx
		return None

	def _register_event(self, key, event):
		with self._lock:
			old = self._active_events.get(key)
			if old is not None:
				old.set()
			self._active_events[key] = event

	def _clear_event(self, key, event):
		with self._lock:
			if self._active_events.get(key) is event:
				self._active_events.pop(key, None)

	def _stop_alarm_audio(self, alarm_id):
		with self._lock:
			for key in (f"ring:{alarm_id}", f"alert:{alarm_id}"):
				ev = self._active_events.pop(key, None)
				if ev is not None:
					ev.set()

	def _play_beep_fallback(self, duration_seconds, stop_event):
		deadline = time.monotonic() + max(1, duration_seconds)
		while time.monotonic() < deadline and not stop_event.is_set() and not self._stop_event.is_set():
			wx.CallAfter(tones.beep, 880, 250)
			if stop_event.wait(0.75):
				break

	def _play_ring_worker(self, alarm_id, file_path, duration_str, stop_event):
		total_seconds = DURATION_MAP.get(duration_str, 60)
		try:
			played = self._player.play_file(file_path, total_seconds, stop_event, loop=True)
			if not played and not stop_event.is_set():
				wx.CallAfter(ui.message, "Alarm sound file could not be played. Using beep alert.")
				self._play_beep_fallback(total_seconds, stop_event)
		finally:
			stop_event.set()
			self._clear_event(f"ring:{alarm_id}", stop_event)

	def _play_alert_worker(self, alarm_id, file_path, stop_event):
		try:
			played = self._player.play_file(file_path, 30, stop_event, loop=False)
			if not played and not stop_event.is_set():
				wx.CallAfter(tones.beep, 700, 180)
		finally:
			self._clear_event(f"alert:{alarm_id}", stop_event)

	def _play_tts_worker(self, msg, stop_event):
		if stop_event.wait(1.5):
			return
		while not stop_event.is_set() and not self._stop_event.is_set():
			wx.CallAfter(ui.message, msg)
			if stop_event.wait(5.0):
				break

	def _resolve_tone_path(self, path_value):
		if not path_value or not isinstance(path_value, str):
			return None
		if os.path.isabs(path_value):
			return path_value
		return os.path.join(self.sounds_dir, path_value)

	def _process_tick(self, now):
		to_trigger = []
		to_alert = []
		dirty = False
		with self._lock:
			for alarm in list(self.alarms):
				try:
					snooze_raw = alarm.get("snooze_until")
					if snooze_raw:
						s_time = parse_iso_datetime(snooze_raw)
						if s_time is None:
							alarm["snooze_until"] = None
							dirty = True
						elif now >= s_time:
							alarm["snooze_until"] = None
							if alarm.get("repeat") == "Once":
								alarm["once_done"] = True
							dirty = True
							to_trigger.append(dict(alarm))
						continue
					for target_dt in compute_alarm_occurrences(alarm, now):
						occ_key = target_dt.strftime("%Y-%m-%dT%H:%M")
						if alarm.get("use_alert"):
							alert_dt = target_dt - timedelta(minutes=1)
							if alert_dt <= now < target_dt and alarm.get("last_alert_key") != occ_key:
								alarm["last_alert_key"] = occ_key
								dirty = True
								to_alert.append(dict(alarm))
						if target_dt <= now < target_dt + timedelta(seconds=30):
							if alarm.get("last_triggered_key") != occ_key:
								alarm["last_triggered_key"] = occ_key
								if alarm.get("repeat") == "Once":
									alarm["once_done"] = True
								dirty = True
								to_trigger.append(dict(alarm))
						elif (
							alarm.get("repeat") == "Once"
							and now >= target_dt + timedelta(seconds=30)
							and alarm.get("last_triggered_key") != occ_key
						):
							idx = self._find_alarm_index(alarm["id"])
							if idx is not None:
								self.alarms.pop(idx)
								dirty = True
				except Exception:
					continue
		if dirty:
			self.save_alarms()
		for alarm in to_alert:
			alert_path = os.path.join(self.sounds_dir, "alert.mp3")
			ev = threading.Event()
			self._register_event(f"alert:{alarm['id']}", ev)
			threading.Thread(target=self._play_alert_worker, args=(alarm["id"], alert_path, ev), daemon=True).start()
		for alarm in to_trigger:
			self.trigger_alarm(alarm)

	def _monitor_logic(self):
		while not self._stop_event.is_set():
			try:
				self._process_tick(datetime.now())
			except Exception:
				pass
			self._stop_event.wait(1.0)

	def trigger_alarm(self, alarm):
		stop_event = threading.Event()
		self._register_event(f"ring:{alarm['id']}", stop_event)
		tone_path = self._resolve_tone_path(alarm.get("path"))
		threading.Thread(
			target=self._play_ring_worker,
			args=(alarm["id"], tone_path, alarm.get("duration", "1 Minute"), stop_event),
			daemon=True,
		).start()
		if alarm.get("use_tts") and alarm.get("tts_msg"):
			threading.Thread(target=self._play_tts_worker, args=(alarm["tts_msg"], stop_event), daemon=True).start()
		wx.CallAfter(self.show_ring_dialog, alarm, stop_event)

	def show_ring_dialog(self, alarm, stop_event):
		gui.mainFrame.prePopup()
		snoozed_minutes = None
		try:
			with wx.Dialog(
				None,
				title="ATL Alarm Ringing",
				style=wx.STAY_ON_TOP | wx.CAPTION | wx.CLOSE_BOX,
			) as dlg:
				sz = wx.BoxSizer(wx.VERTICAL)
				msg = wx.StaticText(dlg, label=f"Alarm: {alarm['label']}\nTime: {alarm['hour']}:{alarm['minute']}")
				sz.Add(msg, 0, wx.ALL | wx.CENTER, 20)
				btn_sz = wx.BoxSizer(wx.HORIZONTAL)
				stop_btn = wx.Button(dlg, wx.ID_OK, label="Stop")
				snz_btn = wx.Button(dlg, label="Snooze")
				btn_sz.Add(stop_btn, 1, wx.ALL, 5)
				btn_sz.Add(snz_btn, 1, wx.ALL, 5)
				sz.Add(btn_sz, 0, wx.EXPAND | wx.ALL, 10)
				action = ["stop"]

				def on_stop(evt):
					action[0] = "stop"
					stop_event.set()
					dlg.EndModal(wx.ID_OK)

				def on_snz(evt):
					action[0] = "snooze"
					stop_event.set()
					dlg.EndModal(wx.ID_CANCEL)

				def on_close(evt):
					stop_event.set()
					dlg.EndModal(wx.ID_OK)

				stop_btn.Bind(wx.EVT_BUTTON, on_stop)
				snz_btn.Bind(wx.EVT_BUTTON, on_snz)
				dlg.Bind(wx.EVT_CLOSE, on_close)
				dlg.SetEscapeId(wx.ID_OK)
				dlg.SetSizer(sz)
				dlg.Fit()
				dlg.CenterOnScreen()
				dlg.ShowModal()
				stop_event.set()

				if action[0] == "snooze":
					try:
						s_min = int(str(alarm.get("snooze_time", "5 Minutes")).split()[0])
					except (ValueError, IndexError):
						s_min = 5
					s_min = max(1, min(30, s_min))
					with self._lock:
						idx = self._find_alarm_index(alarm["id"])
						if idx is not None:
							self.alarms[idx]["snooze_until"] = (datetime.now() + timedelta(minutes=s_min)).isoformat()
							if self.alarms[idx].get("repeat") == "Once":
								self.alarms[idx]["once_done"] = False
					self.save_alarms()
					snoozed_minutes = s_min
				else:
					if alarm.get("repeat") == "Once":
						with self._lock:
							idx = self._find_alarm_index(alarm["id"])
							if idx is not None:
								self.alarms.pop(idx)
						self.save_alarms()
		finally:
			gui.mainFrame.postPopup()
		if snoozed_minutes is not None:
			tones.beep(600, 100)
			ui.message(f"Alarm snoozed for {snoozed_minutes} {'minute' if snoozed_minutes == 1 else 'minutes'}.")

	def open_menu(self):
		opts = ["Set New Alarm", "Manage Alarms"]
		gui.mainFrame.prePopup()
		try:
			with wx.SingleChoiceDialog(None, "ATL Alarm Manager Menu", "Main Menu", opts) as dlg:
				if dlg.ShowModal() == wx.ID_OK:
					sel = dlg.GetSelection()
					if sel == 0:
						wx.CallAfter(self.set_alarm_dialog)
					elif sel == 1:
						wx.CallAfter(self.manage_alarms_dialog)
		finally:
			gui.mainFrame.postPopup()

	def set_alarm_dialog(self, edit_alarm_id=None):
		data = {}
		if edit_alarm_id is not None:
			with self._lock:
				idx = self._find_alarm_index(edit_alarm_id)
				if idx is None:
					wx.CallAfter(ui.message, "The selected alarm is no longer available.")
					return
				data = dict(self.alarms[idx])

		gui.mainFrame.prePopup()
		try:
			with wx.Dialog(None, title="Setup Your Alarm", style=wx.DEFAULT_DIALOG_STYLE) as dlg:
				sz = wx.BoxSizer(wx.VERTICAL)

				sz.Add(wx.StaticText(dlg, label="Alarm Label (Write name for the alarm):"), 0, wx.ALL, 5)
				label_ctrl = wx.TextCtrl(dlg, value=data.get("label", "New Alarm"))
				label_ctrl.SetName("Alarm Label")
				sz.Add(label_ctrl, 0, wx.EXPAND | wx.ALL, 5)

				sz.Add(wx.StaticText(dlg, label="Select Alarm Hour (00 to 23):"), 0, wx.ALL, 5)
				h_cb = wx.ComboBox(dlg, choices=[str(i).zfill(2) for i in range(24)], style=wx.CB_READONLY)
				h_cb.SetName("Select Alarm Hour")
				h_cb.SetValue(str(data.get("hour", "08")).zfill(2))
				sz.Add(h_cb, 0, wx.EXPAND | wx.ALL, 5)

				sz.Add(wx.StaticText(dlg, label="Select Alarm Minute (00 to 59):"), 0, wx.ALL, 5)
				m_cb = wx.ComboBox(dlg, choices=[str(i).zfill(2) for i in range(60)], style=wx.CB_READONLY)
				m_cb.SetName("Select Alarm Minute")
				m_cb.SetValue(str(data.get("minute", "00")).zfill(2))
				sz.Add(m_cb, 0, wx.EXPAND | wx.ALL, 5)

				sz.Add(wx.StaticText(dlg, label="Select Repeat Schedule:"), 0, wx.ALL, 5)
				rep_cb = wx.ComboBox(dlg, choices=["Once", "Daily", "Weekly", "Monthly"], style=wx.CB_READONLY)
				rep_cb.SetName("Select Repeat Schedule")
				rep_cb.SetValue(data.get("repeat", "Daily"))
				sz.Add(rep_cb, 0, wx.EXPAND | wx.ALL, 5)

				wd_lbl = wx.StaticText(dlg, label="Select Day of Week (for Weekly alarms):")
				sz.Add(wd_lbl, 0, wx.ALL, 5)
				wd_cb = wx.ComboBox(dlg, choices=list(WEEKDAYS), style=wx.CB_READONLY)
				wd_cb.SetName("Select Day of Week")
				wd_cb.SetSelection(max(0, min(6, int(data.get("weekday", datetime.now().weekday())))))
				sz.Add(wd_cb, 0, wx.EXPAND | wx.ALL, 5)

				md_lbl = wx.StaticText(dlg, label="Select Day of Month (for Monthly alarms, 1 to 31):")
				sz.Add(md_lbl, 0, wx.ALL, 5)
				md_cb = wx.ComboBox(dlg, choices=[str(i) for i in range(1, 32)], style=wx.CB_READONLY)
				md_cb.SetName("Select Day of Month")
				md_cb.SetSelection(max(0, min(30, int(data.get("monthday", datetime.now().day)) - 1)))
				sz.Add(md_cb, 0, wx.EXPAND | wx.ALL, 5)

				sz.Add(wx.StaticText(dlg, label="Select Ringing Duration:"), 0, wx.ALL, 5)
				dur_cb = wx.ComboBox(dlg, choices=list(DURATION_MAP.keys()), style=wx.CB_READONLY)
				dur_cb.SetName("Select Ringing Duration")
				dur_cb.SetValue(data.get("duration", "1 Minute"))
				sz.Add(dur_cb, 0, wx.EXPAND | wx.ALL, 5)

				sz.Add(wx.StaticText(dlg, label="Select Snooze Interval Time:"), 0, wx.ALL, 5)
				snz_opts = [f"{i} {'Minute' if i == 1 else 'Minutes'}" for i in range(1, 31)]
				snz_cb = wx.ComboBox(dlg, choices=snz_opts, style=wx.CB_READONLY)
				snz_cb.SetName("Select Snooze Interval Time")
				saved_snz = data.get("snooze_time", "5 Minutes")
				try:
					snz_num = max(1, min(30, int(str(saved_snz).split()[0])))
				except (ValueError, IndexError):
					snz_num = 5
				snz_cb.SetSelection(snz_num - 1)
				sz.Add(snz_cb, 0, wx.EXPAND | wx.ALL, 5)

				sz.Add(wx.StaticText(dlg, label="Select Alarm Ringtone:"), 0, wx.ALL, 5)
				tone_cb = wx.ComboBox(dlg, choices=[name for name, _ in RINGTONES], style=wx.CB_READONLY)
				tone_cb.SetName("Select Alarm Ringtone")
				saved_path = data.get("path", "xiaomi_original_remix.mp3")
				custom_path = [saved_path if isinstance(saved_path, str) and os.path.isabs(saved_path) else None]
				if custom_path[0]:
					tone_cb.SetValue("Custom...")
				else:
					tone_cb.SetValue(RINGTONE_FILE_TO_NAME.get(saved_path, "Xiaomi Remix"))
				sz.Add(tone_cb, 0, wx.EXPAND | wx.ALL, 5)

				custom_lbl = wx.StaticText(
					dlg,
					label=f"Selected Custom MP3: {os.path.basename(custom_path[0])}" if custom_path[0] else "Selected Custom MP3: None",
				)
				sz.Add(custom_lbl, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 5)

				br_btn = wx.Button(dlg, label="Browse Custom MP3 File")
				sz.Add(br_btn, 0, wx.ALL, 5)

				tts_chk = wx.CheckBox(dlg, label="Enable NVDA Voice Assistant for this alarm")
				tts_chk.SetValue(bool(data.get("use_tts", False)))
				sz.Add(tts_chk, 0, wx.ALL, 5)

				saved_msg = data.get("tts_msg", TTS_PRESETS[0])
				is_custom_msg = bool(saved_msg) and saved_msg not in TTS_PRESETS

				sz.Add(wx.StaticText(dlg, label="Select Voice Announcement Message:"), 0, wx.ALL, 5)
				tts_cb = wx.ComboBox(dlg, choices=list(TTS_PRESETS) + ["Custom..."], style=wx.CB_READONLY)
				tts_cb.SetName("Select Voice Announcement Message")
				if is_custom_msg:
					tts_cb.SetValue("Custom...")
				else:
					tts_cb.SetValue(saved_msg if saved_msg in TTS_PRESETS else TTS_PRESETS[0])
				sz.Add(tts_cb, 0, wx.EXPAND | wx.ALL, 5)

				sz.Add(wx.StaticText(dlg, label="Custom Voice Message (up to 200 characters):"), 0, wx.ALL, 5)
				tts_text = wx.TextCtrl(dlg, value=saved_msg if is_custom_msg else "")
				tts_text.SetName("Custom Voice Message")
				tts_text.SetMaxLength(200)
				sz.Add(tts_text, 0, wx.EXPAND | wx.ALL, 5)

				alert_chk = wx.CheckBox(dlg, label="Play warning alert 1 minute before alarm")
				alert_chk.SetValue(bool(data.get("use_alert", False)))
				sz.Add(alert_chk, 0, wx.ALL, 5)

				def sync_repeat_controls(evt=None):
					rep = rep_cb.GetValue()
					wd_lbl.Enable(rep == "Weekly")
					wd_cb.Enable(rep == "Weekly")
					md_lbl.Enable(rep == "Monthly")
					md_cb.Enable(rep == "Monthly")

				def sync_tone_controls(evt=None):
					is_custom = tone_cb.GetValue() == "Custom..."
					br_btn.Enable(is_custom)
					custom_lbl.Enable(is_custom)

				def sync_tts_controls(evt=None):
					enabled = tts_chk.GetValue()
					tts_cb.Enable(enabled)
					tts_text.Enable(enabled and tts_cb.GetValue() == "Custom...")

				def on_browse(evt):
					with wx.FileDialog(
						dlg,
						"Choose one MP3 file",
						wildcard="MP3 files (*.mp3)|*.mp3",
						style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
					) as f_dlg:
						if f_dlg.ShowModal() == wx.ID_OK:
							custom_path[0] = f_dlg.GetPath()
							custom_lbl.SetLabel(f"Selected Custom MP3: {os.path.basename(custom_path[0])}")
							tones.beep(800, 50)
							ui.message("Custom tone selected.")

				btn_sz = dlg.CreateButtonSizer(wx.OK | wx.CANCEL)
				ok_btn = dlg.FindWindowById(wx.ID_OK)
				sz.Add(btn_sz, 0, wx.CENTER | wx.ALL, 10)

				def on_ok(evt):
					if tone_cb.GetValue() == "Custom...":
						if not custom_path[0] or not os.path.isfile(custom_path[0]):
							tones.beep(400, 120)
							wx.MessageBox(
								"Please select a valid custom MP3 file before saving.",
								"ATL Alarm Manager",
								wx.OK | wx.ICON_WARNING,
								parent=dlg,
							)
							return
					if tts_chk.GetValue() and tts_cb.GetValue() == "Custom..." and not tts_text.GetValue().strip():
						tones.beep(400, 120)
						wx.MessageBox(
							"Please enter a custom voice message or choose a preset message.",
							"ATL Alarm Manager",
							wx.OK | wx.ICON_WARNING,
							parent=dlg,
						)
						return
					evt.Skip()

				rep_cb.Bind(wx.EVT_COMBOBOX, sync_repeat_controls)
				tone_cb.Bind(wx.EVT_COMBOBOX, sync_tone_controls)
				br_btn.Bind(wx.EVT_BUTTON, on_browse)
				tts_chk.Bind(wx.EVT_CHECKBOX, sync_tts_controls)
				tts_cb.Bind(wx.EVT_COMBOBOX, sync_tts_controls)
				if ok_btn:
					ok_btn.Bind(wx.EVT_BUTTON, on_ok)

				sync_repeat_controls()
				sync_tone_controls()
				sync_tts_controls()

				dlg.SetSizer(sz)
				dlg.Fit()
				dlg.CenterOnScreen()

				if dlg.ShowModal() == wx.ID_OK:
					selected_tone = tone_cb.GetValue()
					final_path = custom_path[0] if selected_tone == "Custom..." else RINGTONE_NAME_TO_FILE[selected_tone]
					selected_msg = tts_cb.GetValue()
					final_msg = tts_text.GetValue().strip() if selected_msg == "Custom..." else selected_msg
					repeat = rep_cb.GetValue()
					hour_str = h_cb.GetValue()
					minute_str = m_cb.GetValue()
					now = datetime.now()
					run_at = next_once_datetime(hour_str, minute_str, now).isoformat() if repeat == "Once" else None
					new_alarm = {
						"id": edit_alarm_id or uuid.uuid4().hex,
						"hour": hour_str,
						"minute": minute_str,
						"label": label_ctrl.GetValue().strip() or "Alarm",
						"repeat": repeat,
						"duration": dur_cb.GetValue(),
						"snooze_time": snz_cb.GetValue(),
						"path": final_path,
						"use_alert": alert_chk.GetValue(),
						"use_tts": tts_chk.GetValue(),
						"tts_msg": final_msg,
						"weekday": wd_cb.GetSelection(),
						"monthday": md_cb.GetSelection() + 1,
						"run_at": run_at,
						"once_done": False,
						"snooze_until": None,
						"last_triggered_key": "",
						"last_alert_key": "",
					}
					with self._lock:
						if edit_alarm_id is not None:
							self._stop_alarm_audio(edit_alarm_id)
							idx = self._find_alarm_index(edit_alarm_id)
							if idx is not None:
								self.alarms[idx] = new_alarm
							else:
								self.alarms.append(new_alarm)
						else:
							self.alarms.append(new_alarm)
					self.save_alarms()
					tones.beep(800, 100)
					tones.beep(1200, 150)
					wx.MessageBox(
						"Alarm saved successfully. Your schedule has been updated.",
						"ATL Alarm Manager",
						wx.OK | wx.ICON_INFORMATION,
					)
		finally:
			gui.mainFrame.postPopup()

	def manage_alarms_dialog(self):
		with self._lock:
			snapshot = [dict(alarm) for alarm in self.alarms]
		if not snapshot:
			tones.beep(400, 100)
			gui.mainFrame.prePopup()
			try:
				wx.MessageBox(
					"No scheduled alarms found. Please set a new alarm first.",
					"ATL Alarm Manager",
					wx.OK | wx.ICON_WARNING,
				)
			finally:
				gui.mainFrame.postPopup()
			return
		opts = []
		for alarm in snapshot:
			extra = ""
			if alarm["repeat"] == "Weekly":
				extra = f", {WEEKDAYS[alarm['weekday']]}"
			elif alarm["repeat"] == "Monthly":
				extra = f", Day {alarm['monthday']}"
			opts.append(f"{alarm['hour']}:{alarm['minute']} - {alarm['label']} ({alarm['repeat']}{extra})")
		gui.mainFrame.prePopup()
		try:
			with wx.SingleChoiceDialog(None, "Select Alarm to manage:", "Manage Alarms", opts) as dlg:
				if dlg.ShowModal() == wx.ID_OK:
					selected = snapshot[dlg.GetSelection()]
					m_opts = ["Edit Alarm", "Delete Alarm"]
					with wx.SingleChoiceDialog(None, f"Options for {opts[dlg.GetSelection()]}:", "Alarm Options", m_opts) as m_dlg:
						if m_dlg.ShowModal() == wx.ID_OK:
							if m_dlg.GetSelection() == 0:
								wx.CallAfter(self.set_alarm_dialog, selected["id"])
							else:
								self._stop_alarm_audio(selected["id"])
								with self._lock:
									idx = self._find_alarm_index(selected["id"])
									if idx is not None:
										self.alarms.pop(idx)
								self.save_alarms()
								tones.beep(500, 100)
								wx.MessageBox(
									"Alarm deleted successfully.",
									"ATL Alarm Manager",
									wx.OK | wx.ICON_INFORMATION,
								)
		finally:
			gui.mainFrame.postPopup()

	def terminate(self):
		self._stop_event.set()
		with self._lock:
			events = list(self._active_events.values())
			self._active_events.clear()
		for ev in events:
			ev.set()
