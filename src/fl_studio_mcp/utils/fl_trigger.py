"""FL Studio trigger utility for Piano Roll script execution.

This module handles sending keystrokes to FL Studio to trigger the
ComposeWithLLM Piano Roll script, which processes JSON note requests.
"""

from __future__ import annotations

import ntpath
import platform
import subprocess
import time
from typing import Callable

# Delay after triggering to allow FL Studio to process
TRIGGER_DELAY = 2.0

# Executable names that own a genuine FL Studio window on Windows
FL_STUDIO_WINDOWS_PROCESSES = ("fl64.exe", "fl.exe")

# How long to wait for FL Studio to take focus before giving up
FOCUS_TIMEOUT = 1.0


class FLStudioTrigger:
    """Handles triggering FL Studio's Piano Roll script via keystrokes.

    The trigger sends Cmd+Opt+Y (macOS) or Ctrl+Alt+Y (Windows) to FL Studio,
    which executes the ComposeWithLLM.pyscript to process pending JSON requests.
    """

    def __init__(self) -> None:
        self._system = platform.system()
        self._trigger_func: Callable[[], bool] | None = None
        self._setup_trigger()

    def _setup_trigger(self) -> None:
        """Set up the appropriate trigger method for the current platform."""
        if self._system == "Darwin":
            self._trigger_func = self._trigger_macos
        elif self._system == "Windows":
            self._trigger_func = self._trigger_windows
        else:
            self._trigger_func = None

    def _trigger_macos(self) -> bool:
        """Trigger FL Studio on macOS using osascript."""
        try:
            # Use osascript to send keystroke to FL Studio
            script = '''
            tell application "FL Studio"
                activate
            end tell
            delay 0.3
            tell application "System Events"
                keystroke "y" using {command down, option down}
            end tell
            '''
            subprocess.run(
                ["osascript", "-e", script],
                capture_output=True,
                timeout=10,
            )
            return True
        except subprocess.TimeoutExpired:
            return False
        except Exception:
            # Fallback to pynput
            return self._trigger_macos_pynput()

    def _trigger_macos_pynput(self) -> bool:
        """Trigger FL Studio on macOS using pynput."""
        try:
            from pynput.keyboard import Controller, Key

            keyboard = Controller()

            # Focus FL Studio first
            subprocess.run(
                ["osascript", "-e", 'tell application "FL Studio" to activate'],
                capture_output=True,
                timeout=5,
            )
            time.sleep(0.3)

            # Send Cmd+Opt+Y
            keyboard.press(Key.cmd)
            keyboard.press(Key.alt)
            keyboard.press("y")
            keyboard.release("y")
            keyboard.release(Key.alt)
            keyboard.release(Key.cmd)

            return True
        except Exception:
            return False

    def _get_window_process_windows(self, hwnd: int) -> tuple[int, str]:
        """Get the ID and lowercase executable name of a window's process.

        Args:
            hwnd: Window handle.

        Returns:
            (process_id, executable_name). The name is empty if the process
            can't be queried.
        """
        import ctypes
        from ctypes import wintypes

        # Private DLL instances so the signatures set here don't affect other users.
        user32 = ctypes.WinDLL("user32")
        kernel32 = ctypes.WinDLL("kernel32")
        user32.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND,
            ctypes.POINTER(wintypes.DWORD),
        ]
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD),
        ]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not handle:
            return pid.value, ""
        try:
            buffer = ctypes.create_unicode_buffer(32768)
            size = wintypes.DWORD(len(buffer))
            if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                return pid.value, ""
            return pid.value, ntpath.basename(buffer.value).lower()
        finally:
            kernel32.CloseHandle(handle)

    def _focus_fl_studio_windows(self) -> bool:
        """Bring the FL Studio window to the foreground on Windows.

        The keystroke that triggers the ComposeWithLLM script is delivered to
        whichever window has focus, so FL Studio must be foregrounded first
        (mirroring the ``activate`` step used on macOS). Other applications can
        have "FL Studio" in their title (browser or terminal tabs), so the
        window must also belong to an FL Studio process. Uses only ctypes so no
        extra dependency is required.

        Returns:
            True if an FL Studio window was found and now has focus, else False.
        """
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32

            found = {"hwnd": None, "pid": None}

            EnumWindowsProc = ctypes.WINFUNCTYPE(
                ctypes.c_bool, wintypes.HWND, wintypes.LPARAM
            )

            def _enum(hwnd, _lparam):
                if not user32.IsWindowVisible(hwnd):
                    return True
                length = user32.GetWindowTextLengthW(hwnd)
                if length == 0:
                    return True
                buffer = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buffer, length + 1)
                # FL Studio's main window title contains "FL Studio"
                if "FL Studio" not in buffer.value:
                    return True
                pid, process_name = self._get_window_process_windows(hwnd)
                if process_name in FL_STUDIO_WINDOWS_PROCESSES:
                    found["hwnd"] = hwnd
                    found["pid"] = pid
                    return False  # stop enumerating
                return True

            user32.EnumWindows(EnumWindowsProc(_enum), 0)

            hwnd = found["hwnd"]
            if not hwnd:
                return False

            # Restore if minimized, then foreground it.
            SW_RESTORE = 9
            user32.ShowWindow(hwnd, SW_RESTORE)

            # Windows normally forbids a background process from stealing focus.
            # Tapping ALT unlocks SetForegroundWindow for this call.
            VK_MENU = 0x12
            KEYEVENTF_KEYUP = 0x0002
            user32.keybd_event(VK_MENU, 0, 0, 0)
            user32.SetForegroundWindow(hwnd)
            user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0)

            # Windows can refuse the focus change, so confirm it happened. Any
            # FL Studio window counts, e.g. a dialog or a detached plugin.
            deadline = time.monotonic() + FOCUS_TIMEOUT
            while True:
                foreground = user32.GetForegroundWindow()
                if foreground and self._get_window_process_windows(foreground)[0] == found["pid"]:
                    return True
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)
        except Exception:
            return False

    def _trigger_windows(self) -> bool:
        """Trigger FL Studio on Windows using pynput.

        Foregrounds FL Studio first so the Ctrl+Alt+Y hotkey actually reaches
        it; returns False without sending any keys (so the caller reports a
        failure) if the FL Studio window can't be found or focused.
        """
        try:
            from pynput.keyboard import Controller, Key

            if not self._focus_fl_studio_windows():
                return False

            # Give FL Studio a moment to accept focus before the keystroke.
            time.sleep(0.3)

            keyboard = Controller()

            # Send Ctrl+Alt+Y
            keyboard.press(Key.ctrl)
            keyboard.press(Key.alt)
            keyboard.press("y")
            keyboard.release("y")
            keyboard.release(Key.alt)
            keyboard.release(Key.ctrl)

            return True
        except Exception:
            return False

    def trigger(self, delay: float = TRIGGER_DELAY) -> bool:
        """Trigger FL Studio to execute the Piano Roll script.

        Args:
            delay: Seconds to wait after triggering for FL Studio to process.

        Returns:
            True if the trigger was sent successfully, False otherwise.
        """
        if self._trigger_func is None:
            return False

        success = self._trigger_func()
        if success and delay > 0:
            time.sleep(delay)

        return success

    @property
    def is_supported(self) -> bool:
        """Check if triggering is supported on this platform."""
        return self._trigger_func is not None

    @property
    def platform(self) -> str:
        """Get the current platform name."""
        return self._system

    @property
    def keystroke(self) -> str:
        """Get the keystroke used for this platform."""
        if self._system == "Darwin":
            return "Cmd+Opt+Y"
        elif self._system == "Windows":
            return "Ctrl+Alt+Y"
        return "Unknown"


# Global trigger instance
_trigger: FLStudioTrigger | None = None


def get_trigger() -> FLStudioTrigger:
    """Get the global FL Studio trigger instance."""
    global _trigger
    if _trigger is None:
        _trigger = FLStudioTrigger()
    return _trigger


def trigger_fl_studio(delay: float = TRIGGER_DELAY) -> bool:
    """Convenience function to trigger FL Studio.

    Args:
        delay: Seconds to wait after triggering.

    Returns:
        True if successful, False otherwise.
    """
    return get_trigger().trigger(delay)
