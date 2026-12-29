import copy
import json
import os
import tempfile
import threading


LEGACY_KEYS = (
	"alarms",
	"power_tasks",
	"launcher_settings",
	"search_manager",
	"stopwatch_history",
	"weather_lang",
	"weather_default_city",
	"donation_prompt_shown",
)


def _default_config_path():
	try:
		import globalVars
		config_dir = globalVars.appArgs.configPath
		if config_dir:
			return os.path.join(config_dir, "atl_productivity_suite.json")
	except Exception:
		pass
	appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
	return os.path.join(appdata, "nvda", "atl_productivity_suite.json")


class ConfigStore:
	def __init__(self, config_path=None, legacy_paths=None):
		self._lock = threading.RLock()
		self._path = config_path or _default_config_path()
		self._legacy_paths = list(legacy_paths) if legacy_paths is not None else self._discover_legacy_paths()

	def _discover_legacy_paths(self):
		paths = []
		try:
			import globalVars
			config_dir = globalVars.appArgs.configPath
			if config_dir:
				paths.append(os.path.join(config_dir, "atl_master_settings.json"))
				paths.append(os.path.join(config_dir, "addons", "atl_productivity_suite", "globalPlugins", "atl_logic", "atl_master_settings.json"))
		except Exception:
			pass
		paths.append(os.path.join(os.path.dirname(__file__), "atl_master_settings.json"))
		return paths

	@property
	def path(self):
		return self._path

	def _read_json_dict(self, path):
		if not path or not os.path.exists(path):
			return None
		try:
			with open(path, "r", encoding="utf-8") as handle:
				data = json.load(handle)
				if isinstance(data, dict):
					return data
		except Exception:
			return None
		return None

	def _write_atomic(self, data):
		parent = os.path.dirname(os.path.abspath(self._path))
		os.makedirs(parent, exist_ok=True)
		tmp_path = None
		try:
			fd, tmp_path = tempfile.mkstemp(prefix="atl_cfg_", suffix=".tmp", dir=parent)
			with os.fdopen(fd, "w", encoding="utf-8") as handle:
				json.dump(data, handle, ensure_ascii=False, indent=2)
				handle.flush()
				os.fsync(handle.fileno())
			os.replace(tmp_path, self._path)
			tmp_path = None
			return True
		except Exception:
			if tmp_path and os.path.exists(tmp_path):
				try:
					os.remove(tmp_path)
				except Exception:
					pass
			return False

	def _backup_corrupt_unlocked(self):
		if not os.path.exists(self._path):
			return
		backup_path = f"{self._path}.corrupt"
		try:
			if os.path.exists(backup_path):
				os.remove(backup_path)
			os.replace(self._path, backup_path)
		except Exception:
			pass

	def _load_unlocked(self):
		data = self._read_json_dict(self._path)
		if data is not None:
			return data
		if os.path.exists(self._path):
			self._backup_corrupt_unlocked()
			return {}
		migrated = {}
		for legacy_path in self._legacy_paths:
			legacy_data = self._read_json_dict(legacy_path)
			if not legacy_data:
				continue
			for key in LEGACY_KEYS:
				if key in legacy_data and key not in migrated:
					migrated[key] = copy.deepcopy(legacy_data[key])
		if migrated:
			self._write_atomic(migrated)
			return migrated
		return {}

	def get(self, key, default=None):
		with self._lock:
			data = self._load_unlocked()
			if key in data:
				return copy.deepcopy(data[key])
			return copy.deepcopy(default)

	def set(self, key, value):
		with self._lock:
			data = self._load_unlocked()
			data[key] = copy.deepcopy(value)
			return self._write_atomic(data)

	def update(self, updater):
		with self._lock:
			data = self._load_unlocked()
			updated = updater(copy.deepcopy(data))
			if isinstance(updated, dict):
				return self._write_atomic(updated)
			return self._write_atomic(data)


store = ConfigStore()
