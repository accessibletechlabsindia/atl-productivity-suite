import globalPluginHandler
import globalVars
import gui
import scriptHandler
import tones
import ui
import wx

from . import alarm_manager
from . import gui_settings
from . import launcher_manager
from . import media_player
from . import power_manager
from . import search_manager
from . import system_health
from . import weather_manager
from .config_store import store
from .stopwatch_manager import StopwatchManager


def get_shortcuts_text():
	return "\n".join([
		"ACCESSIBLE TECH LABS INDIA - SHORTCUTS & GESTURES (v2.2.0)",
		"------------------------------------------------------------",
		"",
		"MASTER COMMAND:",
		"- Open ATL Master Menu: NVDA + Shift + M",
		"",
		"DIRECT TOOL SHORTCUTS:",
		"- Alarm Manager: NVDA + Shift + A",
		"- ATL Smart Search Hub: NVDA + Shift + G",
		"- ATL System Health Dashboard: NVDA + Shift + H",
		"- View Shortcuts: NVDA + Shift + O",
		"- Power Manager: NVDA + Shift + P",
		"- Smart Workspace Launcher Config: NVDA + Shift + Q",
		"- ATL Smart Weather Assistant: NVDA + Shift + W",
		"",
		"SMART WORKSPACE EXECUTION:",
		"- Launch Slots 1 to 9: NVDA + Windows + 1 to 9",
		"- Launch Slot 10 (0): NVDA + Windows + 0",
		"",
		"ATL MASTER MENU ITEMS (NVDA + Shift + M):",
		"1. Alarm Manager",
		"2. ATL Precision Stopwatch",
		"3. ATL Smart Search Hub",
		"4. ATL Smart Weather Assistant",
		"5. ATL System Health Dashboard",
		"6. Power Manager",
		"7. Smart Workspace Launcher",
		"8. View Shortcuts",
		"",
		"CONTACT, SUPPORT & DONATION LINKS:",
		"NVDA Menu -> Preferences -> Settings -> ATL Productivity Suite",
		"",
		"Note: You can customize any shortcut under NVDA Menu -> Preferences -> Input Gestures -> ATL Productivity Suite.",
	])


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	scriptCategory = "ATL Productivity Suite"

	def __init__(self):
		super().__init__()
		self._is_secure = bool(getattr(globalVars.appArgs, "secure", False))
		if self._is_secure:
			return
		self.stopwatch_mgr = StopwatchManager(config_store=store)
		self.alarm_mgr = alarm_manager.AlarmManager(
			config_store=store,
			media_player=media_player.player,
		)
		self.launcher_mgr = launcher_manager.LauncherManager(config_store=store)
		self.power_mgr = power_manager.PowerManager(
			config_store=store,
			media_player=media_player.player,
		)
		self.search_mgr = search_manager.SearchManager(config_store=store)
		self.health_mgr = system_health.SystemHealthManager()
		self.weather_mgr = weather_manager.WeatherManager(config_store=store)
		gui_settings.set_master_menu_callback(self.show_main_menu)
		category_classes = gui.settingsDialogs.NVDASettingsDialog.categoryClasses
		if gui_settings.ATLSettingsPanel not in category_classes:
			category_classes.append(gui_settings.ATLSettingsPanel)
		wx.CallAfter(gui_settings.check_and_show_donation_prompt, store)

	def terminate(self):
		if not self._is_secure:
			gui_settings.set_master_menu_callback(None)
			self.alarm_mgr.terminate()
			self.power_mgr.terminate()
			self.stopwatch_mgr.terminate()
			self.health_mgr.terminate()
			media_player.player.stop_all()
			category_classes = gui.settingsDialogs.NVDASettingsDialog.categoryClasses
			if gui_settings.ATLSettingsPanel in category_classes:
				category_classes.remove(gui_settings.ATLSettingsPanel)
		super().terminate()

	def _guard_secure(self):
		return self._is_secure

	def show_shortcuts(self):
		ui.browseableMessage(get_shortcuts_text(), title="Shortcuts - ATL Productivity Suite")

	@scriptHandler.script(description="Checks the current weather automatically.", gesture="kb:nvda+shift+w")
	def script_checkWeather(self, gesture):
		if self._guard_secure():
			return
		self.weather_mgr.check_default_weather(is_shortcut=True)

	@scriptHandler.script(description="Opens the Alarm Manager menu.", gesture="kb:nvda+shift+a")
	def script_openAlarmMenu(self, gesture):
		if self._guard_secure():
			return
		wx.CallAfter(self.alarm_mgr.open_menu)

	@scriptHandler.script(description="Opens the ATL Smart Search Hub.", gesture="kb:nvda+shift+g")
	def script_quickSearch(self, gesture):
		if self._guard_secure():
			return
		wx.CallAfter(self.search_mgr.open_menu)

	@scriptHandler.script(description="Opens the ATL System Health Dashboard.", gesture="kb:nvda+shift+h")
	def script_openHealthMenu(self, gesture):
		if self._guard_secure():
			return
		tones.beep(850, 60)
		wx.CallAfter(self.health_mgr.open_menu)

	@scriptHandler.script(description="Opens the ATL Master Menu.", gesture="kb:nvda+shift+m")
	def script_openMainMenu(self, gesture):
		if self._guard_secure():
			return
		tones.beep(900, 60)
		wx.CallAfter(self.show_main_menu)

	@scriptHandler.script(description="Shows all ATL Productivity Suite shortcuts.", gesture="kb:nvda+shift+o")
	def script_showShortcuts(self, gesture):
		if self._guard_secure():
			return
		tones.beep(1000, 80)
		wx.CallAfter(self.show_shortcuts)

	@scriptHandler.script(description="Opens the Power Manager menu.", gesture="kb:nvda+shift+p")
	def script_openPowerMenu(self, gesture):
		if self._guard_secure():
			return
		wx.CallAfter(self.power_mgr.open_menu)

	@scriptHandler.script(description="Opens the Smart Workspace Launcher config menu.", gesture="kb:nvda+shift+q")
	def script_openLauncherMenu(self, gesture):
		if self._guard_secure():
			return
		wx.CallAfter(self.launcher_mgr.open_menu)

	def show_main_menu(self):
		options = [
			"1. Alarm Manager",
			"2. ATL Precision Stopwatch",
			"3. ATL Smart Search Hub",
			"4. ATL Smart Weather Assistant",
			"5. ATL System Health Dashboard",
			"6. Power Manager",
			"7. Smart Workspace Launcher",
			"8. View Shortcuts",
		]
		gui.mainFrame.prePopup()
		try:
			with wx.SingleChoiceDialog(None, "Select ATL Tool:", "ATL Master Menu", options) as dlg:
				if dlg.ShowModal() == wx.ID_OK:
					sel = dlg.GetSelection()
					if sel == 0:
						wx.CallAfter(self.alarm_mgr.open_menu)
					elif sel == 1:
						wx.CallAfter(self.stopwatch_mgr.open_menu)
					elif sel == 2:
						wx.CallAfter(self.search_mgr.open_menu)
					elif sel == 3:
						wx.CallAfter(self.weather_mgr.open_menu)
					elif sel == 4:
						wx.CallAfter(self.health_mgr.open_menu)
					elif sel == 5:
						wx.CallAfter(self.power_mgr.open_menu)
					elif sel == 6:
						wx.CallAfter(self.launcher_mgr.open_menu)
					elif sel == 7:
						wx.CallAfter(self.show_shortcuts)
		finally:
			gui.mainFrame.postPopup()

	@scriptHandler.script(description="Launches Smart Workspace Slot 1.", gesture="kb:nvda+windows+1")
	def script_launch1(self, gesture):
		if not self._guard_secure():
			self.launcher_mgr.run_slot(1)

	@scriptHandler.script(description="Launches Smart Workspace Slot 2.", gesture="kb:nvda+windows+2")
	def script_launch2(self, gesture):
		if not self._guard_secure():
			self.launcher_mgr.run_slot(2)

	@scriptHandler.script(description="Launches Smart Workspace Slot 3.", gesture="kb:nvda+windows+3")
	def script_launch3(self, gesture):
		if not self._guard_secure():
			self.launcher_mgr.run_slot(3)

	@scriptHandler.script(description="Launches Smart Workspace Slot 4.", gesture="kb:nvda+windows+4")
	def script_launch4(self, gesture):
		if not self._guard_secure():
			self.launcher_mgr.run_slot(4)

	@scriptHandler.script(description="Launches Smart Workspace Slot 5.", gesture="kb:nvda+windows+5")
	def script_launch5(self, gesture):
		if not self._guard_secure():
			self.launcher_mgr.run_slot(5)

	@scriptHandler.script(description="Launches Smart Workspace Slot 6.", gesture="kb:nvda+windows+6")
	def script_launch6(self, gesture):
		if not self._guard_secure():
			self.launcher_mgr.run_slot(6)

	@scriptHandler.script(description="Launches Smart Workspace Slot 7.", gesture="kb:nvda+windows+7")
	def script_launch7(self, gesture):
		if not self._guard_secure():
			self.launcher_mgr.run_slot(7)

	@scriptHandler.script(description="Launches Smart Workspace Slot 8.", gesture="kb:nvda+windows+8")
	def script_launch8(self, gesture):
		if not self._guard_secure():
			self.launcher_mgr.run_slot(8)

	@scriptHandler.script(description="Launches Smart Workspace Slot 9.", gesture="kb:nvda+windows+9")
	def script_launch9(self, gesture):
		if not self._guard_secure():
			self.launcher_mgr.run_slot(9)

	@scriptHandler.script(description="Launches Smart Workspace Slot 0.", gesture="kb:nvda+windows+0")
	def script_launch0(self, gesture):
		if not self._guard_secure():
			self.launcher_mgr.run_slot(0)
