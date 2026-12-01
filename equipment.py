"""Estados confirmados do equipamento do personagem local em LIVE/Game.log."""
import os
import re

CHARACTER = re.compile(rb'<AccountLoginCharacterStatus_Character> .*? - name (.+?) - state STATE_CURRENT\b')
ATTACHED = re.compile(rb'<AttachmentReceived> Player\[([^]]+)\] Attachment\[[^,]+, (?P<item_class>[^,]+), (?P<item>\d+)\] Status\[[^]]+\] Port\[(?P<port>[^]]+)\]')
STORE = re.compile(rb"<StoreItem> Request\[(\d+)\] store '[^']+' \[(\d+)\] by '([^']+)'")
COMPLETE = re.compile(rb"<Player Inventory Request Complete> Request\[(\d+)\] for '([^']+)' \[\d+\] Type\[Store\] Result\[([^]]+)\]")
POSITIONS = {b'armor_helmet': ('NA CABEÇA', 'on'),
             b'helmethook_attach': ('NO QUADRIL', 'off'),
             b'weapon_attach_hand_left': ('NA MÃO', 'off'),
             b'weapon_attach_hand_right': ('NA MÃO', 'off')}


SLOTS = {b'armor_helmet': 'helmet', b'wep_stocked_3': 'primary', b'wep_stocked_2': 'secondary',
         b'wep_sidearm': 'sidearm', b'wep_sidearm_leg': 'sidearm', b'utility_attach_1': 'gadget'}
WEAPONS = {'primary', 'secondary', 'sidearm'}
HANDS = {b'weapon_attach_hand_right', b'weapon_attach_hand_left'}
INVENTORY = re.compile(rb'<(Show Location Inventory|Close Inventory Grid)> Player ?\[([^]]+)\]')


class EquipmentLog:
    def __init__(self, path):
        self.path = path
        self.identity = None
        self.offset = 0
        self.player = None
        self.clear_equipment()

    def clear_equipment(self):
        self.slots = {}
        self.states = {}
        self.hands = {}
        self.stores = {}

    def attach(self, item, port):
        # O mesmo item pode sair da mão antes ou depois de chegar ao suporte.
        held_before = item in self.hands.values()
        for hand in tuple(self.hands):
            if self.hands[hand] == item:
                del self.hands[hand]
        slot = SLOTS.get(port)
        previous = next((s for s, ident in self.slots.items() if ident == item), None)
        if slot:
            if previous and previous != slot:
                del self.slots[previous]
                self.states.pop(previous, None)
            self.slots[slot] = item
        else:
            slot = previous
        displaced = self.hands.get(port)
        if port in HANDS:
            if displaced is not None:
                for s, ident in self.slots.items():
                    if ident == displaced:
                        self.states.pop(s, None)
            self.hands[port] = item
        if slot == 'helmet' and port in POSITIONS:
            self.states[slot] = POSITIONS[port]
        elif slot and port in HANDS:
            self.states[slot] = ('NA MÃO', 'on')
        elif slot and port in SLOTS:
            self.states[slot] = ('NO SUPORTE' if slot == 'gadget' else 'GUARDADA', 'off')
        if slot in WEAPONS and port in HANDS:
            self.states['holster'] = ('EM PUNHO', 'on')
        elif slot in WEAPONS and held_before and not any(
                self.slots.get(s) in self.hands.values() for s in WEAPONS):
            self.states['holster'] = ('GUARDADA', 'off')
        elif port in HANDS and displaced is not None and displaced in (
                self.slots.get(s) for s in WEAPONS):
            self.states.pop('holster', None)
        # Uma nova posição confirmada tem precedência sobre pedidos antigos.
        self.stores = {n: ident for n, ident in self.stores.items() if ident != item}

    def consume(self, line):
        if b'<AttachmentReceived>' in line:
            match = ATTACHED.search(line)
            if match and match[1] == self.player and match['item_class'].lower() != b'default':
                self.attach(match['item'], match['port'].lower())
        elif b'<Show Location Inventory>' in line or b'<Close Inventory Grid>' in line:
            match = INVENTORY.search(line)
            if match and match[2] == self.player:
                self.states['inventory'] = (('ABERTO', 'on') if match[1] == b'Show Location Inventory'
                                            else ('FECHADO', 'off'))
        elif (b'<Add Inventory Management Move>' in line and b'Type[QueryInventory]' in line
              and b'Caller[CSCLocalPlayerPersonalThoughtComponent::RequestInventoryData]' in line
              and self.player and b'Player[' + self.player + b']' in line):
            if self.states.get('inventory') != ('ABERTO', 'on'):
                self.states['inventory'] = ('CONSULTADO', 'neutral')
        elif b'<AccountLoginCharacterStatus_Character>' in line:
            match = CHARACTER.search(line)
            if match and self.player != match[1]:
                self.player = match[1]
                self.clear_equipment()
        elif any(marker in line for marker in (b'<Join PU>', b'<Initializing Game Telemetry>', b'<Channel Disconnected>')):
            self.clear_equipment()
        elif b'<StoreItem>' in line:
            match = STORE.search(line)
            if match and match[2] in self.slots.values() and match[3] == self.player:
                self.stores[match[1]] = match[2]
        elif self.stores and b'<Player Inventory Request Complete>' in line:
            match = COMPLETE.search(line)
            if match and match[2] == self.player:
                item = self.stores.pop(match[1], None)
                if item and match[3] == b'Succeed':
                    for slot, ident in tuple(self.slots.items()):
                        if item == ident:
                            if slot == 'helmet':
                                self.states[slot] = ('GUARDADO', 'off')
                            else:
                                self.states[slot] = ('NO ESTOQUE', 'off')
                                del self.slots[slot]
                            if slot in WEAPONS and item in self.hands.values():
                                self.states.pop('holster', None)
                    self.hands = {p: ident for p, ident in self.hands.items() if ident != item}

    def snapshot(self):
        values = self.states.copy()
        helmet = values.get('helmet')
        if helmet:
            # O capacete é necessário, mas vesti-lo não acende nem confirma a luz.
            values['flashlight'] = (('SEM LEITURA', 'neutral') if helmet[1] == 'on'
                                    else ('SEM CAPACETE', 'off'))
        return values

    def poll(self):
        try:
            with self.path.open('rb') as stream:
                stat = os.fstat(stream.fileno())
                identity = (stat.st_dev, stat.st_ino)
                if identity != self.identity or stat.st_size < self.offset:
                    self.identity = identity
                    self.offset = 0
                    self.player = None
                    self.clear_equipment()
                stream.seek(self.offset)
                # Limita o trabalho por ciclo quando o painel abre com uma sessão longa.
                for line in stream.readlines(256 * 1024):
                    if not line.endswith(b'\n'):
                        return self.snapshot()
                    self.offset += len(line)
                    self.consume(line)
                if self.offset < stat.st_size:
                    return None
        except OSError:
            self.identity = None
            return None
        return self.snapshot()
