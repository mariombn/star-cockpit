import sys
import time

if sys.platform == 'win32':
    from platforms_windows import Keyboard, capture_hud, in_focus
else:
    from platforms_linux import Keyboard, capture_hud, in_focus

MODS = {'lctrl':'leftctrl', 'rctrl':'rightctrl', 'lalt':'leftalt', 'ralt':'rightalt',
        'lshift':'leftshift', 'rshift':'rightshift', 'lwin':'leftmeta', 'rwin':'rightmeta'}
ALIASES = {'return':'enter', 'escape':'esc', 'back':'backspace', 'period':'dot',
           'lbracket':'leftbrace', 'rbracket':'rightbrace', 'tilde':'grave',
           'equals':'equal', 'pgup':'pageup', 'pgdn':'pagedown'}


def send(keyboard, binding, duration):
    if not binding:
        return 'SEM ATALHO'
    names = [s.strip().lower() for s in binding.split('+')]
    names.sort(key=lambda name: name not in MODS)
    try:
        codes = [keyboard.code(MODS.get(name, ALIASES.get(name, name))) for name in names]
    except KeyError:
        return 'SEM ATALHO'
    keyboard.prepare()
    pressed = []
    try:
        for code in codes:
            if not in_focus():
                return 'SEM FOCO'
            pressed.append(code)
            keyboard.event(code, True)
        end = time.monotonic() + duration
        while time.monotonic() < end:
            if not in_focus():
                return 'SEM FOCO'
            time.sleep(min(.025, max(0, end - time.monotonic())))
    finally:
        release_error = None
        for code in reversed(pressed):
            try:
                keyboard.event(code, False)
            except OSError as exc:
                release_error = exc
        if release_error:
            keyboard.close()
            raise release_error
    return 'ENVIADO'
