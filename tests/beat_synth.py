"""Deterministic drum + 808 + chord test beats (no audio files needed)."""
import numpy as np

SR = 22050
MINOR = [0, 2, 3, 5, 7, 8, 10]
PATTERNS = {                       # kick, snare, hi-hat positions in beats
    "boombap": ([0, 1.5, 2.5], [1, 3], np.arange(0, 4, .5)),
    "trap": ([0, 1.75, 2.5], [2], np.arange(0, 4, .5)),
    "house": ([0, 1, 2, 3], [1, 3], np.arange(.5, 4, 1)),
}


def make_beat(bpm, style, tonic=0, seconds=60, progression=(0, 5, 2, 6)):
    rng = np.random.default_rng(bpm)
    n, beat = int(seconds * SR), 60 / bpm
    out = np.zeros(n + 6 * SR)

    def decay(size, t):
        return np.exp(-np.arange(size) / SR / t)

    def add(position, sound, gain):
        start = int(position * beat * SR)
        if start < n:
            out[start:start + len(sound)] += gain * sound

    def note(midi, length, partials):
        t = np.arange(int(length * SR)) / SR
        f = 440 * 2 ** ((midi - 69) / 12)
        wave = sum(a * np.sin(2 * np.pi * f * (i + 1) * t)
                   for i, a in enumerate(partials))
        return wave * np.minimum(1, t * 100) * decay(len(t), length / 1.5)

    size = int(.3 * SR)
    t = np.arange(size) / SR
    kick = np.sin(2 * np.pi * (50 * t + 8 * (1 - np.exp(-30 * t)))) * decay(size, .1)
    snare = rng.normal(size=size) * decay(size, .06)
    hat = np.diff(rng.normal(size=size + 1)) * decay(size, .015)
    kicks, snares, hats = PATTERNS[style]

    for bar in range(int(seconds / (4 * beat))):
        first, degree = 4 * bar, progression[bar % len(progression)]
        for p in kicks:
            add(first + p, kick, .9)
            add(first + p, note(36 + (tonic + MINOR[degree]) % 12, .6, (1, .25, .1)), .6)
        for p in snares:
            add(first + p, snare, .4)
        for p in hats:
            add(first + p, hat, .25)
        for step in (0, 2, 4):
            octave, index = divmod(degree + step, 7)
            add(first, note(60 + tonic + MINOR[index] + 12 * octave,
                            4 * beat, (1, .5, .3, .2)), .12)

    return np.tanh(1.2 * out[:n]).astype(np.float32)
