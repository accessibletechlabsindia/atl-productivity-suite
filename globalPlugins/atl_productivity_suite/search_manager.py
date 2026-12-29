import re
import urllib.parse
import webbrowser
import api
import gui
import tones
import ui
import wx

from .config_store import store as default_store


ENGINES = (
	"Google",
	"YouTube",
	"Wikipedia",
	"Amazon",
	"Stack Overflow",
	"GitHub",
	"Bing",
	"DuckDuckGo",
	"Reddit",
	"X (Twitter)",
)

ENGINE_PREFIXES = {
	"g:": "Google",
	"yt:": "YouTube",
	"w:": "Wikipedia",
	"a:": "Amazon",
	"so:": "Stack Overflow",
	"gh:": "GitHub",
	"b:": "Bing",
	"ddg:": "DuckDuckGo",
	"r:": "Reddit",
	"t:": "X (Twitter)",
	"x:": "X (Twitter)",
}

ENGINE_URLS = {
	"Google": "https://www.google.com/search?q={}",
	"YouTube": "https://www.youtube.com/results?search_query={}",
	"Wikipedia": "https://en.wikipedia.org/wiki/Special:Search?search={}",
	"Amazon": "https://www.amazon.in/s?k={}",
	"Stack Overflow": "https://stackoverflow.com/search?q={}",
	"GitHub": "https://github.com/search?q={}",
	"Bing": "https://www.bing.com/search?q={}",
	"DuckDuckGo": "https://duckduckgo.com/?q={}",
	"Reddit": "https://www.reddit.com/search/?q={}",
	"X (Twitter)": "https://x.com/search?q={}",
}

NON_TLD_EXTENSIONS = frozenset({
	"py", "pyw", "pyc", "js", "mjs", "ts", "jsx", "tsx", "json", "txt",
	"csv", "md", "ini", "cfg", "toml", "yaml", "yml", "xml", "log", "exe",
	"dll", "msi", "bat", "cmd", "ps1", "sh", "c", "h", "cpp", "hpp", "cs",
	"java", "kt", "go", "rs", "php", "rb", "sql", "zip", "rar", "pdf",
	"doc", "docx", "xls", "xlsx", "ppt", "pptx", "mp3", "mp4", "wav",
	"png", "jpg", "jpeg", "gif", "webp", "svg", "ico", "css", "scss",
	"html", "htm", "join", "path", "smith",
})

EXPLICIT_HTTP_RE = re.compile(r"^https?://[^\s/$.?#].\S*$", re.IGNORECASE)
LOCALHOST_URL_RE = re.compile(r"^localhost(:\d{1,5})?(/.*)?$", re.IGNORECASE)
DOMAIN_URL_RE = re.compile(r"^([a-zA-Z0-9-]+\.)+([a-zA-Z]{2,24})(:\d{1,5})?([/?#].*)?$")


def is_direct_url(text):
	if not text or " " in text or "@" in text:
		return False
	if EXPLICIT_HTTP_RE.match(text):
		return True
	if LOCALHOST_URL_RE.match(text):
		return True
	match = DOMAIN_URL_RE.match(text)
	if not match:
		return False
	tld = match.group(2).lower()
	has_path = bool(match.group(3) or match.group(4))
	if not has_path and tld in NON_TLD_EXTENSIONS:
		return False
	return True


def normalize_direct_url(text):
	lower = text.lower()
	if lower.startswith(("http://", "https://")):
		return text
	if LOCALHOST_URL_RE.match(text):
		return f"http://{text}"
	return f"https://{text}"


def resolve_search_action(raw_query, selected_engine):
	query = raw_query.strip()
	if not query:
		return "empty", None, None
	lower = query.lower()
	if not lower.startswith(("http://", "https://")):
		for prefix, target_engine in ENGINE_PREFIXES.items():
			if lower.startswith(prefix):
				stripped = query[len(prefix):].strip()
				if not stripped:
					return "empty_after_prefix", target_engine, None
				if len(stripped) > 500:
					return "too_long", target_engine, None
				encoded = urllib.parse.quote_plus(stripped)
				return "search", target_engine, ENGINE_URLS[target_engine].format(encoded)
	if len(query) > 500:
		return "too_long", selected_engine, None
	if is_direct_url(query):
		return "url", None, normalize_direct_url(query)
	engine = selected_engine if selected_engine in ENGINE_URLS else "Google"
	encoded = urllib.parse.quote_plus(query)
	return "search", engine, ENGINE_URLS[engine].format(encoded)


class SmartSearchDialog(wx.Dialog):
	def __init__(self, parent, history, default_engine, on_clear_callback):
		super().__init__(parent, title="ATL Smart Search Hub", size=(560, 260), style=wx.DEFAULT_DIALOG_STYLE)
		self.history = list(history)
		self._on_clear_callback = on_clear_callback
		self.engines = list(ENGINES)

		sz = wx.BoxSizer(wx.VERTICAL)

		lbl1 = wx.StaticText(self, label="Search Query or URL (Prefixes: g:, yt:, w:, a:, so:, gh:, b:, ddg:, r:, t:, x:):")
		sz.Add(lbl1, 0, wx.ALL, 5)

		self.query_cb = wx.ComboBox(self, choices=self.history, style=wx.CB_DROPDOWN | wx.TE_PROCESS_ENTER)
		self.query_cb.SetName("Search Query or URL")
		sz.Add(self.query_cb, 0, wx.EXPAND | wx.ALL, 5)

		lbl2 = wx.StaticText(self, label="Search Engine:")
		sz.Add(lbl2, 0, wx.ALL, 5)

		self.engine_choice = wx.Choice(self, choices=self.engines)
		self.engine_choice.SetName("Search Engine")
		if default_engine in self.engines:
			self.engine_choice.SetSelection(self.engines.index(default_engine))
		else:
			self.engine_choice.SetSelection(0)
		sz.Add(self.engine_choice, 0, wx.EXPAND | wx.ALL, 5)

		btn_sz = wx.BoxSizer(wx.HORIZONTAL)
		self.btn_search = wx.Button(self, wx.ID_OK, label="Search")
		self.btn_paste = wx.Button(self, label="Paste Clipboard")
		self.btn_clear = wx.Button(self, label="Clear History")
		self.btn_cancel = wx.Button(self, wx.ID_CANCEL, label="Cancel")

		self.btn_search.SetDefault()
		self.query_cb.Bind(wx.EVT_TEXT_ENTER, self.on_enter)
		self.btn_paste.Bind(wx.EVT_BUTTON, self.on_paste)
		self.btn_clear.Bind(wx.EVT_BUTTON, self.on_clear)

		btn_sz.Add(self.btn_search, 0, wx.ALL, 5)
		btn_sz.Add(self.btn_paste, 0, wx.ALL, 5)
		btn_sz.Add(self.btn_clear, 0, wx.ALL, 5)
		btn_sz.Add(self.btn_cancel, 0, wx.ALL, 5)

		sz.Add(btn_sz, 0, wx.CENTER | wx.ALL, 8)
		self.SetSizer(sz)
		self.Fit()
		self.CenterOnScreen()
		self.query_cb.SetFocus()

	def on_enter(self, evt):
		self.EndModal(wx.ID_OK)

	def on_paste(self, evt):
		try:
			clip_text = api.getClipData()
			if isinstance(clip_text, str) and clip_text.strip():
				cleaned = clip_text.strip()
				if len(cleaned) > 500:
					tones.beep(350, 100)
					ui.message("Clipboard text exceeds 500 characters.")
					return
				self.query_cb.SetValue(cleaned)
				tones.beep(700, 60)
				ui.message("Clipboard text pasted.")
			else:
				tones.beep(350, 100)
				ui.message("Clipboard is empty.")
		except Exception:
			tones.beep(350, 100)
			ui.message("Could not read clipboard.")
		self.query_cb.SetFocus()

	def on_clear(self, evt):
		self.query_cb.Clear()
		self.query_cb.SetValue("")
		self.history.clear()
		self._on_clear_callback()
		tones.beep(500, 100)
		ui.message("Search history cleared.")
		self.query_cb.SetFocus()

	def get_query(self):
		return self.query_cb.GetValue().strip()

	def get_engine(self):
		sel = self.engine_choice.GetSelection()
		if sel == wx.NOT_FOUND or sel < 0 or sel >= len(self.engines):
			return "Google"
		return self.engines[sel]


class SearchManager:
	def __init__(self, config_store=None):
		self._store = config_store or default_store

	def _load_settings(self):
		raw = self._store.get("search_manager", {})
		if not isinstance(raw, dict):
			return {"history": [], "last_engine": "Google"}
		history = raw.get("history", [])
		clean_history = [item for item in history if isinstance(item, str) and item.strip()][:10] if isinstance(history, list) else []
		last_engine = raw.get("last_engine", "Google")
		if last_engine not in ENGINE_URLS:
			last_engine = "Google"
		return {"history": clean_history, "last_engine": last_engine}

	def _save_clear_history(self):
		def updater(data):
			sm = data.get("search_manager", {})
			if not isinstance(sm, dict):
				sm = {}
			sm["history"] = []
			data["search_manager"] = sm
			return data
		self._store.update(updater)

	def _save_query_history(self, query, engine):
		def updater(data):
			sm = data.get("search_manager", {})
			if not isinstance(sm, dict):
				sm = {}
			history = sm.get("history", [])
			if not isinstance(history, list):
				history = []
			history = [item for item in history if isinstance(item, str) and item != query]
			history.insert(0, query)
			sm["history"] = history[:10]
			sm["last_engine"] = engine if engine in ENGINE_URLS else "Google"
			data["search_manager"] = sm
			return data
		self._store.update(updater)

	def open_menu(self):
		tones.beep(850, 50)
		config = self._load_settings()
		gui.mainFrame.prePopup()
		try:
			with SmartSearchDialog(None, config["history"], config["last_engine"], self._save_clear_history) as dlg:
				if dlg.ShowModal() != wx.ID_OK:
					tones.beep(400, 50)
					ui.message("Search canceled.")
					return
				raw_query = dlg.get_query()
				selected_engine = dlg.get_engine()
				action, engine, target_url = resolve_search_action(raw_query, selected_engine)
				if action == "empty":
					tones.beep(300, 100)
					ui.message("Empty input. Search canceled.")
					return
				if action == "empty_after_prefix":
					tones.beep(300, 100)
					ui.message("Empty query after prefix.")
					return
				if action == "too_long":
					tones.beep(300, 100)
					ui.message("Search text is too long. Maximum 500 characters allowed.")
					return
				self._save_query_history(raw_query, selected_engine)
				tones.beep(950, 50)
				try:
					opened = webbrowser.open(target_url)
					if not opened:
						tones.beep(350, 120)
						ui.message("Could not open the default browser.")
						return
					if action == "url":
						ui.message("Opening direct link.")
					else:
						ui.message(f"Searching on {engine}.")
				except Exception:
					tones.beep(350, 120)
					ui.message("Failed to open the default browser.")
		finally:
			gui.mainFrame.postPopup()
