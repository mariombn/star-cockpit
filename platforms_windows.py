"""Detecção da janela, leitura do HUD e envio de scancodes em Windows nativo."""
import ctypes as ct
from ctypes import wintypes as wt
from pathlib import Path, PureWindowsPath
from PIL import ImageGrab

user = ct.WinDLL('user32', use_last_error=True)
kernel = ct.WinDLL('kernel32', use_last_error=True)
user.GetForegroundWindow.restype = wt.HWND
user.GetWindowThreadProcessId.argtypes = (wt.HWND, ct.POINTER(wt.DWORD))
kernel.OpenProcess.argtypes = (wt.DWORD, wt.BOOL, wt.DWORD)
kernel.OpenProcess.restype = wt.HANDLE
kernel.QueryFullProcessImageNameW.argtypes = (wt.HANDLE, wt.DWORD, wt.LPWSTR, ct.POINTER(wt.DWORD))
kernel.CloseHandle.argtypes = (wt.HANDLE,)
user.GetClientRect.argtypes = (wt.HWND, ct.POINTER(wt.RECT))
user.ClientToScreen.argtypes = (wt.HWND, ct.POINTER(wt.POINT))
try:
    user.SetProcessDpiAwarenessContext(ct.c_void_p(-4))
except AttributeError:
    user.SetProcessDPIAware()


def foreground_game():
    hwnd = user.GetForegroundWindow()
    pid = wt.DWORD()
    if not hwnd or not user.GetWindowThreadProcessId(hwnd, ct.byref(pid)):
        return None
    handle = kernel.OpenProcess(0x1000, False, pid.value)
    if not handle:
        return None
    try:
        size = wt.DWORD(32768)
        path = ct.create_unicode_buffer(size.value)
        if kernel.QueryFullProcessImageNameW(handle, 0, path, ct.byref(size)):
            if PureWindowsPath(path.value).name.lower() == 'starcitizen.exe':
                return hwnd, Path(path.value)
    finally:
        kernel.CloseHandle(handle)
    return None


def game_window():
    found = foreground_game()
    return found[0] if found else None


def game_live_directory():
    found = foreground_game()
    if found:
        return found[1].parent.parent
    return None


def in_focus():
    return game_window() is not None


def capture_hud(region):
    hwnd = game_window()
    rect, origin = wt.RECT(), wt.POINT()
    if not hwnd or not user.GetClientRect(hwnd, ct.byref(rect)) or not user.ClientToScreen(hwnd, ct.byref(origin)):
        return None
    if rect.right < 480 or rect.bottom < 270:
        return None
    x, y, w, h = region(rect.right, rect.bottom)
    x, y = x + origin.x, y + origin.y
    image = ImageGrab.grab((x, y, x+w, y+h), all_screens=True)
    return (image, rect.bottom) if user.GetForegroundWindow() == hwnd else None


class KeyInput(ct.Structure):
    _fields_ = [('vk', wt.WORD), ('scan', wt.WORD), ('flags', wt.DWORD),
                ('time', wt.DWORD), ('extra', ct.c_size_t)]


class MouseInput(ct.Structure):
    _fields_ = [('x', wt.LONG), ('y', wt.LONG), ('data', wt.DWORD),
                ('flags', wt.DWORD), ('time', wt.DWORD), ('extra', ct.c_size_t)]


class Payload(ct.Union):
    _fields_ = [('key', KeyInput), ('mouse', MouseInput)]


class Input(ct.Structure):
    _fields_ = [('kind', wt.DWORD), ('payload', Payload)]


user.SendInput.argtypes = (wt.UINT, ct.POINTER(Input), ct.c_int)
user.SendInput.restype = wt.UINT
VK = {'LEFTCTRL': 0xa2, 'RIGHTCTRL': 0xa3, 'LEFTALT': 0xa4, 'RIGHTALT': 0xa5,
      'LEFTSHIFT': 0xa0, 'RIGHTSHIFT': 0xa1, 'LEFTMETA': 0x5b, 'RIGHTMETA': 0x5c,
      'SPACE': 32, 'ENTER': 13, 'ESC': 27, 'TAB': 9, 'BACKSPACE': 8, 'DELETE': 46,
      'INSERT': 45, 'HOME': 36, 'END': 35, 'PAGEUP': 33, 'PAGEDOWN': 34,
      'UP': 38, 'DOWN': 40, 'LEFT': 37, 'RIGHT': 39, 'CAPSLOCK': 20, 'NUMLOCK': 144,
      'MINUS': 189, 'EQUAL': 187, 'LEFTBRACE': 219, 'RIGHTBRACE': 221, 'BACKSLASH': 220,
      'SEMICOLON': 186, 'APOSTROPHE': 222, 'GRAVE': 192, 'COMMA': 188, 'DOT': 190, 'SLASH': 191}
VK.update({f'F{i}':111+i for i in range(1,25)})
VK.update({f'KP{i}':96+i for i in range(10)})


class Keyboard:
    def __init__(self):
        self.held = set()

    def prepare(self):
        # Um key-up recusado pelo Windows precisa ser reenviado antes do próximo combo.
        if self.held:
            self.close()

    def code(self, name):
        n = name.upper()
        vk = ord(n) if len(n) == 1 and n.isascii() and n.isalnum() else VK[n]
        scan = user.MapVirtualKeyW(vk, 4)  # MAPVK_VK_TO_VSC_EX
        if not scan:
            raise KeyError(n)
        return scan

    def event(self, code, down):
        flags = 8 | (1 if code >> 8 == 0xe0 else 0) | (0 if down else 2)
        event = Input(1, Payload(key=KeyInput(0, code & 255, flags, 0, 0)))
        if user.SendInput(1, ct.byref(event), ct.sizeof(event)) != 1:
            raise OSError('O Windows recusou o comando de teclado.')
        if down:
            self.held.add(code)
        else:
            self.held.discard(code)

    def close(self):
        failure = None
        for code in tuple(self.held):
            try:
                self.event(code, False)
            except OSError as exc:
                failure = exc
        if failure:
            raise failure
