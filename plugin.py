"""Processo de plugin go-deck. stdout pertence exclusivamente ao protocolo JSONL."""
import base64
import io
import json
import logging
import os
from pathlib import Path
import sys
import subprocess
import threading
import time
from xml.etree.ElementTree import ParseError

from controls import Keyboard, in_focus, send
from equipment import EquipmentLog
from flight_mode import FlightModeReader
from panel import ACTIONS, FPS, MODULES, bindings, tile
from telemetry import Telemetry, player_context


PIP_ACTIONS = {
    f'v_engineering_assignment_{system}_{direction}'
    for _, system in MODULES for direction in ('increase', 'decrease')
}


def live_directory(previous=None):
    configured = os.environ.get('STAR_CITIZEN_LIVE')
    if configured:
        return Path(configured).expanduser()
    if sys.platform == 'win32':
        from platforms_windows import game_live_directory
        running = game_live_directory()
        if running:
            return running
        if previous and previous.is_dir():
            return previous
        return Path(os.getenv('ProgramFiles', 'C:/Program Files')) / 'Roberts Space Industries/StarCitizen/LIVE'
    # O LUG inicia o processo Wine com cwd no canal (LIVE, PTU, etc.).
    try:
        process = subprocess.run(['pgrep', '-n', '-u', str(os.getuid()), '-x', 'StarCitizen.exe'],
                                 capture_output=True, timeout=1)
        if process.returncode == 0:
            cwd = (Path('/proc') / str(int(process.stdout)) / 'cwd').resolve(strict=True)
            if (cwd / 'Bin64/StarCitizen.exe').is_file():
                return cwd
            if cwd.name.lower() == 'bin64' and (cwd / 'StarCitizen.exe').is_file():
                return cwd.parent
    except (ValueError, OSError, subprocess.TimeoutExpired):
        pass
    lug = Path.home() / '.config/starcitizen-lug/gamedir.conf'
    if lug.is_file():
        return Path(lug.read_text(encoding='utf-8').strip()).expanduser() / 'LIVE'
    return Path.home() / 'Games/star-citizen/drive_c/Program Files/Roberts Space Industries/StarCitizen/LIVE'


def default_style(key, values):
    if key.field:
        return values.get(key.field, ('SEM DADO', 'neutral'))
    return key.hint, 'cmd'


def png_uri(key, state):
    buffer = io.BytesIO()
    tile(key, *state).save(buffer, format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(buffer.getvalue()).decode('ascii')


class Cockpit:
    def __init__(self, emit):
        self.emit = emit
        self.telemetry = Telemetry()
        self.keyboard = Keyboard()
        self.hud = FlightModeReader()
        self.directory = None
        self.equipment = None
        self.bindings = {}
        self.binding_version = None
        try:
            self.refresh_settings()
        except (ParseError, UnicodeError, OSError) as exc:
            logging.warning('Perfil indisponível: %s', exc)
        self.lock = threading.Lock()
        self.flash = {}
        self.rendered = {}
        self.stop = threading.Event()
        self.reader = threading.Thread(target=self.telemetry.run, daemon=True)
        self.monitor = threading.Thread(target=self.run, daemon=True)

    def refresh_settings(self):
        path = live_directory(self.directory)
        if self.directory != path:
            self.directory = path
            self.equipment = EquipmentLog(path / 'Game.log')
            self.binding_version = None
        profile = path / 'user/client/0/Profiles/default/actionmaps.xml'
        stat = profile.stat() if profile.is_file() else None
        version = (path, stat.st_mtime_ns if stat else 0, stat.st_size if stat else 0)
        if self.binding_version != version:
            new = bindings(path)
            self.bindings = new
            self.binding_version = version

    def start(self):
        self.reader.start()
        self.monitor.start()

    def press(self, identifier):
        key = ACTIONS.get(identifier)
        if key is None:
            return False, 'AÇÃO DESCONHECIDA'
        if not key.action:
            return True, ''  # Um indicador pode ser consultado sem enviar entrada ao jogo.
        online, values = self.telemetry.snapshot()
        required = 'fps' if key in FPS else 'ship'
        context = player_context(values) if online else None
        if context is None and key.action not in PIP_ACTIONS:
            status = 'SEM POSIÇÃO'
        elif context is not None and context != required:
            status = 'NO ASSENTO' if required == 'fps' else 'FORA DO POSTO'
        elif not in_focus():
            status = 'SEM FOCO'
        else:
            try:
                status = send(self.keyboard, self.bindings.get(key.action, ''), key.hold)
            except (OSError, ValueError) as exc:
                logging.warning('Entrada: %s', exc)
                status = 'SEM TECLADO'
        with self.lock:
            self.flash[identifier] = (time.monotonic() + .85, status)
        return status == 'ENVIADO', '' if status == 'ENVIADO' else status

    def refresh(self, now):
        online, values = self.telemetry.snapshot()
        equipment = self.equipment.poll() if self.equipment else None
        if online and equipment:
            values.update(equipment)
        ship = online and player_context(values) == 'ship'
        mode = self.hud.poll(ship and in_focus(), now)
        if mode:
            values['master_mode'] = (mode, 'neutral')
        for identifier, key in ACTIONS.items():
            state = default_style(key, values)
            if key.action and not self.bindings.get(key.action):
                state = ('SEM ATALHO', 'error')
            with self.lock:
                flash = self.flash.get(identifier)
            if flash and flash[0] > now:
                state = (flash[1], 'cmd' if flash[1] == 'ENVIADO' else 'error')
            style = (*state, None if key in FPS else mode)
            if self.rendered.get(identifier) != style:
                self.emit({'type':'state', 'action':identifier, 'icon':png_uri(key, style)})
                self.rendered[identifier] = style

    def run(self):
        next_settings = 0.
        while not self.stop.is_set():
            now = time.monotonic()
            if now >= next_settings:
                try:
                    self.refresh_settings()
                except (ParseError, UnicodeError, OSError) as exc:
                    # Um perfil de teclas ilegível não autoriza o uso de atalhos antigos.
                    self.bindings = {}
                    self.binding_version = None
                    logging.warning('Perfil de controles: %s', exc)
                self.telemetry.reconnect_if_silent()
                next_settings = now + 2
            self.refresh(now)
            self.stop.wait(.2)

    def close(self):
        self.stop.set()
        self.telemetry.close()
        self.reader.join(timeout=3)
        self.monitor.join(timeout=3)
        self.hud.close()
        self.keyboard.close()


def serve(source, output, factory=Cockpit):
    write_lock = threading.Lock()
    def emit(message):
        line = json.dumps(message, separators=(',', ':'), ensure_ascii=True) + '\n'
        with write_lock:
            output.write(line)
            output.flush()

    cockpit = None
    try:
        for line in source:
            message = json.loads(line)
            if message.get('type') == 'start' and message.get('apiVersion') == 1 and cockpit is None:
                cockpit = factory(emit)
                cockpit.start()
            elif message.get('type') == 'press':
                ok, error = cockpit.press(message.get('action')) if cockpit else (False, 'Plugin não inicializado')
                emit({'type':'result', 'id':message.get('id'), 'ok':ok, 'error':error})
    finally:
        if cockpit:
            cockpit.close()


if __name__ == '__main__':
    serve(sys.stdin, sys.stdout)
