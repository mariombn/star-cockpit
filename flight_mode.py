"""Lê as letras SCM e NAV no HUD da janela ativa do Star Citizen."""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import logging
from pathlib import Path

from PIL import Image
import numpy as np
from controls import capture_hud

LOG = logging.getLogger('vision2')
ICONS = Path(__file__).with_name('icons')


@lru_cache(maxsize=1)
def templates(shape):
    # Pré-calcula a FFT dos modelos centrados. Assim só a imagem do jogo varia a cada leitura.
    result = {}
    for mode in ('SCM', 'NAV'):
        with Image.open(ICONS / f'hud-{mode.lower()}.png') as source:
            label = source.convert('L')
        result[mode] = []
        for scale in (1., .90, 1.10, .80, 1.22):
            size = (round(label.width * scale), round(label.height * scale))
            variant = np.asarray(label.resize(size, Image.Resampling.BILINEAR), dtype=np.float32)
            centered = variant - variant.mean()
            spectrum = np.fft.rfft2(centered[::-1, ::-1], s=shape, axes=(0, 1))
            result[mode].append((size, spectrum, np.linalg.norm(centered)))
    return result


def rectangles(integral, w, h):
    return integral[h:, w:] - integral[h:, :-w] - integral[:-h, w:] + integral[:-h, :-w]


def recognize(gray):
    # Correlação normalizada por média/contraste local, procurando as letras em toda a região.
    # A soma integral calcula a variância de cada posição sem criar janelas H×W×h×w.
    image = np.asarray(gray, dtype=np.float32)
    rows, cols = image.shape
    shape = (32 * ((rows + 31) // 32), 32 * ((cols + 31) // 32))
    transform = np.fft.rfft2(image, s=shape, axes=(0, 1))
    padded = np.pad(image.astype(np.float64), ((1, 0), (1, 0)))
    total = padded.cumsum(0).cumsum(1)
    squares = np.square(padded).cumsum(0).cumsum(1)
    scores = {'SCM': 0., 'NAV': 0.}
    for mode, variants in templates(shape).items():
        for (w, h), spectrum, norm in variants:
            if w > cols or h > rows:
                continue
            dot = np.fft.irfft2(transform * spectrum, s=shape, axes=(0, 1))[h-1:rows, w-1:cols]
            sum_ = rectangles(total, w, h)
            energy = rectangles(squares, w, h) - np.square(sum_) / (w*h)
            # Regiões quase planas não contêm o texto do HUD.
            denominator = np.sqrt(np.maximum(energy, w*h*4.)) * norm
            scores[mode] = max(scores[mode], float(np.max(dot / denominator)))
    best, other = sorted(scores, key=scores.get, reverse=True)
    if scores[best] >= .75 and scores[best] - scores[other] >= .075:
        return best


def hud_region(width, height):
    left = max(0, int(width / 2 - height * .74))
    right = min(width, width // 2 + int(height * .08))
    return left, int(height * .19), right - left, int(height * .44)


def read_hud():
    captured = capture_hud(hud_region)
    if captured is None:
        return None
    image, height = captured
    gray = image.convert('L')
    if height != 1080:
        scale = 1080 / height
        gray = gray.resize((round(gray.width*scale), round(gray.height*scale)), Image.Resampling.BILINEAR)
    return recognize(gray)


class FlightModeReader:
    def __init__(self):
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='visor')
        self.pending = None
        self.wanted = False
        self.next_read = 0.
        self.previous = self.mode = None
        self.confirmed = 0.
        self.warned = False

    def poll(self, enabled, now):
        if not enabled:
            self.previous = self.mode = None
            self.wanted = False
            self.next_read = 0.
            return None
        if self.pending is not None and self.pending.done():
            try:
                sample = self.pending.result()
            except (OSError, ValueError) as exc:
                if not self.warned:
                    LOG.warning('Leitura do visor: %s', exc)
                    self.warned = True
                sample = None
            self.pending = None
            if self.wanted:
                if sample and sample == self.previous:
                    self.mode = sample
                    self.confirmed = now
                elif sample and sample != self.mode:
                    self.mode = None
                self.previous = sample
        if self.pending is None and now >= self.next_read:
            self.pending = self.executor.submit(read_hud)
            self.wanted = True
            self.next_read = now + .7
        if now - self.confirmed > 2.5:
            self.mode = None
        return self.mode

    def close(self):
        self.executor.shutdown(wait=True, cancel_futures=True)
