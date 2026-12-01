from pathlib import Path
import math
import threading
import time

import grpc
from google.protobuf import descriptor_pb2, descriptor_pool, message_factory

pool = descriptor_pool.DescriptorPool()
descriptors = descriptor_pb2.FileDescriptorSet.FromString(Path(__file__).with_name('live.desc').read_bytes())
for descriptor in sorted(descriptors.file, key=lambda f: len(f.dependency)):
    pool.Add(descriptor)
Frame = message_factory.GetMessageClass(pool.FindMessageTypeByName('sc.game.telemetry.v1.TelemetryStreamResponse'))
METHOD = '/sc.game.telemetry.v1.GameTelemetryService/TelemetryStream'
POWER = {'power': 'powerplants', 'motor': 'engines', 'weapons': 'weapons', 'shield': 'shield_generators',
         'coolers': 'coolers', 'sensors': 'sensors', 'life': 'life_support'}
LOCATIONS = {1: 'A PÉ', 2: 'EVA', 3: 'SENTADO'}
ROLES = {1: 'PILOTO', 2: 'ARTILHEIRO', 3: 'TRIPULANTE'}
GEAR = {1: ('RECOLHIDO', 'off'), 2: ('ABRINDO', 'transit'), 3: ('ESTENDIDO', 'on'), 4: ('RECOLHENDO', 'transit')}


def flag(value):
    return ('LIGADO', 'on') if value else ('DESLIGADO', 'off')


def player_context(values):
    seat = values.get('seat', ('',))[0]
    if seat in ('A PÉ', 'EVA'):
        return 'fps'
    if seat in ROLES.values() or (seat == 'SENTADO' and 'lights' in values):
        return 'ship'
    return None


class Telemetry:
    def __init__(self, address='127.0.0.1:2942'):
        self.lock = threading.Lock()
        self.samples = {}
        self.last = 0.
        self.stream = None
        self.opened = 0.
        self.stop = threading.Event()
        self.channel = grpc.insecure_channel(address)

    def clear(self):
        with self.lock:
            self.samples.clear()
            self.last = 0.

    def receive(self, frame):
        now = time.monotonic()
        with self.lock:
            self.last = now
            if frame.HasField('events') and any(e.type in (1, 2, 4, 5, 6) for e in frame.events.events):
                self.samples.clear()
            if frame.HasField('actor') and frame.actor.HasField('vitals'):
                vitals = frame.actor.vitals
                for field in ('health', 'oxygen'):
                    gauge = getattr(vitals, field)
                    if gauge.max > 0 and math.isfinite(gauge.max) and math.isfinite(gauge.current):
                        percent = round(100 * max(0., min(gauge.current, gauge.max)) / gauge.max)
                        self.samples[field] = (now, (f'{percent}%', 'cmd'))
            if frame.HasField('actor') and frame.actor.HasField('state'):
                a = frame.actor.state
                position = LOCATIONS.get(a.locomotion)
                if position:
                    label = ROLES.get(a.crew_role, position) if a.locomotion == 3 else position
                    self.samples['seat'] = (now, (label, 'on'))
                    if a.locomotion != 3:
                        self.samples.pop('vehicle', None)
                else:
                    self.samples.pop('seat', None)
            if frame.HasField('vehicle') and frame.vehicle.HasField('state'):
                v = frame.vehicle.state
                values = {'lights': flag(v.lights_enabled)}
                if v.HasField('power'):
                    values.update({key: flag(getattr(v.power, field)) for key, field in POWER.items()})
                if v.HasField('doors') and v.doors.lock_state in (1, 2):
                    values['locks'] = ('DESTRAVADO', 'on') if v.doors.lock_state == 1 else ('TRAVADO', 'off')
                if v.HasField('flight'):
                    if v.flight.HasField('state'):
                        for field in ('gear', 'vtol'):
                            value = getattr(v.flight.state, field)
                            if value in GEAR:
                                values[field] = GEAR[value]
                    if v.flight.HasField('settings'):
                        values['night'] = flag(v.flight.settings.flight_light_amplification)
                self.samples['vehicle'] = (now, values)

    def snapshot(self):
        now = time.monotonic()
        with self.lock:
            fresh = {k: value for k, (at, value) in self.samples.items() if now - at < 3}
            seat = fresh.get('seat')
            values = dict(fresh.get('vehicle', {})) if not seat or seat[0] not in ('A PÉ', 'EVA') else {}
            if seat:
                values['seat'] = seat
            for field in ('health', 'oxygen'):
                if field in fresh:
                    values[field] = fresh[field]
            return now - self.last < 3, values

    def reconnect_if_silent(self):
        with self.lock:
            call = self.stream if time.monotonic() - max(self.opened, self.last) > 12 else None
        if call is not None:
            call.cancel()

    def run(self):
        stream = self.channel.unary_stream(METHOD, response_deserializer=Frame.FromString)
        while not self.stop.is_set():
            try:
                call = stream(b'')
                with self.lock:
                    self.stream = call
                    self.opened = time.monotonic()
                for frame in call:
                    self.receive(frame)
            except (grpc.RpcError, ValueError):
                pass
            finally:
                with self.lock:
                    self.stream = None
            self.clear()
            self.stop.wait(.8)

    def close(self):
        self.stop.set()
        self.channel.close()
