import ctypes
import os
import threading
import time


class MediaPlayer:
	def __init__(self):
		self._lock = threading.Lock()
		self._active_aliases = set()
		self._mci = None
		self._init_mci()

	def _init_mci(self):
		try:
			winmm = ctypes.windll.winmm
			mci = winmm.mciSendStringW
			mci.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]
			mci.restype = ctypes.c_ulong
			self._mci = mci
		except Exception:
			self._mci = None

	def _send(self, command, buffer_size=0):
		if self._mci is None:
			return 1, ""
		if buffer_size > 0:
			buf = ctypes.create_unicode_buffer(buffer_size)
			err = self._mci(command, buf, buffer_size, None)
			return int(err), buf.value
		err = self._mci(command, None, 0, None)
		return int(err), ""

	def _close_alias(self, alias):
		self._send(f"stop {alias}")
		self._send(f"close {alias}")
		with self._lock:
			self._active_aliases.discard(alias)

	def play_file(self, file_path, duration_seconds, stop_event, loop=True):
		if self._mci is None or not file_path or not isinstance(file_path, str):
			return False
		if '"' in file_path or not os.path.isfile(file_path):
			return False
		alias = f"atl_{int(time.monotonic() * 1000)}_{threading.get_ident()}_{id(stop_event)}"
		err, _ = self._send(f'open "{file_path}" type mpegvideo alias {alias}')
		if err != 0:
			return False
		with self._lock:
			self._active_aliases.add(alias)
		try:
			play_cmd = f"play {alias} repeat" if loop else f"play {alias}"
			err, _ = self._send(play_cmd)
			if err != 0:
				return False
			deadline = time.monotonic() + max(1, duration_seconds)
			while time.monotonic() < deadline and not stop_event.is_set():
				if not loop:
					status_err, mode = self._send(f"status {alias} mode", 64)
					if status_err != 0 or mode.strip().lower() in ("stopped", "not ready"):
						break
				remaining = deadline - time.monotonic()
				if remaining <= 0:
					break
				stop_event.wait(min(0.25, remaining))
			return True
		finally:
			self._close_alias(alias)

	def stop_all(self):
		with self._lock:
			aliases = list(self._active_aliases)
		for alias in aliases:
			self._send(f"stop {alias}")
			self._send(f"close {alias}")
		with self._lock:
			self._active_aliases.difference_update(aliases)


player = MediaPlayer()
