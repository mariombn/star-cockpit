from pathlib import Path
import unittest

from equipment import EquipmentLog


class EquipmentTest(unittest.TestCase):
    def setUp(self):
        self.log = EquipmentLog(Path('Game.log'))
        self.log.consume(b'<AccountLoginCharacterStatus_Character> id 1 - name Pilot - state STATE_CURRENT')

    def attach(self, item, port, player='Pilot', cls='class'):
        self.log.consume(f'<AttachmentReceived> Player[{player}] Attachment[entity, {cls}, {item}] Status[persistent] Port[{port}]'.encode())

    def test_draw_stow_and_switch(self):
        self.attach(10,'wep_stocked_3')
        self.attach(12,'wep_stocked_2')
        self.attach(14,'wep_sidearm_leg')
        self.attach(16,'utility_attach_1')
        for item,field,slot in [(10,'primary','wep_stocked_3'),(12,'secondary','wep_stocked_2'),
                                (14,'sidearm','wep_sidearm_leg'),(16,'gadget','utility_attach_1')]:
            self.attach(item,'weapon_attach_hand_right')
            self.assertEqual(self.log.states[field],('NA MÃO','on'))
            self.attach(item,slot)
            self.assertEqual(self.log.states[field][1],'off')
        self.attach(10,'weapon_attach_hand_right')
        self.attach(12,'weapon_attach_hand_right')
        self.attach(10,'wep_stocked_3')
        self.assertEqual(self.log.states['holster'],('EM PUNHO','on'))
        self.attach(12,'wep_stocked_2',player='NPC')
        self.assertEqual(self.log.states['secondary'],('NA MÃO','on'))
        self.attach(12,'wep_stocked_2')
        self.assertEqual(self.log.states['holster'],('GUARDADA','off'))

    def test_flashlight_requires_helmet(self):
        self.assertNotIn('flashlight',self.log.snapshot())
        self.attach(42,'Armor_Helmet')
        self.assertEqual(self.log.snapshot()['flashlight'],('SEM LEITURA','neutral'))
        for port in ('weapon_attach_hand_left','helmethook_attach'):
            self.attach(42,port)
            self.assertEqual(self.log.snapshot()['flashlight'],('SEM CAPACETE','off'))
        self.attach(42,'Armor_Helmet')
        self.assertEqual(self.log.snapshot()['flashlight'],('SEM LEITURA','neutral'))
        self.log.consume(b'<Channel Disconnected>')
        self.assertNotIn('flashlight',self.log.snapshot())

    def test_inventory_window(self):
        self.log.consume(b'<Show Location Inventory> Player [Pilot] location inventory not cached')
        self.assertEqual(self.log.states['inventory'],('ABERTO','on'))
        self.log.consume(b'<Close Inventory Grid> Player[Other]')
        self.assertEqual(self.log.states['inventory'],('ABERTO','on'))
        self.log.consume(b'<Close Inventory Grid> Player[Pilot]')
        self.assertEqual(self.log.states['inventory'],('FECHADO','off'))


if __name__ == '__main__':
    unittest.main()
