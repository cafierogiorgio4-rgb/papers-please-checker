"""Finds the game window and takes pictures of it (Windows only)."""
import ctypes
from ctypes import wintypes

from PIL import ImageGrab

from layout import NATIVE_H, NATIVE_W

WINDOW_TITLE = 'PapersPlease'
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
WDA_EXCLUDEFROMCAPTURE = 0x11           # Windows 10 2004 and later

user32 = ctypes.WinDLL('user32', use_last_error=True)
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND
user32.IsIconic.argtypes = [wintypes.HWND]
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                ctypes.POINTER(wintypes.DWORD)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = wintypes.HANDLE
ERROR_ALREADY_EXISTS = 183


def first_instance():
    """False if the checker is already running. Windows frees the name when the program ends."""
    return bool(kernel32.CreateMutexW(None, False, 'PapersPleaseDocumentChecker')) \
        and ctypes.get_last_error() != ERROR_ALREADY_EXISTS


def use_real_pixels():
    """Without this, Windows display scaling would crop and blur the captures."""
    try:
        ctypes.WinDLL('shcore').SetProcessDpiAwareness(2)
    except OSError:
        user32.SetProcessDPIAware()


def find_window():
    return user32.FindWindowW(None, WINDOW_TITLE)


def window_exe(hwnd):
    """Path of the program that owns the window, or None."""
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    process = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not process:
        return None
    try:
        path, size = ctypes.create_unicode_buffer(32768), wintypes.DWORD(32768)
        ok = kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size))
        return path.value if ok else None
    finally:
        kernel32.CloseHandle(process)


def grab(hwnd):
    """Picture of the window's contents, or None if it is minimised or too small."""
    if user32.IsIconic(hwnd):
        return None
    rect, corner = wintypes.RECT(), wintypes.POINT(0, 0)
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)) or not user32.ClientToScreen(hwnd, ctypes.byref(corner)):
        return None
    if rect.right < NATIVE_W or rect.bottom < NATIVE_H:
        return None
    x, y = corner.x, corner.y
    return ImageGrab.grab((x, y, x + rect.right, y + rect.bottom), all_screens=True)


def hide_from_captures(widget_id):
    """Keep our own window out of the pictures, so it may sit on top of the desk."""
    root = user32.GetAncestor(widget_id, 2)
    return bool(user32.SetWindowDisplayAffinity(root, WDA_EXCLUDEFROMCAPTURE))
