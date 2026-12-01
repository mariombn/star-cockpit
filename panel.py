"""Comandos e apresentação das teclas do Rise Mode Vision 2."""
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Key:
    label: str
    icon: str
    action: str = ''
    field: str = ''
    hint: str = ''
    hold: float = .055


MOTOR = Key('Motor', 'rocket', 'v_power_toggle_thrusters', 'motor')
SHIELD = Key('Escudo', 'shield', 'v_power_toggle_shields', 'shield')
WEAPONS = Key('Armas', 'crosshair', 'v_power_toggle_weapons', 'weapons')
POWER = Key('Energia geral', 'circle-power', 'v_power_toggle', 'power')
SEAT = Key('Tripulação', 'armchair', field='seat')
MODULES = ((WEAPONS, 'weapons'), (MOTOR, 'engine'), (SHIELD, 'shields'))
TOGGLES = tuple(key for key, part in MODULES)
CABIN = [
    *TOGGLES, POWER, Key('Preparar', 'plane-takeoff', 'v_flightready', hint='PARA VOO'),
    Key('Hangar', 'radio-tower', 'v_atc_request', hint='CHAMAR ATC'),
    Key('Trem', 'plane-landing', 'v_toggle_landing_system', 'gear'),
    Key('VTOL', 'arrow-up-down', 'v_vtol_toggle', 'vtol'),
    Key('Faróis', 'flashlight', 'v_lights', 'lights'),
    Key('Noturna', 'scan-eye', 'v_light_amplification_toggle', 'night'),
    SEAT, Key('SCM / NAV', 'orbit', 'v_master_mode_cycle_long', 'master_mode', hint='ALTERNAR', hold=.52),
    Key('Acoplar', 'warehouse', 'v_toggle_docking_request', hint='SOLICITAR'),
    Key('Destravar', 'lock-keyhole-open', 'v_unlock_all_doors', 'locks'),
]


def pip_keys(direction):
    suffix, symbol = ('increase', '+') if direction > 0 else ('decrease', '−')
    return [Key(key.label, key.icon, f'v_engineering_assignment_{part}_{suffix}', hint=f'{symbol}1 PIP')
            for key, part in MODULES]


ENERGY = [
    *pip_keys(1), Key('Distribuição', 'rotate-ccw', 'v_engineering_assignment_reset', hint='REDEFINIR'),
    Key('Refrigeração', 'snowflake', field='coolers'),
    *pip_keys(-1), Key('Sensores', 'activity', field='sensors'),
    Key('Vida a bordo', 'heart-pulse', field='life'),
    *TOGGLES, POWER,
]
FPS = [
    Key('Inventário', 'backpack', 'pc_pit_inventory', 'inventory', hint='ABRIR'),
    Key('Capacete', 'hard-hat', 'toggleAttachHelmet', 'helmet'),
    Key('Lanterna', 'flashlight', 'toggle_flashlight', 'flashlight', hint='ALTERNAR'),
    Key('Viseira', 'scan-face', 'visor_wipe', hint='LIMPAR'),
    Key('mobiGlas', 'tablet', 'mobiglas', 'mobiglas', hint='ABRIR'),
    Key('Primária', 'crosshair', 'select_primary_pit', 'primary', hint='EQUIPAR'),
    Key('Secundária', 'target', 'select_secondary_pit', 'secondary', hint='EQUIPAR'),
    Key('Pistola', 'circle-dot', 'select_sidearm_pit', 'sidearm', hint='EQUIPAR'),
    Key('Munição', 'refresh-cw', 'reload', hint='RECARREGAR'),
    Key('Coldre', 'archive', 'holster', 'holster', hint='GUARDAR', hold=.7),
    Key('Mapa', 'map', 'v_starmap', 'map', hint='ABRIR'),
    Key('Dispositivo', 'wrench', 'select_gadget_pit', 'gadget', hint='EQUIPAR'),
    Key('Saúde', 'heart-pulse', field='health'),
    Key('Oxigênio', 'wind', field='oxygen'),
    Key('Movimento', 'footprints', field='seat'),
]
# IDs públicos permanecem estáveis mesmo quando o texto da tecla muda.
def action_id(key):
    if key.field == 'seat':
        return 'status-movement' if key in FPS else 'status-crew'
    return (key.action or 'status-' + key.field).lower().replace('_', '-')


ACTIONS = {action_id(key): key for key in (*CABIN, *ENERGY, *FPS)}


def action_name(key):
    if key.hint.endswith('PIP'):
        return f'{key.label} · {key.hint}'
    if not key.action:
        return key.label + ' (indicador)'
    return key.label


COLORS = {'neutral': '#84a5b7', 'on': '#50e8bb', 'off': '#f5aa62',
          'transit': '#ffc35a', 'cmd': '#80caff', 'page': '#c2a6ff', 'error': '#ff8277'}
MODE_COLORS = {'SCM': ('#83464d', '#ff6067'), 'NAV': ('#385e86', '#53acff')}
LED_COLORS = {'on': ('#4dff77', '#124027'), 'off': ('#ff565d', '#501c27'),
              'transit': ('#ffc35a', '#513c18')}


def bindings(live):
    stock = json.loads((ROOT / 'bindings.json').read_text())
    current = live / 'user/client/0/Profiles/default/actionmaps.xml'
    if current.exists():
        tree = ElementTree.parse(current)
        for amap in tree.iter('actionmap'):
            for action in amap.findall('action'):
                name = action.get('name')
                if name not in stock or amap.get('name') != stock[name]['map']:
                    continue
                keys = [b.get('input', '')[4:].strip() for b in action.findall('rebind')
                        if b.get('input', '').startswith('kb1_')]
                if keys:
                    stock[name]['keys'] = next((k for k in keys if k), '')
    return {k: v['keys'] for k, v in stock.items()}


@lru_cache(maxsize=128)
def glyph(icon, color):
    mask = Image.open(ROOT / 'icons' / 'masks' / (icon + '.png')).convert('L')
    bitmap = Image.new('RGBA', mask.size, color)
    bitmap.putalpha(mask)
    return bitmap


@lru_cache(maxsize=32)
def font(size, mono=False):
    name = 'LiberationMono-Bold.ttf' if mono else 'DejaVuSansCondensed-Bold.ttf'
    return ImageFont.truetype(str(ROOT / 'fonts' / name), size)


@lru_cache(maxsize=360)
def tile(key, status, tone, mode=None):
    # Rasteriza em resolução dupla antes da redução para o LCD de 112 px.
    color = COLORS[tone]
    border, accent = MODE_COLORS.get(mode, ('#31505d', color))
    icon_color = accent if key.field == 'master_mode' else color
    im = Image.new('RGB', (224, 224), '#0a1520')
    draw = ImageDraw.Draw(im)
    draw.rounded_rectangle((3, 3, 220, 220), 17, fill='#102532', outline=border, width=3)
    draw.rounded_rectangle((74, 9, 150, 14), 2, fill=icon_color)
    if key.hint in ('+1 PIP', '−1 PIP'):
        draw.rounded_rectangle((68, 69, 156, 87), radius=4, fill='#e9f6ff')
        if key.hint.startswith('+'):
            draw.rounded_rectangle((103, 34, 121, 122), radius=4, fill='#e9f6ff')
        icon = glyph(key.icon, '#84a2b0').resize((40, 40), Image.Resampling.LANCZOS)
        im.paste(icon, (163, 30), icon)
    else:
        icon = glyph(key.icon, icon_color)
        im.paste(icon, (64, 30), icon)
    size = 34
    while draw.textlength(key.label, font=font(size)) > 204:
        size -= 1
    draw.text((112, 146), key.label, anchor='mm', font=font(size), fill='#f0f7f9')
    band = (9, 174, 215, 213)
    if key.field and tone in ('on', 'off', 'transit'):
        light, lens = LED_COLORS[tone]
        glow = Image.new('L', im.size)
        mask = ImageDraw.Draw(glow)
        mask.rounded_rectangle(band, 9, outline=135, width=4)
        mask.ellipse((22, 180, 49, 207), fill=255)
        draw.rounded_rectangle(band, 9, fill=lens, outline=light, width=2)
        im.paste(light, (0, 0, *im.size), glow.filter(ImageFilter.GaussianBlur(5)))
        draw.ellipse((26, 184, 45, 203), fill=light)
        draw.ellipse((30, 187, 37, 194), fill='#fffff4')
        status_size = 24
        while draw.textlength(status, font=font(status_size, True)) > 153:
            status_size -= 1
        draw.text((129, 194), status, anchor='mm', font=font(status_size, True), fill='#ffffff')
    else:
        draw.rounded_rectangle(band, 8, fill='#081820')
        draw.text((112, 194), status, anchor='mm', font=font(21, True), fill=color)
    return im.resize((112, 112), Image.Resampling.LANCZOS)
