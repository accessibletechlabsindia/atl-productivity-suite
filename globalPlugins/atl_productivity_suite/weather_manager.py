import json
import threading
import urllib.parse
import urllib.request
from datetime import datetime
import gui
import tones
import ui
import wx

from .config_store import store as default_store
from .stopwatch_manager import ReportDialog


USER_AGENT = "ATL-Productivity-Suite/2.2.0"

WMO_CODES = {
	0: {"en": "Clear sky", "hi": "बिल्कुल साफ़"},
	1: {"en": "Mainly clear", "hi": "मुख्य रूप से साफ़"},
	2: {"en": "Partly cloudy", "hi": "आंशिक रूप से बादल"},
	3: {"en": "Overcast", "hi": "बादलों से घिरा हुआ"},
	45: {"en": "Fog", "hi": "कोहरा"},
	48: {"en": "Depositing rime fog", "hi": "घना कोहरा"},
	51: {"en": "Light drizzle", "hi": "हल्की बूंदाबांदी"},
	53: {"en": "Moderate drizzle", "hi": "मध्यम बूंदाबांदी"},
	55: {"en": "Dense drizzle", "hi": "घनी बूंदाबांदी"},
	56: {"en": "Light freezing drizzle", "hi": "हल्की जमी हुई बूंदाबांदी"},
	57: {"en": "Dense freezing drizzle", "hi": "घनी जमी हुई बूंदाबांदी"},
	61: {"en": "Slight rain", "hi": "हल्की बारिश"},
	63: {"en": "Moderate rain", "hi": "मध्यम बारिश"},
	65: {"en": "Heavy rain", "hi": "भारी बारिश"},
	66: {"en": "Light freezing rain", "hi": "हल्की बर्फीली बारिश"},
	67: {"en": "Heavy freezing rain", "hi": "भारी बर्फीली बारिश"},
	71: {"en": "Slight snow fall", "hi": "हल्की बर्फबारी"},
	73: {"en": "Moderate snow fall", "hi": "मध्यम बर्फबारी"},
	75: {"en": "Heavy snow fall", "hi": "भारी बर्फबारी"},
	77: {"en": "Snow grains", "hi": "बर्फ के कण"},
	80: {"en": "Slight rain showers", "hi": "हल्की बारिश की बौछारें"},
	81: {"en": "Moderate rain showers", "hi": "मध्यम बारिश की बौछारें"},
	82: {"en": "Violent rain showers", "hi": "भयंकर बारिश की बौछारें"},
	85: {"en": "Slight snow showers", "hi": "हल्की बर्फ की बौछारें"},
	86: {"en": "Heavy snow showers", "hi": "भारी बर्फ की बौछारें"},
	95: {"en": "Thunderstorm", "hi": "आंधी-तूफान"},
	96: {"en": "Thunderstorm with light hail", "hi": "हल्की ओलावृष्टि के साथ तूफान"},
	99: {"en": "Thunderstorm with heavy hail", "hi": "भारी ओलावृष्टि के साथ तूफान"},
}

METRIC_NAMES = {
	"temperature_2m": {"en": "Temperature", "hi": "तापमान"},
	"relative_humidity_2m": {"en": "Humidity", "hi": "हवा में नमी"},
	"apparent_temperature": {"en": "Feels Like", "hi": "महसूस होने वाला तापमान"},
	"precipitation": {"en": "Precipitation", "hi": "वर्षा"},
	"rain": {"en": "Rain", "hi": "बारिश"},
	"showers": {"en": "Showers", "hi": "बौछारें"},
	"snowfall": {"en": "Snowfall", "hi": "बर्फबारी"},
	"cloud_cover": {"en": "Cloud Cover", "hi": "बादलों का आवरण"},
	"pressure_msl": {"en": "Sea Level Pressure", "hi": "समुद्र तल का दबाव"},
	"surface_pressure": {"en": "Surface Pressure", "hi": "सतही वायुदाब"},
	"wind_speed_10m": {"en": "Wind Speed", "hi": "हवा की गति"},
	"wind_direction_10m": {"en": "Wind Direction", "hi": "हवा की दिशा"},
	"wind_gusts_10m": {"en": "Wind Gusts", "hi": "हवा के झोंके"},
	"is_day": {"en": "Time of Day", "hi": "दिन का समय"},
	"sunrise": {"en": "Sunrise", "hi": "सूर्योदय"},
	"sunset": {"en": "Sunset", "hi": "सूर्यास्त"},
	"uv_index_max": {"en": "Max UV Index", "hi": "अधिकतम यूवी इंडेक्स"},
	"precipitation_probability_max": {"en": "Precipitation Probability", "hi": "बारिश की संभावना"},
}

MESSAGES = {
	"en": {
		"checking": "Checking weather, please wait...",
		"no_default": "No default city set. Please set your city in the ATL Smart Weather menu.",
		"network_error": "Network error while contacting the weather service. Please check your internet connection.",
		"city_not_found": "Could not find location data for {city}.",
		"weather_failed": "Failed to retrieve weather data from the server.",
		"not_available": "N/A",
		"city_removed": "Default city removed successfully.",
		"city_saved": "Default city successfully set to {city}.",
		"lang_saved": "Language successfully changed to {lang}.",
		"day": "Day",
		"night": "Night",
		"header": "Weather report for {city}, {region}, {country}",
		"condition": "Condition: {cond}",
		"unknown_cond": "Unknown condition",
		"invalid_city": "Could not find {city}. Default city was not updated.",
		"validating_city": "Verifying city location, please wait...",
		"report_title": "Weather Report - {city}",
		"success_title": "Success",
		"select_loc_prompt": "Multiple locations found. Select your city:",
		"select_loc_title": "Select Location",
		"search_prompt": "Enter city name to check weather:",
		"search_title": "Search Weather",
		"manage_city_prompt": "Manage your default city:",
		"manage_city_title": "Default City Settings",
		"change_city_opt": "Change Default City (Current: {city})",
		"delete_city_opt": "Delete Default City",
		"set_city_prompt": "Enter your default city name:",
		"set_city_title": "Set Default City",
		"confirm_city_prompt": "Select your exact default city:",
		"confirm_city_title": "Confirm Default City",
		"lang_prompt": "Select your preferred language for weather reports:",
		"lang_title": "Language Settings",
		"menu_prompt": "Select ATL Smart Weather Action:",
		"menu_title": "ATL Smart Weather Assistant",
		"menu_default": "1. Check Weather for Default City",
		"menu_search": "2. Search Weather for Any City",
		"menu_city": "3. Manage Default City",
		"menu_lang": "4. Change Voice Language (English / Hindi)",
	},
	"hi": {
		"checking": "मौसम की जानकारी ली जा रही है, कृपया प्रतीक्षा करें...",
		"no_default": "कोई डिफ़ॉल्ट शहर सेट नहीं है। कृपया ATL Smart Weather मेनू में अपना शहर सेट करें।",
		"network_error": "मौसम सेवा से जुड़ते समय नेटवर्क त्रुटि हुई। कृपया अपना इंटरनेट कनेक्शन जाँचें।",
		"city_not_found": "{city} के लिए स्थान डेटा नहीं मिला।",
		"weather_failed": "सर्वर से मौसम डेटा प्राप्त करने में विफल।",
		"not_available": "उपलब्ध नहीं",
		"city_removed": "डिफ़ॉल्ट शहर सफलतापूर्वक हटाया गया।",
		"city_saved": "डिफ़ॉल्ट शहर सफलतापूर्वक {city} सेट किया गया।",
		"lang_saved": "भाषा सफलतापूर्वक {lang} में बदली गई।",
		"day": "दिन",
		"night": "रात",
		"header": "{city}, {region}, {country} की मौसम रिपोर्ट",
		"condition": "स्थिति: {cond}",
		"unknown_cond": "अज्ञात स्थिति",
		"invalid_city": "{city} नहीं मिला। डिफ़ॉल्ट शहर नहीं बदला गया।",
		"validating_city": "शहर की जाँच की जा रही है, कृपया प्रतीक्षा करें...",
		"report_title": "मौसम रिपोर्ट - {city}",
		"success_title": "सफलता",
		"select_loc_prompt": "कई स्थान मिले। अपना शहर चुनें:",
		"select_loc_title": "स्थान चुनें",
		"search_prompt": "मौसम देखने के लिए शहर का नाम लिखें:",
		"search_title": "मौसम खोजें",
		"manage_city_prompt": "अपना डिफ़ॉल्ट शहर प्रबंधित करें:",
		"manage_city_title": "डिफ़ॉल्ट शहर सेटिंग्स",
		"change_city_opt": "डिफ़ॉल्ट शहर बदलें (वर्तमान: {city})",
		"delete_city_opt": "डिफ़ॉल्ट शहर हटाएँ",
		"set_city_prompt": "अपना डिफ़ॉल्ट शहर नाम लिखें:",
		"set_city_title": "डिफ़ॉल्ट शहर सेट करें",
		"confirm_city_prompt": "अपना सही डिफ़ॉल्ट शहर चुनें:",
		"confirm_city_title": "डिफ़ॉल्ट शहर की पुष्टि करें",
		"lang_prompt": "मौसम रिपोर्ट के लिए अपनी पसंदीदा भाषा चुनें:",
		"lang_title": "भाषा सेटिंग्स",
		"menu_prompt": "ATL Smart Weather विकल्प चुनें:",
		"menu_title": "ATL Smart Weather सहायक",
		"menu_default": "1. डिफ़ॉल्ट शहर का मौसम देखें",
		"menu_search": "2. किसी भी शहर का मौसम खोजें",
		"menu_city": "3. डिफ़ॉल्ट शहर प्रबंधित करें",
		"menu_lang": "4. भाषा बदलें (English / Hindi)",
	},
}

DIRS_EN = ("North", "North-East", "East", "South-East", "South", "South-West", "West", "North-West", "North")
DIRS_HI = ("उत्तर", "उत्तर-पूर्व", "पूर्व", "दक्षिण-पूर्व", "दक्षिण", "दक्षिण-पश्चिम", "पश्चिम", "उत्तर-पश्चिम", "उत्तर")


def detect_default_language():
	try:
		import languageHandler
		lang = languageHandler.getLanguage() or ""
		if lang.lower().startswith("hi"):
			return "Hindi"
	except Exception:
		pass
	return "English"


def wind_direction_label(degree, lang_key):
	if degree is None:
		return MESSAGES[lang_key]["not_available"]
	try:
		idx = int(round((float(degree) % 360) / 45))
	except (ValueError, TypeError):
		return MESSAGES[lang_key]["not_available"]
	dirs = DIRS_HI if lang_key == "hi" else DIRS_EN
	return dirs[idx]


def format_iso_time(iso_time_str):
	try:
		dt = datetime.strptime(iso_time_str, "%Y-%m-%dT%H:%M")
		return dt.strftime("%I:%M %p")
	except Exception:
		return str(iso_time_str)


def format_weather_lines(loc, payload, lang):
	l_key = "hi" if lang == "Hindi" else "en"
	t = MESSAGES[l_key]
	current = payload.get("current", {}) if isinstance(payload, dict) else {}
	c_units = payload.get("current_units", {}) if isinstance(payload, dict) else {}
	daily = payload.get("daily", {}) if isinstance(payload, dict) else {}
	d_units = payload.get("daily_units", {}) if isinstance(payload, dict) else {}
	report_lines = [t["header"].format(city=loc["city"], region=loc["region"], country=loc["country"]) + ":"]
	code = current.get("weather_code")
	if code is not None:
		cond = WMO_CODES.get(code, {"en": t["unknown_cond"], "hi": t["unknown_cond"]})[l_key]
		report_lines.append(t["condition"].format(cond=cond))
	for key, val in current.items():
		if key in ("time", "interval", "weather_code"):
			continue
		metric_name = METRIC_NAMES.get(key, {}).get(l_key, key.replace("_", " ").title())
		unit = c_units.get(key, "")
		if val is None:
			display_val = t["not_available"]
			unit = ""
		elif key == "is_day":
			display_val = t["day"] if val == 1 else t["night"]
			unit = ""
		elif key == "wind_direction_10m":
			display_val = wind_direction_label(val, l_key)
			unit = ""
		else:
			display_val = val
		report_lines.append(f"{metric_name}: {display_val} {unit}".strip())
	if isinstance(daily, dict):
		for key, val_list in daily.items():
			if key == "time":
				continue
			raw_val = val_list[0] if isinstance(val_list, list) and val_list else None
			metric_name = METRIC_NAMES.get(key, {}).get(l_key, key.replace("_", " ").title())
			unit = d_units.get(key, "")
			if raw_val is None:
				display_val = t["not_available"]
				unit = ""
			elif key in ("sunrise", "sunset"):
				display_val = format_iso_time(raw_val)
				unit = ""
			else:
				display_val = raw_val
			report_lines.append(f"{metric_name}: {display_val} {unit}".strip())
	return report_lines


def format_weather_report(loc, payload, lang):
	return ". ".join(format_weather_lines(loc, payload, lang))


class WeatherManager:
	def __init__(self, config_store=None):
		self._store = config_store or default_store
		self.lang = detect_default_language()
		self.default_city = ""
		self.default_location = None
		self._load_config()

	def _lang_key(self):
		return "hi" if self.lang == "Hindi" else "en"

	def _msg(self, key, **kwargs):
		return MESSAGES[self._lang_key()][key].format(**kwargs)

	def _load_config(self):
		saved_lang = self._store.get("weather_lang")
		if saved_lang in ("English", "Hindi"):
			self.lang = saved_lang
		saved_city = self._store.get("weather_default_city", "")
		if isinstance(saved_city, str):
			self.default_city = saved_city.strip()
		saved_loc = self._store.get("weather_default_location")
		if isinstance(saved_loc, dict) and "lat" in saved_loc and "lon" in saved_loc:
			self.default_location = saved_loc

	def _save_config(self):
		def updater(data):
			data["weather_lang"] = self.lang
			data["weather_default_city"] = self.default_city
			if self.default_location is not None:
				data["weather_default_location"] = self.default_location
			else:
				data.pop("weather_default_location", None)
			return data
		self._store.update(updater)

	def _search_locations(self, city_name, count=5):
		safe_city = urllib.parse.quote_plus(city_name)
		url = f"https://geocoding-api.open-meteo.com/v1/search?name={safe_city}&count={count}&language=en&format=json"
		req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
		try:
			with urllib.request.urlopen(req, timeout=10) as response:
				data = json.loads(response.read().decode("utf-8"))
		except Exception:
			return None, "network_error"
		results = []
		raw_results = data.get("results", []) if isinstance(data, dict) else []
		for res in raw_results:
			if not isinstance(res, dict) or "latitude" not in res or "longitude" not in res:
				continue
			results.append({
				"lat": res["latitude"],
				"lon": res["longitude"],
				"city": res.get("name", city_name),
				"region": res.get("admin1", "Unknown Region"),
				"country": res.get("country", "Unknown Country"),
			})
		if not results:
			return [], "city_not_found"
		return results, None

	def _get_weather_data(self, loc):
		url = (
			f"https://api.open-meteo.com/v1/forecast"
			f"?latitude={loc['lat']}&longitude={loc['lon']}"
			f"&current=temperature_2m,relative_humidity_2m,apparent_temperature,is_day,"
			f"precipitation,rain,showers,snowfall,weather_code,cloud_cover,pressure_msl,"
			f"surface_pressure,wind_speed_10m,wind_direction_10m,wind_gusts_10m"
			f"&daily=sunrise,sunset,uv_index_max,precipitation_probability_max&timezone=auto"
		)
		req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
		try:
			with urllib.request.urlopen(req, timeout=15) as response:
				payload = json.loads(response.read().decode("utf-8"))
			if not isinstance(payload, dict) or "current" not in payload:
				return None
			return format_weather_lines(loc, payload, self.lang)
		except Exception:
			return None

	def _pick_location_and_fetch(self, matches, show_dialog):
		if len(matches) == 1:
			self._fetch_and_present(matches[0], show_dialog)
			return
		labels = [f"{loc['city']}, {loc['region']}, {loc['country']}" for loc in matches]
		gui.mainFrame.prePopup()
		try:
			with wx.SingleChoiceDialog(None, self._msg("select_loc_prompt"), self._msg("select_loc_title"), labels) as dlg:
				if dlg.ShowModal() == wx.ID_OK:
					selected = matches[dlg.GetSelection()]
					threading.Thread(target=self._fetch_and_present, args=(selected, show_dialog), daemon=True).start()
		finally:
			gui.mainFrame.postPopup()

	def _fetch_and_present(self, loc, show_dialog):
		lines = self._get_weather_data(loc)
		if not lines:
			wx.CallAfter(tones.beep, 400, 150)
			wx.CallAfter(ui.message, self._msg("weather_failed"))
			return
		wx.CallAfter(tones.beep, 1000, 150)
		if show_dialog:
			wx.CallAfter(self._show_report_dialog, loc["city"], lines)
		else:
			wx.CallAfter(ui.message, ". ".join(lines))

	def _show_report_dialog(self, city, lines):
		gui.mainFrame.prePopup()
		try:
			with ReportDialog(None, self._msg("report_title", city=city), "\n".join(lines)) as dlg:
				dlg.ShowModal()
		finally:
			gui.mainFrame.postPopup()

	def check_default_weather(self, is_shortcut=False):
		if not self.default_city:
			wx.CallAfter(tones.beep, 400, 150)
			wx.CallAfter(ui.message, self._msg("no_default"))
			return
		show_dialog = not is_shortcut

		def worker():
			wx.CallAfter(tones.beep, 800, 100)
			wx.CallAfter(ui.message, self._msg("checking"))
			if self.default_location is not None and self.default_location.get("query", self.default_city).lower() == self.default_city.lower():
				self._fetch_and_present(self.default_location, show_dialog)
				return
			matches, err = self._search_locations(self.default_city, count=1)
			if err == "network_error":
				wx.CallAfter(tones.beep, 400, 150)
				wx.CallAfter(ui.message, self._msg("network_error"))
				return
			if err or not matches:
				wx.CallAfter(tones.beep, 400, 150)
				wx.CallAfter(ui.message, self._msg("city_not_found", city=self.default_city))
				return
			self._fetch_and_present(matches[0], show_dialog)

		threading.Thread(target=worker, daemon=True).start()

	def search_weather(self):
		gui.mainFrame.prePopup()
		try:
			with wx.TextEntryDialog(None, self._msg("search_prompt"), self._msg("search_title")) as dlg:
				if dlg.ShowModal() != wx.ID_OK:
					return
				city = dlg.GetValue().strip()
		finally:
			gui.mainFrame.postPopup()
		if not city:
			return

		def worker():
			wx.CallAfter(tones.beep, 800, 100)
			wx.CallAfter(ui.message, self._msg("checking"))
			matches, err = self._search_locations(city, count=5)
			if err == "network_error":
				wx.CallAfter(tones.beep, 400, 150)
				wx.CallAfter(ui.message, self._msg("network_error"))
				return
			if err or not matches:
				wx.CallAfter(tones.beep, 400, 150)
				wx.CallAfter(ui.message, self._msg("city_not_found", city=city))
				return
			if len(matches) == 1:
				self._fetch_and_present(matches[0], True)
			else:
				wx.CallAfter(self._pick_location_and_fetch, matches, True)

		threading.Thread(target=worker, daemon=True).start()

	def manage_default_city(self):
		if self.default_city:
			opts = [self._msg("change_city_opt", city=self.default_city), self._msg("delete_city_opt")]
			gui.mainFrame.prePopup()
			try:
				with wx.SingleChoiceDialog(None, self._msg("manage_city_prompt"), self._msg("manage_city_title"), opts) as dlg:
					if dlg.ShowModal() == wx.ID_OK:
						sel = dlg.GetSelection()
						if sel == 0:
							wx.CallAfter(self._set_default_city_dialog)
						elif sel == 1:
							self.default_city = ""
							self.default_location = None
							self._save_config()
							tones.beep(500, 100)
							wx.MessageBox(self._msg("city_removed"), self._msg("success_title"), wx.OK | wx.ICON_INFORMATION)
			finally:
				gui.mainFrame.postPopup()
		else:
			self._set_default_city_dialog()

	def _set_default_city_dialog(self):
		gui.mainFrame.prePopup()
		try:
			with wx.TextEntryDialog(None, self._msg("set_city_prompt"), self._msg("set_city_title"), self.default_city) as dlg:
				if dlg.ShowModal() != wx.ID_OK:
					return
				city = dlg.GetValue().strip()
		finally:
			gui.mainFrame.postPopup()
		if not city:
			return

		def validate_worker():
			wx.CallAfter(ui.message, self._msg("validating_city"))
			matches, err = self._search_locations(city, count=5)
			if err == "network_error":
				wx.CallAfter(tones.beep, 400, 150)
				wx.CallAfter(ui.message, self._msg("network_error"))
				return
			if err or not matches:
				wx.CallAfter(tones.beep, 400, 150)
				wx.CallAfter(ui.message, self._msg("invalid_city", city=city))
				return
			if len(matches) == 1:
				wx.CallAfter(self._apply_default_location, matches[0])
			else:
				wx.CallAfter(self._select_default_location, matches)

		threading.Thread(target=validate_worker, daemon=True).start()

	def _select_default_location(self, matches):
		labels = [f"{loc['city']}, {loc['region']}, {loc['country']}" for loc in matches]
		gui.mainFrame.prePopup()
		try:
			with wx.SingleChoiceDialog(None, self._msg("confirm_city_prompt"), self._msg("confirm_city_title"), labels) as dlg:
				if dlg.ShowModal() == wx.ID_OK:
					self._apply_default_location(matches[dlg.GetSelection()])
		finally:
			gui.mainFrame.postPopup()

	def _apply_default_location(self, loc):
		stored = dict(loc)
		stored["query"] = loc["city"]
		self.default_city = loc["city"]
		self.default_location = stored
		self._save_config()
		tones.beep(600, 100)
		gui.mainFrame.prePopup()
		try:
			wx.MessageBox(self._msg("city_saved", city=self.default_city), self._msg("success_title"), wx.OK | wx.ICON_INFORMATION)
		finally:
			gui.mainFrame.postPopup()

	def change_language(self):
		opts = ["English", "Hindi"]
		gui.mainFrame.prePopup()
		try:
			with wx.SingleChoiceDialog(None, self._msg("lang_prompt"), self._msg("lang_title"), opts) as dlg:
				if self.lang in opts:
					dlg.SetSelection(opts.index(self.lang))
				if dlg.ShowModal() == wx.ID_OK:
					self.lang = opts[dlg.GetSelection()]
					self._save_config()
					tones.beep(600, 100)
					wx.MessageBox(self._msg("lang_saved", lang=self.lang), self._msg("success_title"), wx.OK | wx.ICON_INFORMATION)
		finally:
			gui.mainFrame.postPopup()

	def open_menu(self):
		opts = [
			self._msg("menu_default"),
			self._msg("menu_search"),
			self._msg("menu_city"),
			self._msg("menu_lang"),
		]
		gui.mainFrame.prePopup()
		try:
			with wx.SingleChoiceDialog(None, self._msg("menu_prompt"), self._msg("menu_title"), opts) as dlg:
				if dlg.ShowModal() == wx.ID_OK:
					sel = dlg.GetSelection()
					if sel == 0:
						self.check_default_weather(is_shortcut=False)
					elif sel == 1:
						wx.CallAfter(self.search_weather)
					elif sel == 2:
						wx.CallAfter(self.manage_default_city)
					elif sel == 3:
						wx.CallAfter(self.change_language)
		finally:
			gui.mainFrame.postPopup()
