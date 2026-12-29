import time
import webbrowser
import gui
import gui.settingsDialogs
import tones
import ui
import wx

from .config_store import store as default_store


WEBSITE_URL = "https://accessibletechlabsindia.org/"
SUPPORT_URL = "https://accessibletechlabsindia.org/support"
CONTACT_URL = "https://accessibletechlabsindia.org/contact"
YOUTUBE_URL = "https://www.youtube.com/channel/UCMEfIGRzJdBMYqWVaUhEnFw"
TELEGRAM_CHANNEL_URL = "https://telegram.me/+9hXlRWT6SVVhMjY9"
TELEGRAM_CONTACT_URL = "https://telegram.me/+919352815634"
WHATSAPP_URL = "https://wa.me/919352815634"
EMAIL_GMAIL = "kirshnakumar6644@gmail.com"
EMAIL_OUTLOOK = "accessibletechlabsindia@outlook.com"

SNOOZE_SECONDS = 7 * 24 * 60 * 60

_master_menu_callback = None


def set_master_menu_callback(callback):
	global _master_menu_callback
	_master_menu_callback = callback

CONTACT_LINKS = (
	("Support / Donate (UPI - India only)", SUPPORT_URL, "Opening support page."),
	("Visit Official Website", WEBSITE_URL, "Opening official website."),
	("Contact and Support Helpdesk", CONTACT_URL, "Opening contact page."),
	("YouTube Channel", YOUTUBE_URL, "Opening YouTube channel."),
	("Official Telegram Channel", TELEGRAM_CHANNEL_URL, "Opening Telegram channel."),
	("Developer on Telegram", TELEGRAM_CONTACT_URL, "Opening Telegram chat."),
	("WhatsApp Support", WHATSAPP_URL, "Opening WhatsApp support."),
	("Email Developer (Gmail)", f"mailto:{EMAIL_GMAIL}", "Opening email client for Gmail."),
	("Email Support (Outlook)", f"mailto:{EMAIL_OUTLOOK}", "Opening email client for Outlook."),
)


def _open_url_safely(url, announcement):
	try:
		webbrowser.open(url)
		ui.message(announcement)
	except Exception:
		tones.beep(350, 120)
		ui.message("Could not open the requested link.")


class DonationDialog(wx.Dialog):
	def __init__(self, parent):
		super().__init__(parent, title="Support Accessible Tech Labs India", style=wx.DEFAULT_DIALOG_STYLE)
		self.choice = "later"
		sz = wx.BoxSizer(wx.VERTICAL)
		msg = (
			"Fuel the Future of Digital Independence\n\n"
			"Supporting Accessible Tech Labs India is entirely voluntary. We engineer for equality, not profitability. "
			"Your contributions help keep our independent assistive technology lab running and support free education "
			"for visually impaired learners.\n\n"
			"Notice: At this stage, our donation gateway is strictly configured for Indian donors via UPI.\n\n"
			"Would you like to support us today?"
		)
		lbl = wx.StaticText(self, label=msg)
		lbl.Wrap(500)
		sz.Add(lbl, 0, wx.ALL, 15)
		btn_sz = wx.BoxSizer(wx.HORIZONTAL)
		btn_now = wx.Button(self, label="Donate Now")
		btn_later = wx.Button(self, label="Remind Me Later")
		btn_never = wx.Button(self, wx.ID_CANCEL, label="Don't Show Again")
		btn_now.Bind(wx.EVT_BUTTON, self.on_now)
		btn_later.Bind(wx.EVT_BUTTON, self.on_later)
		btn_never.Bind(wx.EVT_BUTTON, self.on_never)
		btn_sz.Add(btn_now, 0, wx.ALL, 5)
		btn_sz.Add(btn_later, 0, wx.ALL, 5)
		btn_sz.Add(btn_never, 0, wx.ALL, 5)
		sz.Add(btn_sz, 0, wx.CENTER | wx.ALL, 10)
		self.SetSizer(sz)
		self.Fit()
		self.CenterOnScreen()

	def on_now(self, evt):
		self.choice = "now"
		_open_url_safely(SUPPORT_URL, "Opening support page.")
		self.EndModal(wx.ID_OK)

	def on_later(self, evt):
		self.choice = "later"
		self.EndModal(wx.ID_OK)

	def on_never(self, evt):
		self.choice = "never"
		self.EndModal(wx.ID_CANCEL)


def should_show_donation_prompt(config_store=None, now_ts=None):
	target_store = config_store or default_store
	if target_store.get("donation_prompt_shown", False):
		return False
	snooze_until = target_store.get("donation_prompt_snooze_until", 0)
	current_ts = time.time() if now_ts is None else now_ts
	try:
		if float(snooze_until) > current_ts:
			return False
	except (ValueError, TypeError):
		pass
	return True


def check_and_show_donation_prompt(config_store=None):
	try:
		import globalVars
		if globalVars.appArgs.secure:
			return
	except Exception:
		pass
	if getattr(gui, "isInMessageBox", False):
		return
	target_store = config_store or default_store
	if not should_show_donation_prompt(target_store):
		return
	gui.mainFrame.prePopup()
	try:
		with DonationDialog(None) as dlg:
			dlg.ShowModal()
			if dlg.choice in ("now", "never"):
				target_store.set("donation_prompt_shown", True)
			else:
				target_store.set("donation_prompt_snooze_until", time.time() + SNOOZE_SECONDS)
	finally:
		gui.mainFrame.postPopup()


class ATLSettingsPanel(gui.settingsDialogs.SettingsPanel):
	title = "ATL Productivity Suite"

	def makeSettings(self, settingsSizer):
		vbox = wx.BoxSizer(wx.VERTICAL)
		intro = wx.StaticText(
			self,
			label=(
				"ATL Productivity Suite v2.2.0 by Accessible Tech Labs India. "
				"Use the buttons below for official support, website, community channels, and developer contact. "
				"Donations are voluntary and currently accept UPI from Indian donors only."
			),
		)
		intro.Wrap(460)
		vbox.Add(intro, 0, wx.ALL, 6)
		btn_menu = wx.Button(self, label="Open ATL Master Menu")
		btn_menu.Bind(wx.EVT_BUTTON, self._on_open_master_menu)
		vbox.Add(btn_menu, 0, wx.EXPAND | wx.ALL, 4)
		for label, url, announcement in CONTACT_LINKS:
			btn = wx.Button(self, label=label)
			btn.Bind(wx.EVT_BUTTON, lambda evt, target=url, msg=announcement: _open_url_safely(target, msg))
			vbox.Add(btn, 0, wx.EXPAND | wx.ALL, 4)
		settingsSizer.Add(vbox, 0, wx.EXPAND | wx.ALL, 5)

	def _on_open_master_menu(self, evt):
		callback = _master_menu_callback
		if callback is None:
			tones.beep(350, 120)
			ui.message("ATL Master Menu is not available right now.")
			return
		top_win = self.GetTopLevelParent()
		if top_win is not None:
			try:
				if top_win.IsModal():
					top_win.EndModal(wx.ID_CANCEL)
				else:
					top_win.Close()
			except Exception:
				pass
		wx.CallAfter(callback)

	def onSave(self):
		pass

	def onDiscard(self):
		pass
