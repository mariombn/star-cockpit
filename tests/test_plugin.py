import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from PIL import Image
import numpy as np
from flight_mode import recognize
from panel import ACTIONS, FPS, CABIN, ENERGY, ROOT, bindings, tile
from plugin import Cockpit
from controls import send
from telemetry import Frame


class PluginTest(unittest.TestCase):
    def test_complete_manifest(self):
        manifest = json.loads((ROOT/'go-deck-plugin.json').read_text('utf-8'))
        self.assertEqual([a['id'] for a in manifest['actions']], list(ACTIONS))
        self.assertEqual(set(ACTIONS.values()), set(CABIN + ENERGY + FPS))
        self.assertEqual(len(ACTIONS), 39)
        for action in manifest['actions']:
            with Image.open(ROOT/action['icon']) as png:
                self.assertEqual((png.format, png.size), ('PNG', (112,112)))
        self.assertEqual(len([key for key in ENERGY if key.hint.endswith('PIP')]),6)

    def test_frame_context_and_command(self):
        with tempfile.TemporaryDirectory() as tmp, patch('plugin.live_directory', return_value=Path(tmp)):
            cockpit = Cockpit(lambda m:None)
            try:
                cmd = 'v-engineering-assignment-engine-decrease'
                with patch('plugin.in_focus', return_value=False):
                    self.assertEqual(cockpit.press(cmd), (False, 'SEM FOCO'))
                with patch('plugin.in_focus', return_value=True), patch('plugin.send', return_value='ENVIADO') as sent:
                    for system, key in [('weapons','f5'), ('engine','f6'), ('shields','f7')]:
                        for direction, shortcut in [('increase',key), ('decrease',key+'+lalt')]:
                            action = f'v-engineering-assignment-{system}-{direction}'
                            self.assertEqual(cockpit.press(action), (True, ''))
                            sent.assert_called_with(cockpit.keyboard, shortcut, .055)
                    self.assertEqual(sent.call_count, 6)
                    self.assertEqual(cockpit.press('v-power-toggle'), (False,'SEM POSIÇÃO'))
                frame = Frame()
                frame.actor.state.locomotion = 1
                cockpit.telemetry.receive(frame)
                self.assertEqual(cockpit.press(cmd), (False, 'FORA DO POSTO'))
                frame.actor.state.locomotion, frame.actor.state.crew_role = 3,1
                cockpit.telemetry.receive(frame)
                with patch('plugin.in_focus', return_value=False):
                    self.assertEqual(cockpit.press(cmd), (False,'SEM FOCO'))
                with patch('plugin.in_focus',return_value=True), patch('plugin.send',return_value='ENVIADO') as send:
                    self.assertEqual(cockpit.press(cmd), (True,''))
                    send.assert_called_once_with(cockpit.keyboard, 'f6+lalt', .055)
            finally:
                cockpit.hud.close()
                cockpit.telemetry.close()
                cockpit.keyboard.close()

    def test_releases_other_keys_after_key_up_failure(self):
        keyboard = Mock()
        keyboard.code.side_effect = lambda name: name
        keyboard.event.side_effect = [None, None, OSError('key up'), None]
        with patch('controls.in_focus',return_value=True):
            with self.assertRaises(OSError):
                send(keyboard, 'a+lctrl', 0)
        self.assertEqual([call.args for call in keyboard.event.call_args_list],
                         [('leftctrl',True),('a',True),('a',False),('leftctrl',False)])
        keyboard.close.assert_called_once()

    def test_custom_binding(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root/'user/client/0/Profiles/default/actionmaps.xml'
            path.parent.mkdir(parents=True)
            path.write_text('<profile><actionmap name="spaceship_power"><action name="v_power_toggle_shields">'
                            '<rebind input="kb1_lalt+k"/></action></actionmap></profile>')
            self.assertEqual(bindings(root)['v_power_toggle_shields'], 'lalt+k')

    def test_hud_and_led_render(self):
        neutral = np.full((220,240), 75, dtype=np.uint8)
        self.assertIsNone(recognize(neutral))
        for mode in ['SCM','NAV']:
            with Image.open(ROOT/f'icons/hud-{mode.lower()}.png') as source:
                letters=np.asarray(source.convert('L'))
            image=neutral.copy()
            h,w=letters.shape
            image[47:47+h,93:93+w]=letters
            self.assertEqual(recognize(image),mode)
        key=CABIN[0]
        for tone in ['on','off']:
            image=tile(key,'TESTE',tone)
            r,g,b=image.getpixel((19,98))
            self.assertTrue(g>r if tone=='on' else r>g)
        self.assertNotEqual(tile(key,'TESTE','on','SCM').getpixel((1,55)),
                            tile(key,'TESTE','on','NAV').getpixel((1,55)))


if __name__=='__main__':
    unittest.main()
