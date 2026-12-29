import calendar
import ctypes
import os
import subprocess
import threading
import uuid
from datetime import datetime, timedelta
import gui
import tones
import ui
import wx

from .alarm_manager import WEEKDAYS, next_once_datetime, parse_iso_datetime
from .config_store import store as default_store
from .media_player import player as default_player


def _matches_monthly(day_value, target_day):
	last_day = calendar.monthrange(day_value.year, day_value.month)[1]
	effective_day = min(max(1, int(target_day)), last_day)
	return day_value.day == effective_day


def compute_task_occurrences(task, now):
	recurrence = task.get("recurrence", "Once")
	if recurrence == "Once":
		run_at = parse_iso_datetime(task.get("run_at"))
		if run_at is not None:
			return [run_at]
		try:
			hour = int(task["hour"])
			minute = int(task["minute"])
		except (KeyError, ValueError, TypeError):
			return []
		return [now.replace(hour=hour, minute=minute, second=0, microsecond=0)]
	try:
		hour = int(task["hour"])
		minute = int(task["minute"])
	except (KeyError, ValueError, TypeError):
		return []
	results = []
	for offset in (0, 1):
		day_dt = now + timedelta(days=offset)
		if recurrence == "Daily":
			matches = True
		elif recurrence == "Weekly":
			try:
				target_wd = int(task.get("weekday", 0))
			except (ValueError, TypeError):
				target_wd = 0
			matches = day_dt.weekday() == target_wd
		elif recurrence == "Monthly":
			try:
				target_md = int(task.get("day", 1))
			except (ValueError, TypeError):
				target_md = 1
			matches = _matches_monthly(day_dt, target_md)
		else:
			matches = False
		if matches:
			results.append(day_dt.replace(hour=hour, minute=minute, second=0, microsecond=0))
	return results


def _time_gap_conflict(h1, m1, h2, m2):
	t1 = int(h1) * 60 + int(m1)
	t2 = int(h2) * 60 + int(m2)
	diff = abs(t1 - t2)
	return diff < 5 or diff > (24 * 60 - 5)


def _log_error(message):
	try:
		from logHandler import log
		log.error(f"ATL PowerManager: {message}")
	except Exception:
		pass


def tasks_conflict(new_task, existing_task):
	if not _time_gap_conflict(new_task["hour"], new_task["minute"], existing_task["hour"], existing_task["minute"]):
		return False
	r1 = new_task.get("recurrence", "Once")
	r2 = existing_task.get("recurrence", "Once")
	if r1 == "Daily" or r2 == "Daily":
		return True
	if r1 == "Once" and r2 == "Once":
		dt1 = parse_iso_datetime(new_task.get("run_at"))
		dt2 = parse_iso_datetime(existing_task.get("run_at"))
		if dt1 and dt2:
			return abs((dt1 - dt2).total_seconds()) < 300
		return True
	if "Once" in (r1, r2):
		once_task = new_task if r1 == "Once" else existing_task
		other_task = existing_task if r1 == "Once" else new_task
		once_dt = parse_iso_datetime(once_task.get("run_at"))
		other_rec = other_task.get("recurrence", "Once")
		if once_dt is not None and other_rec in ("Weekly", "Monthly"):
			for delta_min in (-5, 0, 5):
				probe = once_dt + timedelta(minutes=delta_min)
				if other_rec == "Weekly" and probe.weekday() == int(other_task.get("weekday", -1)):
					return True
				if other_rec == "Monthly" and _matches_monthly(probe, int(other_task.get("day", -1))):
					return True
			return False
		return True
	if r1 == "Weekly" and r2 == "Weekly":
		return int(new_task.get("weekday", -1)) == int(existing_task.get("weekday", -2))
	if r1 == "Monthly" and r2 == "Monthly":
		return int(new_task.get("day", -1)) == int(existing_task.get("day", -2))
	return True


def _normalize_task(raw):
	if not isinstance(raw, dict):
		return None
	action = raw.get("action", "Shutdown")
	if action not in ("Shutdown", "Restart", "Sleep"):
		action = "Shutdown"
	try:
		hour = str(max(0, min(23, int(raw.get("hour", 0))))).zfill(2)
		minute = str(max(0, min(59, int(raw.get("minute", 0))))).zfill(2)
	except (ValueError, TypeError):
		return None
	recurrence = raw.get("recurrence", "Once")
	if recurrence not in ("Once", "Daily", "Weekly", "Monthly"):
		recurrence = "Once"
	try:
		warning_min = max(1, min(5, int(raw.get("warning_min", 5))))
	except (ValueError, TypeError):
		warning_min = 5
	try:
		weekday = max(0, min(6, int(raw.get("weekday", datetime.now().weekday()))))
	except (ValueError, TypeError):
		weekday = datetime.now().weekday()
	try:
		day = max(1, min(31, int(raw.get("day", datetime.now().day))))
	except (ValueError, TypeError):
		day = datetime.now().day
	task_id = raw.get("id")
	if not task_id or not isinstance(task_id, str):
		task_id = uuid.uuid4().hex
	run_at = raw.get("run_at") if isinstance(raw.get("run_at"), str) else None
	if recurrence == "Once" and run_at is None:
		run_at = next_once_datetime(hour, minute, datetime.now()).isoformat()
	return {
		"id": task_id,
		"action": action,
		"hour": hour,
		"minute": minute,
		"recurrence": recurrence,
		"warning_min": warning_min,
		"force": bool(raw.get("force", False)),
		"weekday": weekday,
		"day": day,
		"run_at": run_at,
		"last_run": str(raw.get("last_run", "")),
		"last_warn": str(raw.get("last_warn", "")),
		"last_cd": str(raw.get("last_cd", "")),
		"skipped_key": str(raw.get("skipped_key", "")),
	}


def _configure_suspend():
	try:
		func = ctypes.windll.PowrProf.SetSuspendState
		func.argtypes = [ctypes.c_ubyte, ctypes.c_ubyte, ctypes.c_ubyte]
		func.restype = ctypes.c_ubyte
		return func
	except Exception:
		return None


class PowerManager:
	def __init__(self, config_store=None, media_player=None):
		self._store = config_store or default_store
		self._player = media_player or default_player
		self.addon_dir = os.path.dirname(__file__)
		self.username = os.environ.get("USERNAME", "System Administrator")
		self._lock = threading.RLock()
		self._stop_event = threading.Event()
		self._warning_event = None
		self._countdown_event = None
		self._countdown_task_id = None
		self._countdown_dlg = None
		self._suspend_fn = _configure_suspend()
		self.tasks = self.load_tasks()
		threading.Thread(target=self._monitor, daemon=True).start()

	def load_tasks(self):
		raw_list = self._store.get("power_tasks", [])
		if not isinstance(raw_list, list):
			return []
		cleaned = []
		for item in raw_list:
			task = _normalize_task(item)
			if task is not None:
				cleaned.append(task)
		return cleaned

	def save_tasks(self):
		with self._lock:
			snapshot = [dict(task) for task in self.tasks]
		self._store.set("power_tasks", snapshot)

	def _find_task_index(self, task_id):
		for idx, task in enumerate(self.tasks):
			if task["id"] == task_id:
				return idx
		return None

	def _play_warning_sound(self, stop_event):
		sound_path = os.path.join(self.addon_dir, "Sounds", "power_manager.mp3")
		played = self._player.play_file(sound_path, 30, stop_event, loop=False)
		if not played and not stop_event.is_set():
			wx.CallAfter(tones.beep, 750, 250)

	def _cancel_active_countdown(self, task_id=None):
		with self._lock:
			if task_id is not None and self._countdown_task_id != task_id:
				return False
			ev = self._countdown_event
			self._countdown_event = None
			self._countdown_task_id = None
			dlg = self._countdown_dlg
		if ev is not None:
			ev.set()
		if dlg is not None:
			wx.CallAfter(self._close_dialog_safe, dlg)
		return ev is not None

	def _close_dialog_safe(self, dlg):
		try:
			if dlg and dlg.IsShown():
				dlg.EndModal(wx.ID_CANCEL)
		except Exception:
			pass

	def _stop_warning_sound(self):
		with self._lock:
			ev = self._warning_event
			self._warning_event = None
		if ev is not None:
			ev.set()

	def _process_tick(self, now):
		to_warn = []
		to_countdown = []
		dirty = False
		with self._lock:
			for task in list(self.tasks):
				try:
					for target_dt in compute_task_occurrences(task, now):
						occ_key = target_dt.strftime("%Y-%m-%dT%H:%M")
						if task.get("skipped_key") == occ_key:
							continue
						warn_dt = target_dt - timedelta(minutes=int(task["warning_min"]))
						cd_dt = target_dt - timedelta(seconds=10)
						end_dt = target_dt + timedelta(minutes=1)
						if now >= end_dt:
							if task.get("last_run") != occ_key:
								task["last_run"] = occ_key
								task["last_warn"] = occ_key
								task["last_cd"] = occ_key
								if task["recurrence"] == "Once":
									idx = self._find_task_index(task["id"])
									if idx is not None:
										self.tasks.pop(idx)
								dirty = True
							continue
						if warn_dt <= now < cd_dt and task.get("last_warn") != occ_key:
							task["last_warn"] = occ_key
							dirty = True
							to_warn.append((dict(task), target_dt, occ_key))
						if cd_dt <= now < end_dt and task.get("last_cd") != occ_key:
							task["last_cd"] = occ_key
							task["last_run"] = occ_key
							if task["recurrence"] == "Once":
								idx = self._find_task_index(task["id"])
								if idx is not None:
									self.tasks.pop(idx)
							dirty = True
							to_countdown.append(dict(task))
				except Exception:
					continue
		if dirty:
			self.save_tasks()
		for task, target_dt, occ_key in to_warn:
			self._stop_warning_sound()
			ev = threading.Event()
			with self._lock:
				self._warning_event = ev
			threading.Thread(target=self._play_warning_sound, args=(ev,), daemon=True).start()
			wx.CallAfter(self._show_warning, task, target_dt, occ_key)
		for task in to_countdown:
			self._start_countdown(task)

	def _monitor(self):
		while not self._stop_event.is_set():
			try:
				self._process_tick(datetime.now())
			except Exception:
				pass
			self._stop_event.wait(1.0)

	def _show_warning(self, task, target_dt, occ_key):
		act = task["action"].upper()
		remaining_min = max(1, int(round((target_dt - datetime.now()).total_seconds() / 60)))
		label = "1 minute" if remaining_min == 1 else f"{remaining_min} minutes"
		time_str = f"{str(task['hour']).zfill(2)}:{str(task['minute']).zfill(2)}"
		msg = (
			f"ATL Power Management System: Scheduled Action Pending\n\n"
			f"Dear {self.username},\n\n"
			f"A system {act} is scheduled at {time_str} (in about {label}).\n\n"
			f"Please save your ongoing work and close active applications.\n"
			f"You can cancel this scheduled action below."
		)
		gui.mainFrame.prePopup()
		try:
			with wx.Dialog(None, title=f"ATL System Alert - {act}", style=wx.STAY_ON_TOP | wx.CAPTION | wx.CLOSE_BOX) as dlg:
				sz = wx.BoxSizer(wx.VERTICAL)
				lbl = wx.StaticText(dlg, label=msg)
				lbl.Wrap(460)
				sz.Add(lbl, 0, wx.ALL, 15)
				btn_sz = wx.BoxSizer(wx.HORIZONTAL)
				btn_keep = wx.Button(dlg, wx.ID_OK, label="OK (Keep Scheduled)")
				btn_cancel = wx.Button(dlg, wx.ID_CANCEL, label="Cancel This Task")
				btn_sz.Add(btn_keep, 0, wx.ALL, 5)
				btn_sz.Add(btn_cancel, 0, wx.ALL, 5)
				sz.Add(btn_sz, 0, wx.CENTER | wx.ALL, 10)
				dlg.SetSizer(sz)
				dlg.Fit()
				dlg.CenterOnScreen()
				if dlg.ShowModal() == wx.ID_CANCEL:
					self._stop_warning_sound()
					self._cancel_active_countdown(task["id"])
					with self._lock:
						idx = self._find_task_index(task["id"])
						if idx is not None:
							if self.tasks[idx]["recurrence"] == "Once":
								self.tasks.pop(idx)
							else:
								self.tasks[idx]["skipped_key"] = occ_key
					self.save_tasks()
					ui.message(f"Scheduled {task['action']} canceled.")
		finally:
			gui.mainFrame.postPopup()

	def _start_countdown(self, task):
		self._cancel_active_countdown()
		cancel_event = threading.Event()
		finished_event = threading.Event()
		with self._lock:
			self._countdown_event = cancel_event
			self._countdown_task_id = task["id"]
		wx.CallAfter(self._show_countdown_dialog, task, cancel_event, finished_event)
		threading.Thread(target=self._countdown_and_execute, args=(task, cancel_event, finished_event), daemon=True).start()

	def _update_countdown_label(self, dlg, action, seconds_left):
		try:
			lbl = getattr(dlg, "_countdown_lbl", None)
			if lbl is not None and dlg.IsShown():
				unit = "second" if seconds_left == 1 else "seconds"
				lbl.SetLabel(f"{action} will run in {seconds_left} {unit}.\nPress Escape or click Cancel Action Now to abort.")
				dlg.Layout()
		except Exception:
			pass

	def _show_countdown_dialog(self, task, cancel_event, finished_event):
		if cancel_event.is_set() or finished_event.is_set():
			return
		gui.mainFrame.prePopup()
		dlg = None
		try:
			dlg = wx.Dialog(
				None,
				title=f"ATL Power Countdown - {task['action']}",
				style=wx.STAY_ON_TOP | wx.CAPTION | wx.CLOSE_BOX,
			)
			with self._lock:
				self._countdown_dlg = dlg
			sz = wx.BoxSizer(wx.VERTICAL)
			lbl = wx.StaticText(
				dlg,
				label=f"{task['action']} will run in 10 seconds.\nPress Escape or click Cancel Action Now to abort.",
			)
			lbl.Wrap(420)
			dlg._countdown_lbl = lbl
			sz.Add(lbl, 0, wx.ALL, 15)
			btn_cancel = wx.Button(dlg, wx.ID_CANCEL, label="Cancel Action Now")
			btn_cancel.SetDefault()
			sz.Add(btn_cancel, 0, wx.CENTER | wx.ALL, 10)
			dlg.SetEscapeId(wx.ID_CANCEL)
			dlg.SetSizer(sz)
			dlg.Fit()
			dlg.CenterOnScreen()
			if dlg.ShowModal() == wx.ID_CANCEL and not cancel_event.is_set() and not finished_event.is_set():
				cancel_event.set()
				self._stop_warning_sound()
				ui.message(f"{task['action']} aborted.")
		finally:
			with self._lock:
				if self._countdown_dlg is dlg:
					self._countdown_dlg = None
			if dlg is not None:
				try:
					dlg.Destroy()
				except Exception:
					pass
			gui.mainFrame.postPopup()

	def _execute_power_action(self, action, force=False):
		if action in ("Shutdown", "Restart"):
			flag = "/s" if action == "Shutdown" else "/r"
			cmd = ["shutdown", flag]
			if force:
				cmd.append("/f")
			cmd.extend(["/t", "0"])
			try:
				proc = subprocess.run(
					cmd,
					stdin=subprocess.DEVNULL,
					stdout=subprocess.PIPE,
					stderr=subprocess.PIPE,
					text=True,
					creationflags=0x08000000,
					timeout=15,
					check=False,
				)
				if proc.returncode != 0:
					_log_error(f"{action} failed with code {proc.returncode}: {proc.stderr.strip()}")
					wx.CallAfter(tones.beep, 350, 150)
					wx.CallAfter(ui.message, f"Failed to execute {action}.")
			except Exception as exc:
				_log_error(f"{action} execution exception: {exc!r}")
				wx.CallAfter(tones.beep, 350, 150)
				wx.CallAfter(ui.message, f"Failed to execute {action}.")
		elif action == "Sleep":
			if self._suspend_fn is None:
				_log_error("SetSuspendState unavailable")
				wx.CallAfter(ui.message, "Sleep is not supported on this system.")
				return
			result = self._suspend_fn(0, 0, 0)
			if not result:
				_log_error("SetSuspendState returned 0")
				wx.CallAfter(tones.beep, 350, 150)
				wx.CallAfter(ui.message, "Failed to enter Sleep mode.")

	def _countdown_and_execute(self, task, cancel_event, finished_event):
		try:
			for seconds_left in range(10, 0, -1):
				if cancel_event.is_set() or self._stop_event.is_set():
					return
				with self._lock:
					dlg = self._countdown_dlg
				if dlg is not None:
					wx.CallAfter(self._update_countdown_label, dlg, task["action"], seconds_left)
				if seconds_left > 5:
					wx.CallAfter(tones.beep, 400, 250)
				elif seconds_left > 1:
					wx.CallAfter(tones.beep, 600, 200)
				else:
					wx.CallAfter(tones.beep, 1000, 500)
				if cancel_event.wait(1.0) or self._stop_event.is_set():
					return
			if cancel_event.is_set() or self._stop_event.is_set():
				return
			finished_event.set()
			with self._lock:
				dlg = self._countdown_dlg
			if dlg is not None:
				wx.CallAfter(self._close_dialog_safe, dlg)
			self._execute_power_action(task["action"], force=bool(task.get("force", False)))
		finally:
			with self._lock:
				if self._countdown_event is cancel_event:
					self._countdown_event = None
					self._countdown_task_id = None

	def open_menu(self):
		opts = ["Add Power Task", "View/Edit Scheduled Tasks"]
		gui.mainFrame.prePopup()
		try:
			with wx.SingleChoiceDialog(None, "Select an option:", "ATL Power Scheduler", opts) as dlg:
				if dlg.ShowModal() == wx.ID_OK:
					sel = dlg.GetSelection()
					if sel == 0:
						wx.CallAfter(self.set_task_dialog)
					elif sel == 1:
						wx.CallAfter(self.manage_tasks_dialog)
		finally:
			gui.mainFrame.postPopup()

	def set_task_dialog(self, edit_task_id=None):
		data = {}
		if edit_task_id is not None:
			with self._lock:
				idx = self._find_task_index(edit_task_id)
				if idx is None:
					wx.CallAfter(ui.message, "The selected power task is no longer available.")
					return
				data = dict(self.tasks[idx])

		gui.mainFrame.prePopup()
		try:
			with wx.Dialog(None, title="ATL Power Scheduler - Task Setup", style=wx.DEFAULT_DIALOG_STYLE) as dlg:
				sz = wx.BoxSizer(wx.VERTICAL)

				sz.Add(wx.StaticText(dlg, label="Select Power Action:"), 0, wx.ALL, 5)
				act_cb = wx.ComboBox(dlg, choices=["Shutdown", "Restart", "Sleep"], style=wx.CB_READONLY)
				act_cb.SetName("Select Power Action")
				act_cb.SetValue(data.get("action", "Shutdown"))
				sz.Add(act_cb, 0, wx.EXPAND | wx.ALL, 5)

				sz.Add(wx.StaticText(dlg, label="Set Hour (00-23):"), 0, wx.ALL, 5)
				h_cb = wx.ComboBox(dlg, choices=[str(i).zfill(2) for i in range(24)], style=wx.CB_READONLY)
				h_cb.SetName("Set Hour")
				h_cb.SetValue(str(data.get("hour", "00")).zfill(2))
				sz.Add(h_cb, 0, wx.EXPAND | wx.ALL, 5)

				sz.Add(wx.StaticText(dlg, label="Set Minute (00-59):"), 0, wx.ALL, 5)
				m_cb = wx.ComboBox(dlg, choices=[str(i).zfill(2) for i in range(60)], style=wx.CB_READONLY)
				m_cb.SetName("Set Minute")
				m_cb.SetValue(str(data.get("minute", "00")).zfill(2))
				sz.Add(m_cb, 0, wx.EXPAND | wx.ALL, 5)

				sz.Add(wx.StaticText(dlg, label="Select Frequency:"), 0, wx.ALL, 5)
				rep_cb = wx.ComboBox(dlg, choices=["Once", "Daily", "Weekly", "Monthly"], style=wx.CB_READONLY)
				rep_cb.SetName("Select Frequency")
				rep_cb.SetValue(data.get("recurrence", "Once"))
				sz.Add(rep_cb, 0, wx.EXPAND | wx.ALL, 5)

				wd_lbl = wx.StaticText(dlg, label="Select Day of Week (for Weekly tasks):")
				sz.Add(wd_lbl, 0, wx.ALL, 5)
				wd_cb = wx.ComboBox(dlg, choices=list(WEEKDAYS), style=wx.CB_READONLY)
				wd_cb.SetName("Select Day of Week")
				wd_cb.SetSelection(max(0, min(6, int(data.get("weekday", datetime.now().weekday())))))
				sz.Add(wd_cb, 0, wx.EXPAND | wx.ALL, 5)

				md_lbl = wx.StaticText(dlg, label="Select Day of Month (for Monthly tasks, 1 to 31):")
				sz.Add(md_lbl, 0, wx.ALL, 5)
				md_cb = wx.ComboBox(dlg, choices=[str(i) for i in range(1, 32)], style=wx.CB_READONLY)
				md_cb.SetName("Select Day of Month")
				md_cb.SetSelection(max(0, min(30, int(data.get("day", datetime.now().day)) - 1)))
				sz.Add(md_cb, 0, wx.EXPAND | wx.ALL, 5)

				sz.Add(wx.StaticText(dlg, label="Warning Time Before Action:"), 0, wx.ALL, 5)
				warn_labels = ["1 Minute", "2 Minutes", "3 Minutes", "4 Minutes", "5 Minutes"]
				warn_cb = wx.ComboBox(dlg, choices=warn_labels, style=wx.CB_READONLY)
				warn_cb.SetName("Warning Time Before Action")
				try:
					warn_idx = max(0, min(4, int(data.get("warning_min", 5)) - 1))
				except (ValueError, TypeError):
					warn_idx = 4
				warn_cb.SetSelection(warn_idx)
				sz.Add(warn_cb, 0, wx.EXPAND | wx.ALL, 5)

				force_chk = wx.CheckBox(dlg, label="Force close running apps (may lose unsaved data)")
				force_chk.SetValue(bool(data.get("force", False)))
				sz.Add(force_chk, 0, wx.ALL, 5)

				def sync_repeat(evt=None):
					rep = rep_cb.GetValue()
					wd_lbl.Enable(rep == "Weekly")
					wd_cb.Enable(rep == "Weekly")
					md_lbl.Enable(rep == "Monthly")
					md_cb.Enable(rep == "Monthly")
					force_chk.Enable(act_cb.GetValue() != "Sleep")

				rep_cb.Bind(wx.EVT_COMBOBOX, sync_repeat)
				act_cb.Bind(wx.EVT_COMBOBOX, sync_repeat)
				sync_repeat()

				btn_sz = dlg.CreateButtonSizer(wx.OK | wx.CANCEL)
				ok_btn = dlg.FindWindowById(wx.ID_OK)
				if ok_btn:
					ok_btn.SetLabel("Schedule Task")
					ok_btn.SetName("Schedule Task Button")
				sz.Add(btn_sz, 0, wx.CENTER | wx.ALL, 10)

				def build_candidate():
					rep = rep_cb.GetValue()
					now = datetime.now()
					hour_str = h_cb.GetValue()
					minute_str = m_cb.GetValue()
					run_at = next_once_datetime(hour_str, minute_str, now).isoformat() if rep == "Once" else None
					return {
						"id": edit_task_id or uuid.uuid4().hex,
						"action": act_cb.GetValue(),
						"hour": hour_str,
						"minute": minute_str,
						"recurrence": rep,
						"warning_min": warn_cb.GetSelection() + 1,
						"force": force_chk.GetValue() and act_cb.GetValue() != "Sleep",
						"weekday": wd_cb.GetSelection(),
						"day": md_cb.GetSelection() + 1,
						"run_at": run_at,
						"last_run": "",
						"last_warn": "",
						"last_cd": "",
						"skipped_key": "",
					}

				def on_ok(evt):
					candidate = build_candidate()
					with self._lock:
						existing_tasks = [dict(t) for t in self.tasks]
					for existing in existing_tasks:
						if edit_task_id is not None and existing["id"] == edit_task_id:
							continue
						if tasks_conflict(candidate, existing):
							tones.beep(400, 150)
							wx.MessageBox(
								"Scheduling conflict detected. Another task is already scheduled within 5 minutes. Please choose a different time.",
								"ATL Power Scheduler",
								wx.OK | wx.ICON_ERROR | wx.STAY_ON_TOP,
								parent=dlg,
							)
							return
					evt.Skip()

				if ok_btn:
					ok_btn.Bind(wx.EVT_BUTTON, on_ok)

				dlg.SetSizer(sz)
				dlg.Fit()
				dlg.CenterOnScreen()

				if dlg.ShowModal() == wx.ID_OK:
					new_task = build_candidate()
					with self._lock:
						if edit_task_id is not None:
							self._cancel_active_countdown(edit_task_id)
							idx = self._find_task_index(edit_task_id)
							if idx is not None:
								self.tasks[idx] = new_task
							else:
								self.tasks.append(new_task)
						else:
							self.tasks.append(new_task)
					self.save_tasks()
					tones.beep(800, 100)
					tones.beep(1200, 150)
					schedule_note = ""
					if new_task["recurrence"] == "Once" and new_task["run_at"]:
						dt = parse_iso_datetime(new_task["run_at"])
						if dt:
							schedule_note = f"\nScheduled for: {dt.strftime('%d-%m-%Y %H:%M')}"
					wx.MessageBox(
						f"Task successfully registered by Accessible Tech Labs India.{schedule_note}",
						"Success",
						wx.OK | wx.ICON_INFORMATION,
					)
		finally:
			gui.mainFrame.postPopup()

	def manage_tasks_dialog(self):
		with self._lock:
			snapshot = [dict(t) for t in self.tasks]
		if not snapshot:
			gui.mainFrame.prePopup()
			try:
				wx.MessageBox("No scheduled tasks found.", "Manage Tasks", wx.OK | wx.ICON_INFORMATION)
			finally:
				gui.mainFrame.postPopup()
			return
		opts = []
		for task in snapshot:
			extra = ""
			if task["recurrence"] == "Weekly":
				extra = f", {WEEKDAYS[task['weekday']]}"
			elif task["recurrence"] == "Monthly":
				extra = f", Day {task['day']}"
			elif task["recurrence"] == "Once" and task.get("run_at"):
				dt = parse_iso_datetime(task["run_at"])
				if dt:
					extra = f", {dt.strftime('%d-%m-%Y')}"
			opts.append(f"{task['action']} at {task['hour']}:{task['minute']} ({task['recurrence']}{extra})")
		gui.mainFrame.prePopup()
		try:
			with wx.SingleChoiceDialog(None, "Select a task to manage:", "Manage Power Tasks", opts) as dlg:
				if dlg.ShowModal() == wx.ID_OK:
					selected = snapshot[dlg.GetSelection()]
					m_opts = ["Modify This Task", "Remove This Task"]
					with wx.SingleChoiceDialog(None, "Choose an action:", "Task Options", m_opts) as m_dlg:
						if m_dlg.ShowModal() == wx.ID_OK:
							if m_dlg.GetSelection() == 0:
								wx.CallAfter(self.set_task_dialog, selected["id"])
							else:
								self._cancel_active_countdown(selected["id"])
								with self._lock:
									idx = self._find_task_index(selected["id"])
									if idx is not None:
										self.tasks.pop(idx)
								self.save_tasks()
								tones.beep(500, 100)
								wx.MessageBox("Task removed successfully.", "Deleted", wx.OK | wx.ICON_INFORMATION)
		finally:
			gui.mainFrame.postPopup()

	def terminate(self):
		self._stop_event.set()
		self._stop_warning_sound()
		self._cancel_active_countdown()
