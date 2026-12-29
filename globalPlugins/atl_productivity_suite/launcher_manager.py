import os
import re
import threading
import time
import webbrowser
import gui
import tones
import ui
import wx

from .config_store import store as default_store


EXPLICIT_SCHEMES = ("http://", "https://", "ftp://", "mailto:", "file://", "ms-settings:")
WINDOWS_PATH_RE = re.compile(r"^[a-zA-Z]:[\\/]")
LOCALHOST_RE = re.compile(r"^localhost(:\d{1,5})?(/.*)?$", re.IGNORECASE)
IPV4_HOST_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}(:\d{1,5})?(/.*)?$")
DOMAIN_RE = re.compile(r"^[a-zA-Z0-9-]+(\.[a-zA-Z0-9-]+)*\.[a-zA-Z]{2,}(:\d{1,5})?([/?#].*)?$")


def classify_target(target):
	cleaned = target.strip()
	lower = cleaned.lower()
	if lower.startswith(EXPLICIT_SCHEMES):
		if lower.startswith("ms-settings:"):
			return "startfile", cleaned
		return "web", cleaned
	if WINDOWS_PATH_RE.match(cleaned) or cleaned.startswith("\\\\"):
		return "startfile", cleaned
	if ("\\" in cleaned or "/" in cleaned) and os.path.exists(cleaned):
		return "startfile", cleaned
	if LOCALHOST_RE.match(cleaned) or IPV4_HOST_RE.match(cleaned):
		return "web", f"http://{cleaned}"
	if " " not in cleaned and "@" not in cleaned and "\\" not in cleaned and DOMAIN_RE.match(cleaned):
		return "web", f"https://{cleaned}"
	if os.path.exists(cleaned):
		return "startfile", cleaned
	return "startfile", cleaned


class LauncherManager:
	def __init__(self, config_store=None):
		self._store = config_store or default_store
		self.settings_map = {
			"System: Display Settings": "ms-settings:display",
			"System: Sound & Volume": "ms-settings:sound",
			"System: Notifications": "ms-settings:notifications",
			"System: Power & Sleep": "ms-settings:powersleep",
			"System: Storage Sense": "ms-settings:storagesense",
			"System: About PC": "ms-settings:about",
			"System: Multitasking": "ms-settings:multitasking",
			"Devices: Bluetooth": "ms-settings:bluetooth",
			"Devices: Printers & Scanners": "ms-settings:printers",
			"Devices: Mouse": "ms-settings:mousetouchpad",
			"Devices: Keyboard": "ms-settings:keyboard",
			"Devices: USB": "ms-settings:usb",
			"Network: Wi-Fi": "ms-settings:network-wifi",
			"Network: Ethernet": "ms-settings:network-ethernet",
			"Network: VPN": "ms-settings:network-vpn",
			"Network: Mobile Hotspot": "ms-settings:network-mobilehotspot",
			"Network: Airplane Mode": "ms-settings:network-airplanemode",
			"Network: Proxy": "ms-settings:network-proxy",
			"Personalization: Background": "ms-settings:personalization-background",
			"Personalization: Colors": "ms-settings:personalization-colors",
			"Personalization: Lock Screen": "ms-settings:lockscreen",
			"Personalization: Themes": "ms-settings:themes",
			"Personalization: Taskbar": "ms-settings:taskbar",
			"Apps: Installed Apps": "ms-settings:appsfeatures",
			"Apps: Default Apps": "ms-settings:defaultapps",
			"Apps: Startup Apps": "ms-settings:startupapps",
			"Accounts: Your Info": "ms-settings:yourinfo",
			"Accounts: Email & Accounts": "ms-settings:emailandaccounts",
			"Accounts: Sign-in Options": "ms-settings:signinoptions",
			"Accounts: Family": "ms-settings:family",
			"Time & Language: Date & Time": "ms-settings:dateandtime",
			"Time & Language: Region": "ms-settings:regionlanguage",
			"Time & Language: Speech": "ms-settings:speech",
			"Gaming: Game Bar": "ms-settings:gaming-gamebar",
			"Gaming: Game Mode": "ms-settings:gaming-gamemode",
			"Accessibility: Narrator": "ms-settings:easeofaccess-narrator",
			"Accessibility: Magnifier": "ms-settings:easeofaccess-magnifier",
			"Accessibility: High Contrast": "ms-settings:easeofaccess-highcontrast",
			"Accessibility: Closed Captions": "ms-settings:easeofaccess-closedcaptioning",
			"Accessibility: Keyboard": "ms-settings:easeofaccess-keyboard",
			"Accessibility: Mouse": "ms-settings:easeofaccess-mouse",
			"Security: Windows Security": "ms-settings:windowsdefender",
			"Security: Windows Update": "ms-settings:windowsupdate",
			"Security: Activation": "ms-settings:activation",
			"Security: Recovery": "ms-settings:recovery",
			"Security: For Developers": "ms-settings:developers",
			"Privacy: Location": "ms-settings:privacy-location",
			"Privacy: Camera": "ms-settings:privacy-webcam",
			"Privacy: Microphone": "ms-settings:privacy-microphone",
		}
		self._uri_to_name = {uri: name for name, uri in self.settings_map.items()}

	def _default_slots(self):
		return {str(i): {"name": "", "items": []} for i in range(10)}

	def _load_launcher_data(self):
		default_data = self._default_slots()
		loaded = self._store.get("launcher_settings", {})
		if not isinstance(loaded, dict):
			return default_data
		for key in (str(i) for i in range(10)):
			value = loaded.get(key)
			if isinstance(value, str) and value.strip():
				default_data[key] = {"name": "Legacy Application", "items": [value.strip()]}
			elif isinstance(value, dict):
				raw_items = value.get("items", [])
				items = [item.strip() for item in raw_items if isinstance(item, str) and item.strip()] if isinstance(raw_items, list) else []
				name = value.get("name", "")
				if not isinstance(name, str):
					name = ""
				if items and not name.strip():
					name = f"Workspace {key}"
				default_data[key] = {"name": name.strip(), "items": items}
		return default_data

	def _update_slot_data(self, slot_num, updater):
		key = str(slot_num)

		def apply_change(master):
			raw = master.get("launcher_settings", {})
			slots = self._default_slots()
			if isinstance(raw, dict):
				for i in (str(n) for n in range(10)):
					val = raw.get(i)
					if isinstance(val, str) and val.strip():
						slots[i] = {"name": "Legacy Application", "items": [val.strip()]}
					elif isinstance(val, dict):
						items = val.get("items", [])
						valid_items = [x.strip() for x in items if isinstance(x, str) and x.strip()] if isinstance(items, list) else []
						name = val.get("name", "")
						slots[i] = {"name": name.strip() if isinstance(name, str) else "", "items": valid_items}
			slots[key] = updater(slots[key])
			master["launcher_settings"] = slots
			return master

		self._store.update(apply_change)

	def _format_item_label(self, target):
		if target in self._uri_to_name:
			return f"Setting: {self._uri_to_name[target]}"
		return target

	def run_slot(self, slot_num):
		data = self._load_launcher_data()
		slot_data = data.get(str(slot_num), {"name": "", "items": []})
		items = slot_data.get("items", [])
		name = slot_data.get("name") or f"Slot {slot_num}"
		if not items:
			wx.CallAfter(ui.message, f"Slot {slot_num} is currently empty.")
			return
		wx.CallAfter(ui.message, f"Launching workspace: {name}")
		threading.Thread(target=self._launch_items, args=(list(items), name), daemon=True).start()

	def _launch_items(self, items, workspace_name):
		failures = []
		for idx, target in enumerate(items):
			try:
				kind, resolved = classify_target(target)
				if kind == "web":
					if not webbrowser.open(resolved):
						failures.append(target)
				else:
					os.startfile(resolved)
			except Exception:
				failures.append(target)
			if idx < len(items) - 1:
				time.sleep(1.0)
		if failures:
			wx.CallAfter(tones.beep, 400, 120)
			summary = ", ".join(failures[:3])
			wx.CallAfter(
				ui.message,
				f"Workspace {workspace_name}: {len(failures)} item(s) failed to launch: {summary}.",
			)
		else:
			wx.CallAfter(tones.beep, 800, 100)

	def open_menu(self):
		data = self._load_launcher_data()
		options = []
		for i in range(10):
			slot_data = data[str(i)]
			count = len(slot_data["items"])
			if count > 0:
				label = "item" if count == 1 else "items"
				options.append(f"Slot {i}: {slot_data['name']} ({count} {label} attached)")
			else:
				options.append(f"Slot {i}: Empty")
		gui.mainFrame.prePopup()
		try:
			with wx.SingleChoiceDialog(None, "Select a workspace slot to configure:", "ATL Smart Workspace Manager", options) as dlg:
				if dlg.ShowModal() == wx.ID_OK:
					wx.CallAfter(self.configure_slot, dlg.GetSelection())
		finally:
			gui.mainFrame.postPopup()

	def configure_slot(self, index):
		data = self._load_launcher_data()
		slot_data = data[str(index)]
		if not slot_data["items"]:
			self._setup_new_workspace(index)
			return
		options = [
			"View / Remove Items",
			"Add New Item to Workspace",
			"Rename Workspace",
			"Clear Slot",
		]
		gui.mainFrame.prePopup()
		try:
			with wx.SingleChoiceDialog(None, f"Options for Slot {index} ({slot_data['name']}):", "Workspace Options", options) as dlg:
				if dlg.ShowModal() == wx.ID_OK:
					sel = dlg.GetSelection()
					if sel == 0:
						wx.CallAfter(self._manage_items_menu, index)
					elif sel == 1:
						wx.CallAfter(self._add_item_menu, index)
					elif sel == 2:
						wx.CallAfter(self._rename_workspace, index)
					elif sel == 3:
						self._clear_slot(index)
		finally:
			gui.mainFrame.postPopup()

	def _manage_items_menu(self, index):
		data = self._load_launcher_data()
		slot_data = data[str(index)]
		items = slot_data["items"]
		if not items:
			ui.message(f"Slot {index} has no items.")
			return
		labels = [self._format_item_label(item) for item in items]
		gui.mainFrame.prePopup()
		try:
			with wx.SingleChoiceDialog(
				None,
				f"Select an item to remove from {slot_data['name']} (Cancel to keep all):",
				"Workspace Items",
				labels,
			) as dlg:
				if dlg.ShowModal() == wx.ID_OK:
					target_idx = dlg.GetSelection()
					removed = items[target_idx]

					def remove_item(slot):
						current_items = slot.get("items", [])
						if removed in current_items:
							current_items.remove(removed)
						slot["items"] = current_items
						if not current_items:
							slot["name"] = ""
						return slot

					self._update_slot_data(index, remove_item)
					tones.beep(500, 100)
					ui.message(f"Removed {self._format_item_label(removed)} from Slot {index}.")
		finally:
			gui.mainFrame.postPopup()

	def _setup_new_workspace(self, index):
		gui.mainFrame.prePopup()
		try:
			with wx.TextEntryDialog(
				None,
				"Enter a friendly name for this Workspace (e.g. My Office Setup):",
				"New Workspace Creation",
			) as dlg:
				if dlg.ShowModal() == wx.ID_OK:
					name = dlg.GetValue().strip() or f"Workspace {index}"

					def set_name(slot):
						slot["name"] = name
						return slot

					self._update_slot_data(index, set_name)
					wx.CallAfter(self._add_item_menu, index)
		finally:
			gui.mainFrame.postPopup()

	def _rename_workspace(self, index):
		current_name = self._load_launcher_data()[str(index)].get("name", "")
		gui.mainFrame.prePopup()
		try:
			with wx.TextEntryDialog(None, "Enter new name:", "Rename Workspace", current_name) as dlg:
				if dlg.ShowModal() == wx.ID_OK:
					name = dlg.GetValue().strip()
					if name:
						def rename(slot):
							slot["name"] = name
							return slot

						self._update_slot_data(index, rename)
						ui.message("Workspace renamed successfully.")
		finally:
			gui.mainFrame.postPopup()

	def _add_item_menu(self, index):
		options = ["Add Application (EXE / File)", "Add Folder", "Add Web Link", "Add Windows Setting"]
		gui.mainFrame.prePopup()
		try:
			with wx.SingleChoiceDialog(None, "Select item type to attach to workspace:", "Add to Workspace", options) as dlg:
				if dlg.ShowModal() == wx.ID_OK:
					sel = dlg.GetSelection()
					if sel == 0:
						wx.CallAfter(self._browse_file, index)
					elif sel == 1:
						wx.CallAfter(self._browse_folder, index)
					elif sel == 2:
						wx.CallAfter(self._manual_entry, index)
					elif sel == 3:
						wx.CallAfter(self._add_windows_setting, index)
		finally:
			gui.mainFrame.postPopup()

	def _browse_file(self, index):
		gui.mainFrame.prePopup()
		try:
			with wx.FileDialog(None, "Select Application or File", style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST) as dlg:
				if dlg.ShowModal() == wx.ID_OK:
					self._append_item(index, dlg.GetPath())
		finally:
			gui.mainFrame.postPopup()

	def _browse_folder(self, index):
		gui.mainFrame.prePopup()
		try:
			with wx.DirDialog(None, "Select Folder", style=wx.DD_DEFAULT_STYLE) as dlg:
				if dlg.ShowModal() == wx.ID_OK:
					self._append_item(index, dlg.GetPath())
		finally:
			gui.mainFrame.postPopup()

	def _manual_entry(self, index):
		gui.mainFrame.prePopup()
		try:
			with wx.TextEntryDialog(None, "Enter Web URL (e.g. youtube.com or https://example.com):", "Add Web Link") as dlg:
				if dlg.ShowModal() == wx.ID_OK:
					val = dlg.GetValue().strip()
					if not val or " " in val:
						tones.beep(400, 120)
						ui.message("Please enter a valid web link without spaces.")
						return
					self._append_item(index, val)
		finally:
			gui.mainFrame.postPopup()

	def _add_windows_setting(self, index):
		keys = list(self.settings_map.keys())
		gui.mainFrame.prePopup()
		try:
			with wx.SingleChoiceDialog(None, "Select a Windows Setting:", "System Settings Catalog", keys) as dlg:
				if dlg.ShowModal() == wx.ID_OK:
					self._append_item(index, self.settings_map[keys[dlg.GetSelection()]])
		finally:
			gui.mainFrame.postPopup()

	def _clear_slot(self, index):
		self._update_slot_data(index, lambda slot: {"name": "", "items": []})
		tones.beep(500, 100)
		ui.message(f"Slot {index} cleared completely.")

	def _append_item(self, index, target):
		if not target or not target.strip():
			return
		clean_target = target.strip()
		saved_name = [f"Workspace {index}"]

		def add_fn(slot):
			if not slot.get("name"):
				slot["name"] = f"Workspace {index}"
			saved_name[0] = slot["name"]
			slot_items = slot.get("items", [])
			slot_items.append(clean_target)
			slot["items"] = slot_items
			return slot

		self._update_slot_data(index, add_fn)
		tones.beep(600, 80)
		ui.message(f"Item successfully attached to {saved_name[0]}.")
