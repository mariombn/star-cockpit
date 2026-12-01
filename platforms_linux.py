"""Janela do Wine em X11/XWayland e teclado virtual Linux."""
from contextlib import contextmanager
import time
from Xlib import X, display, error
from evdev import UInput, ecodes
from PIL import Image


@contextmanager
def game_window():
    connection = display.Display()
    try:
        root = connection.screen().root
        active = root.get_full_property(connection.intern_atom('_NET_ACTIVE_WINDOW'), X.AnyPropertyType)
        if not active or not active.value[0]:
            yield None
            return
        window = connection.create_resource_object('window', int(active.value[0]))
        if 'starcitizen.exe' not in [value.lower() for value in (window.get_wm_class() or ())]:
            yield None
            return
        # O compositor pode deixar o último cliente X11 ativo ao focar uma janela Wayland.
        focus = connection.get_input_focus().focus
        while hasattr(focus, 'id') and focus.id not in (window.id, root.id):
            focus = focus.query_tree().parent
        yield window if getattr(focus, 'id', None) == window.id else None
    finally:
        connection.close()


def in_focus():
    try:
        with game_window() as window:
            return window is not None
    except (OSError, error.XError, error.DisplayError):
        return False


def capture_hud(region):
    try:
        with game_window() as window:
            if window is None:
                return None
            geom = window.get_geometry()
            if geom.width < 480 or geom.height < 270 or geom.depth not in (24, 32):
                return None
            x, y, w, h = region(geom.width, geom.height)
            pixels = window.get_image(x, y, w, h, X.ZPixmap, 0xffffffff)
            if not pixels or len(pixels.data) != w*h*4:
                return None
            return Image.frombytes('RGB', (w, h), pixels.data, 'raw', 'BGRX'), geom.height
    except (OSError, error.XError, error.DisplayError):
        return None


class Keyboard:
    def __init__(self):
        self.device = None

    def prepare(self):
        if self.device is None:
            # Anuncie somente teclas: BTN_MOUSE/BTN_GAMEPAD alteram a
            # classificação do dispositivo no libinput. Aguarde o hotplug inicial.
            self.device = UInput({ecodes.EV_KEY: [k for k in ecodes.keys if 0 < k < 248]},
                                 name='go-deck Star Cockpit')
            time.sleep(.25)

    def code(self, name):
        return ecodes.ecodes['KEY_' + name.upper()]

    def event(self, code, down):
        self.device.write(ecodes.EV_KEY, code, int(down))
        self.device.syn()

    def close(self):
        if self.device:
            self.device.close()
            self.device = None
