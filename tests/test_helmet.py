from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from equipment import EquipmentLog


class HelmetLogTest(unittest.TestCase):
    def test_equipment_and_storage(self):
        log = EquipmentLog(Path('Game.log'))
        log.consume(b'<AccountLoginCharacterStatus_Character> Character: geid 1 - name Pilot - state STATE_CURRENT')
        def attach(port, item=b'42', player=b'Pilot'):
            log.consume(b'<AttachmentReceived> Player[' + player + b'] Attachment[entity, class, ' + item
                        + b'] Status[persistent] Port[' + port + b']')
        attach(b'Armor_Helmet')
        attach(b'helmethook_attach', b'43')
        attach(b'weapon_attach_hand_right', player=b'Other')
        self.assertEqual(log.states.get('helmet'), ('NA CABEÇA', 'on'))
        attach(b'weapon_attach_hand_left')
        self.assertEqual(log.states.get('helmet'), ('NA MÃO', 'off'))
        attach(b'helmethook_attach')
        attach(b'helmet_visor', b'18')
        self.assertEqual(log.states.get('helmet'), ('NO QUADRIL', 'off'))
        log.consume(b"<StoreItem> Request[8] store 'helmet' [42] by 'Pilot'")
        log.consume(b"<Player Inventory Request Complete> Request[8] for 'Pilot' [1] Type[Store] Result[Succeed]")
        self.assertEqual(log.states.get('helmet'), ('GUARDADO', 'off'))
        attach(b'Armor_Helmet')
        self.assertEqual(log.states.get('helmet'), ('NA CABEÇA', 'on'))
        log.consume(b'<Join PU>')
        self.assertIsNone(log.states.get('helmet'))

    def test_tail_rotation_and_partial_records(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/'Game.log'
            log = EquipmentLog(p)
            self.assertFalse(log.poll())
            p.write_bytes(b'<AccountLoginCharacterStatus_Character> Character: id 1 - name Pilot - state STATE_CURRENT\n'
                          b'<AttachmentReceived> Player[Pilot] Attachment[entity, class, 42] Status[persistent] Port[Armor_')
            self.assertFalse(log.poll())
            with p.open('ab') as f:
                f.write(b'Helmet]\n')
            self.assertEqual(log.poll().get('helmet'), ('NA CABEÇA', 'on'))
            p.rename(p.with_suffix('.old'))
            p.write_bytes(b'new session\n')
            self.assertFalse(log.poll())


if __name__ == '__main__':
    unittest.main()
