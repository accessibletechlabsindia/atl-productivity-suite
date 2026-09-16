import os
import json
import webbrowser
import wx
import gui.settingsDialogs

config_path = os.path.join(os.path.dirname(__file__), "atl_master_settings.json")

def load_config():
	if os.path.exists(config_path):
		try:
			with open(config_path, "r", encoding="utf-8") as f:
				data = json.load(f)
				if isinstance(data, dict):
					return data
		except:
			return {}
	return {}

def save_config(data):
	try:
		with open(config_path, "w", encoding="utf-8") as f:
			json.dump(data, f)
	except:
		pass

class DonationDialog(wx.Dialog):
	def __init__(self, parent):
		super().__init__(parent, title="Support Accessible Tech Labs India")
		sz = wx.BoxSizer(wx.VERTICAL)
		msg = (
			"Fuel the Future of Digital Independence\n\n"
			"Supporting Accessible Tech Labs India is entirely voluntary. We engineer for equality, not profitability. "
			"However, your financial support serves as the vital energy that keeps our independent laboratory operational.\n\n"
			"We operate as a deeply committed, non-profit-oriented startup engineered entirely by a visually impaired developer. "
			"Your contributions directly empower us to deploy decentralized server nodes, provide specialized resources to our students, "
			"and continue cultivating a generation of secure digital citizens.\n\n"
			"Strict Geographic Operational Notice: At this current stage, our financial reception gateways are strictly configured "
			"for National (Indian) Donors only via the Unified Payments Interface (UPI) architecture.\n\n"
			"Would you like to support us today?"
		)
		lbl = wx.StaticText(self, label=msg)
		sz.Add(lbl, 0, wx.ALL, 10)
		btn_sz = wx.BoxSizer(wx.HORIZONTAL)
		btn_now = wx.Button(self, label="Donate Now")
		btn_later = wx.Button(self, label="Donate Later")
		btn_cancel = wx.Button(self, wx.ID_CANCEL, label="Cancel")
		btn_now.Bind(wx.EVT_BUTTON, self.on_now)
		btn_later.Bind(wx.EVT_BUTTON, self.on_later)
		btn_cancel.Bind(wx.EVT_BUTTON, self.on_cancel)
		btn_sz.Add(btn_now, 0, wx.ALL, 5)
		btn_sz.Add(btn_later, 0, wx.ALL, 5)
		btn_sz.Add(btn_cancel, 0, wx.ALL, 5)
		sz.Add(btn_sz, 0, wx.CENTER | wx.ALL, 10)
		self.SetSizer(sz)
		self.Fit()
		self.CenterOnScreen()

	def on_now(self, evt):
		webbrowser.open("https://accessibletechlabsindia.github.io/support.html")
		self.EndModal(wx.ID_OK)

	def on_later(self, evt):
		self.EndModal(wx.ID_OK)

	def on_cancel(self, evt):
		self.EndModal(wx.ID_CANCEL)

def check_and_show_donation_prompt():
	data = load_config()
	if not data.get("donation_prompt_shown", False):
		dlg = DonationDialog(None)
		dlg.ShowModal()
		dlg.Destroy()
		data["donation_prompt_shown"] = True
		save_config(data)

class ATLSettingsPanel(gui.settingsDialogs.SettingsPanel):
	title = "ATL Productivity Suite"

	def makeSettings(self, settingsSizer):
		vbox = wx.BoxSizer(wx.VERTICAL)
		
		btn_donate = wx.Button(self, label="Donate to Accessible Tech Labs India")
		btn_visit = wx.Button(self, label="Visit Official Website")
		btn_contact = wx.Button(self, label="Contact Accessible Tech Labs India")
		
		btn_donate.Bind(wx.EVT_BUTTON, lambda e: webbrowser.open("https://accessibletechlabsindia.github.io/support.html"))
		btn_visit.Bind(wx.EVT_BUTTON, lambda e: webbrowser.open("https://accessibletechlabsindia.github.io/"))
		btn_contact.Bind(wx.EVT_BUTTON, lambda e: webbrowser.open("https://accessibletechlabsindia.github.io/contact.html"))
		
		vbox.Add(btn_donate, 0, wx.ALL, 5)
		vbox.Add(btn_visit, 0, wx.ALL, 5)
		vbox.Add(btn_contact, 0, wx.ALL, 5)
		
		settingsSizer.Add(vbox, 0, wx.ALL, 5)

	def onSave(self):
		pass

	def onDiscard(self):
		pass