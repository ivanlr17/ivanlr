"""Second original track: hard-dance / makina-flavoured trance, synthesised from scratch.

168 BPM, D minor (modulates up to E minor for the final drop).
Progression: Dm - Bb - F - C - Dm - Bb - C - A.
Layers: hard kick, makina bounce bass, sub, hoover hook, supersaw lead + harmony + octave,
16th arp, gated pad, pads, formant choir, piano, clap/snare/hats/ride/shaker/toms, FX.
"""
import numpy as np
from scipy.signal import lfilter, fftconvolve
import subprocess, os, wave

SR = 44100
BPM = 168
BEAT = SR * 60 / BPM            # 15750 samples
S16 = BEAT / 4
BAR = BEAT * 4
N_BARS = 84
TOTAL = int(BAR * N_BARS + SR * 5)
rng = np.random.default_rng(11)

def T(bar, s16=0.0):
    return int(round(bar * BAR + s16 * S16))

def ns(n16):
    return int(round(n16 * S16))

def bus():
    return np.zeros((TOTAL, 2))

def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12)

# ------------------------------------------------------------------ oscillators
def saw(freq, n, phase0=None):
    if phase0 is None:
        phase0 = rng.random()
    dt = np.broadcast_to(np.asarray(freq, float) / SR, (n,)).copy()
    ph = (phase0 + np.cumsum(dt) - dt) % 1.0
    y = 2 * ph - 1
    m = ph < dt
    t = ph[m] / dt[m]
    y[m] -= t + t - t * t - 1
    m = ph > 1 - dt
    t = (ph[m] - 1) / dt[m]
    y[m] -= t * t + t + t + 1
    return y

def pulse(freq, n, duty=0.5, phase0=None):
    if phase0 is None:
        phase0 = rng.random()
    y = saw(freq, n, phase0) - saw(freq, n, (phase0 + duty) % 1)
    return y - y.mean()

def sine(freq, n):
    dt = np.broadcast_to(np.asarray(freq, float) / SR, (n,))
    return np.sin(2 * np.pi * np.cumsum(dt))

def supersaw(freq, n, voices=7, detune=0.25, width=0.9):
    spread = np.linspace(-1, 1, voices)
    out = np.zeros((n, 2))
    for i, c in enumerate(spread * detune * 50):
        y = saw(np.asarray(freq) * 2 ** (c / 1200), n)
        pan = 0.5 + width * 0.5 * spread[i]
        out[:, 0] += y * np.sqrt(1 - pan)
        out[:, 1] += y * np.sqrt(pan)
    return out / np.sqrt(voices)

def adsr(n_on, a, d, s, r):
    a_n, d_n, r_n = max(1, int(a * SR)), max(1, int(d * SR)), max(1, int(r * SR))
    env = np.full(n_on + r_n, float(s))
    seg = np.concatenate([np.linspace(0, 1, a_n),
                          1 - (1 - s) * (1 - np.exp(-5 * np.linspace(0, 1, d_n)))])
    k = min(len(seg), n_on)
    env[:k] = seg[:k]
    last = env[k - 1]
    env[n_on:] = last * np.exp(-6 * np.linspace(0, 1, r_n))
    return env

def fit(env, n):
    return env[:n] if len(env) >= n else np.pad(env, (0, n - len(env)))

def st(x):
    return np.stack([x, x], axis=1) if x.ndim == 1 else x

# ------------------------------------------------------------------ filters
def biquad(kind, fc, q=0.707):
    fc = min(max(fc, 20), SR * 0.45)
    w = 2 * np.pi * fc / SR
    al = np.sin(w) / (2 * q)
    c = np.cos(w)
    if kind == "lp":
        b = [(1 - c) / 2, 1 - c, (1 - c) / 2]
    elif kind == "hp":
        b = [(1 + c) / 2, -(1 + c), (1 + c) / 2]
    else:
        b = [al, 0, -al]
    a = [1 + al, -2 * c, 1 - al]
    return np.array(b) / a[0], np.array(a) / a[0]

def filt(x, kind, fc, q=0.707):
    b, a = biquad(kind, fc, q)
    return lfilter(b, a, x, axis=0)

def fenv(y, lo, hi, decay, q=0.9):
    """Cheap filter envelope: crossfade a bright and a dark copy."""
    t = np.arange(len(y)) / SR
    e = np.exp(-t / decay)
    if y.ndim == 2:
        e = e[:, None]
    dark, bright = filt(y, "lp", lo, q), filt(y, "lp", hi, q)
    return dark + (bright - dark) * e

def auto(points):
    bars, vals = zip(*points)
    return lambda bar: float(np.exp(np.interp(bar, bars, np.log(vals))))

def sweep(x, kind, curve, q=0.707, block=512):
    y = np.zeros_like(x)
    zi = np.zeros((2, x.shape[1]))
    for s in range(0, len(x), block):
        b, a = biquad(kind, curve(s / BAR), q)
        y[s:s + block], zi = lfilter(b, a, x[s:s + block], axis=0, zi=zi)
    return y

def add(dst, start, sig, gain=1.0):
    sig = st(sig)
    if start < 0:
        sig, start = sig[-start:], 0
    end = min(len(dst), start + len(sig))
    if end > start:
        dst[start:end] += sig[:end - start] * gain

# ------------------------------------------------------------------ harmony
PROG = ["Dm", "Bb", "F", "C", "Dm", "Bb", "C", "A"]
CHORD_PC = {"Dm": [2, 5, 9], "Bb": [10, 2, 5], "F": [5, 9, 0], "C": [0, 4, 7], "A": [9, 1, 4]}
ROOT = {"Dm": 38, "Bb": 34, "F": 41, "C": 36, "A": 33}
PADV = {"Dm": [62, 65, 69, 74], "Bb": [62, 65, 70, 74], "F": [60, 65, 69, 72],
        "C": [60, 64, 67, 72], "A": [61, 64, 69, 73]}
chord = lambda bar: PROG[bar % 8]
tr = lambda bar: 2 if bar >= 64 else 0          # key change for the last drop

def hook_notes(c):
    pcs = CHORD_PC[c]
    r = next(m for m in range(69, 81) if m % 12 == pcs[0])
    third = r + (pcs[1] - pcs[0]) % 12
    fifth = r + (pcs[2] - pcs[0]) % 12
    return [r, r, r + 12, r, fifth, third, fifth]
HOOK_POS, HOOK_LEN = [0, 3, 6, 8, 10, 12, 14], [3, 3, 2, 2, 2, 2, 2]

# main melody: (start16, len16, midi) over the 8-bar phrase
MAIN = [
    (0, 2, 74), (2, 2, 77), (4, 3, 81), (7, 1, 79), (8, 2, 77), (10, 2, 81), (12, 4, 86),
    (16, 2, 86), (18, 2, 84), (20, 3, 82), (23, 1, 81), (24, 2, 77), (26, 2, 82), (28, 4, 86),
    (32, 2, 84), (34, 2, 81), (36, 3, 77), (39, 1, 79), (40, 2, 81), (42, 2, 84), (44, 4, 89),
    (48, 2, 88), (50, 2, 86), (52, 3, 84), (55, 1, 86), (56, 2, 84), (58, 2, 79), (60, 4, 76),
    (64, 2, 74), (66, 2, 77), (68, 3, 81), (71, 1, 79), (72, 2, 77), (74, 2, 81), (76, 4, 86),
    (80, 2, 86), (82, 2, 84), (84, 3, 82), (87, 1, 81), (88, 2, 77), (90, 2, 82), (92, 4, 86),
    (96, 2, 84), (98, 2, 88), (100, 3, 91), (103, 1, 88), (104, 2, 86), (106, 2, 84), (108, 4, 79),
    (112, 2, 81), (114, 2, 85), (116, 3, 88), (119, 1, 86), (120, 4, 85), (124, 4, 81),
]

def harmony(m, bar):
    pcs = CHORD_PC[chord(bar)]
    return max(x for x in range(m - 12, m - 2) if x % 12 in pcs)

# ------------------------------------------------------------------ sections
KICK = set(range(0, 32)) | set(range(48, 82))
CLAP = set(range(8, 32)) | set(range(48, 80))
OHAT = set(range(8, 32)) | set(range(48, 80))
RIDE = set(range(48, 80))
SHAKER = set(range(4, 32)) | set(range(48, 82))
BASS = set(range(4, 32)) | set(range(48, 82))
HOOK = set(range(8, 32)) | set(range(56, 64)) | set(range(72, 80))
ARP = set(range(0, 32)) | set(range(40, 82))
PAD = set(range(16, 82))
GATE = set(range(48, 80))
CHOIR = set(range(32, 48)) | set(range(48, 82))
LEAD_PHRASES = [40, 48, 56, 64, 72]
PIANO_PHRASES = [32, 72]

D, P, FX, BA, SU, HK, LD, AR, PD, GT, CH, PN = (bus() for _ in range(12))
kick_times = []

# ------------------------------------------------------------------ drums
def kick():
    n = int(0.3 * SR); t = np.arange(n) / SR
    f = 50 + 260 * np.exp(-t / 0.016) + 35 * np.exp(-t / 0.1)
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.15)
    y = np.tanh(3.2 * y) / np.tanh(3.2)
    y += filt(rng.uniform(-1, 1, n), "hp", 3000) * np.exp(-t / 0.003) * 0.5
    y[-400:] *= np.linspace(1, 0, 400)
    return y / np.abs(y).max()

def noise_hit(n_s, kind, fc, decay, q=0.8, attack=0.0):
    n = int(n_s * SR); t = np.arange(n) / SR
    env = np.exp(-t / decay)
    if attack:
        env *= np.minimum(1, t / attack)
    y = filt(rng.uniform(-1, 1, n), kind, fc, q) * env
    return y / np.abs(y).max()

def clap():
    n = int(0.3 * SR); t = np.arange(n) / SR
    env = np.zeros(n)
    for off, dec in ((0, 0.005), (0.008, 0.005), (0.016, 0.005), (0.024, 0.11)):
        k = int(off * SR)
        env[k:] += np.exp(-t[: n - k] / dec)
    y = filt(rng.uniform(-1, 1, n), "bp", 1300, 0.8) * env
    return y / np.abs(y).max()

def snare():
    n = int(0.18 * SR); t = np.arange(n) / SR
    y = 0.65 * filt(rng.uniform(-1, 1, n), "bp", 3000, 0.5) * np.exp(-t / 0.06)
    y += 0.5 * np.sin(2 * np.pi * (180 + 60 * np.exp(-t / 0.01)) * t) * np.exp(-t / 0.04)
    return y / np.abs(y).max()

def ride():
    n = int(0.7 * SR); t = np.arange(n) / SR
    y = sum(np.sign(np.sin(2 * np.pi * f * t)) for f in (3120, 4370, 5310, 6880, 8110)) * 0.2
    y = filt(y + rng.uniform(-1, 1, n) * 0.5, "hp", 6000) * np.exp(-t / 0.22)
    return y / np.abs(y).max()

def tom(f):
    n = int(0.35 * SR); t = np.arange(n) / SR
    y = np.sin(2 * np.pi * np.cumsum(f * (1 + 0.8 * np.exp(-t / 0.03))) / SR) * np.exp(-t / 0.18)
    y += filt(rng.uniform(-1, 1, n), "bp", f * 4, 1) * np.exp(-t / 0.02) * 0.3
    return np.tanh(1.5 * y)

def crash():
    n = int(2.8 * SR); t = np.arange(n) / SR
    y = filt(rng.uniform(-1, 1, (n, 2)), "hp", 3500) * np.exp(-t / 0.8)[:, None]
    return y / np.abs(y).max()

def impact():
    n = int(2.0 * SR); t = np.arange(n) / SR
    y = np.sin(2 * np.pi * np.cumsum(28 + 70 * np.exp(-t / 0.25)) / SR) * np.exp(-t / 0.7)
    y += filt(rng.uniform(-1, 1, n), "lp", 800) * np.exp(-t / 0.12) * 0.6
    return np.tanh(1.8 * y)

KI, CL, SN, CHH, OHH, RD, SHK, CR = kick(), clap(), snare(), noise_hit(0.12, "hp", 8000, 0.015), \
    noise_hit(0.4, "hp", 7000, 0.08), ride(), noise_hit(0.1, "bp", 7500, 0.025, 1.2, 0.006), crash()
IMP = impact()
TOMS = [tom(f) for f in (210, 175, 140, 110)]

def put_kick(s, g=1.0):
    add(D, s, KI, g)
    kick_times.append(s)

for bar in range(N_BARS):
    for beat in range(4):
        s = T(bar, beat * 4)
        if bar in KICK:
            put_kick(s)
        if bar in CLAP and beat in (1, 3):
            add(D, s, CL, 0.5)
            add(D, s, SN, 0.18)
        if bar in KICK:
            add(D, T(bar, beat * 4 + 2), OHH if bar in OHAT else CHH, 0.22 if bar in OHAT else 0.2)
            for k in (1, 3):
                add(P, T(bar, beat * 4 + k), CHH, 0.12 + 0.05 * (k == 3))
        if bar in RIDE:
            add(P, T(bar, beat * 4 + 2), RD, 0.2)
        if bar in SHAKER:
            for k in range(4):
                add(P, T(bar, beat * 4 + k), SHK, 0.1 if k % 2 else 0.05)

# kick roll in the build-up
for bar in (44, 45):
    for b in range(4):
        put_kick(T(bar, b * 4), 0.55)
for i in range(8):
    put_kick(T(46, i * 2), 0.6 + 0.02 * i)
for i in range(16):
    put_kick(T(47, i), 0.65 + 0.02 * i)

# tom fills on the last beat of phrases
for bar in (23, 31, 55, 71, 79):
    for i, tm in enumerate(TOMS):
        add(P, T(bar, 12 + i), tm, 0.45)

def snare_roll(bar0, bars, g=0.45):
    steps = bars * 32
    for i in range(steps):
        frac = i / steps
        div = 8 if frac < 0.25 else 4 if frac < 0.5 else 2 if frac < 0.75 else 1
        if i % div == 0:
            y = filt(SN, "hp", 200 + 3000 * frac ** 2)
            add(FX, T(bar0, i / 2), y, g * (0.2 + 0.8 * frac) ** 1.4)

def riser(bar0, bars, g=0.3):
    n = int(bars * BAR); t = np.arange(n) / SR
    y = rng.uniform(-1, 1, (n, 2)) * (np.linspace(0, 1, n) ** 2)[:, None]
    y = sweep(np.pad(y, ((0, 0), (0, 0))), "bp", auto([(0, 300), (bars, 10000)]), q=1.6)
    tone = sine(200 * 2 ** (np.linspace(0, 1, n) * 3.3), n) * np.linspace(0, 1, n) ** 3 * 0.25
    y = y / np.abs(y).max() + st(tone)
    add(FX, T(bar0), y, g)

def downlifter(bar0, bars, g=0.3):
    n = int(bars * BAR)
    y = rng.uniform(-1, 1, (n, 2)) * (np.linspace(1, 0, n) ** 2)[:, None]
    y = sweep(y, "bp", auto([(0, 9000), (bars, 200)]), q=1.4)
    add(FX, T(bar0), y / np.abs(y).max(), g)

def reverse_crash(bar_hit, g=0.3):
    rc = crash()[: int(BAR)][::-1]
    add(FX, T(bar_hit) - len(rc), rc, g)

snare_roll(44, 4); riser(40, 8, 0.28); riser(14, 2, 0.22); riser(62, 2, 0.25)
snare_roll(63, 1, 0.4)
downlifter(32, 2)
for b in (16, 48, 64):
    reverse_crash(b)
for b in (16, 32, 48, 64, 82):
    add(FX, T(b), CR, 0.35)
    add(FX, T(b), IMP, 0.55)

# ------------------------------------------------------------------ bass (makina bounce) + sub
def bass_note(m, n):
    f = mtof(m)
    y = saw(f, n) + 0.7 * pulse(f, n, 0.3) + 0.4 * saw(f * 2, n)
    y = fenv(y, 220, 2600, 0.05, 1.1)
    y = np.tanh(1.8 * y)
    return y * fit(adsr(n - 150, 0.002, 0.08, 0.6, 0.003), n)

def sub_note(m, n):
    return sine(mtof(m), n) * fit(adsr(n - 200, 0.003, 0.1, 0.8, 0.004), n)

for bar in BASS:
    c = chord(bar)
    root = ROOT[c] + tr(bar)
    for beat in range(4):
        n = ns(2)
        add(BA, T(bar, beat * 4 + 2), bass_note(root + 12, n), 0.5)
        add(SU, T(bar, beat * 4 + 2), sub_note(root, n), 0.6)
        if beat % 2 == 1 and bar >= 8:  # bounce: extra octave stab
            add(BA, T(bar, beat * 4 + 3), bass_note(root + 24, ns(1)), 0.35)
# long sub notes in the breakdown
for bar in range(32, 48):
    add(SU, T(bar), sub_note(ROOT[chord(bar)], int(BAR)) * 0.6)

# ------------------------------------------------------------------ hoover hook
def hoover(m, n):
    t = np.arange(n) / SR
    f = mtof(m) * 2 ** (-12 * np.exp(-t / 0.022) / 12)
    out = np.zeros((n, 2))
    for i, c in enumerate((-14, -5, 6, 15)):
        y = pulse(f * 2 ** (c / 1200), n, 0.28)
        out[:, i % 2] += y
    sub = saw(f / 2, n)
    out += st(sub) * 0.6
    out = fenv(out, 900, 7000, 0.12)
    return out * fit(adsr(n - 300, 0.002, 0.1, 0.75, 0.006), n)[:, None]

for bar in HOOK:
    notes = hook_notes(chord(bar))
    for p, l, m in zip(HOOK_POS, HOOK_LEN, notes):
        add(HK, T(bar, p), hoover(m + tr(bar), ns(l)), 0.3)

# ------------------------------------------------------------------ supersaw lead + harmony
def lead_note(m, n, octave_layer):
    env = adsr(n, 0.003, 0.25, 0.8, 0.2)[:, None]
    L = len(env)
    t = np.arange(L) / SR
    vib = 2 ** ((0.12 * np.sin(2 * np.pi * 5.5 * t) * np.clip((t - 0.15) / 0.2, 0, 1)) / 12)
    f = mtof(m) * vib
    y = supersaw(f, L, 9, 0.32) + 0.55 * supersaw(f / 2, L, 5, 0.2)
    if octave_layer:
        y += 0.35 * supersaw(f * 2, L, 5, 0.18)
    return y * env

for p0 in LEAD_PHRASES:
    for (s16, l16, m) in MAIN:
        bar = p0 + s16 // 16
        k = tr(bar)
        n = ns(l16) - 120
        add(LD, T(p0, s16), lead_note(m + k, n, p0 >= 56), 0.32)
        if p0 >= 48:
            add(LD, T(p0, s16), lead_note(harmony(m, bar) + k, n, False), 0.18)

# ------------------------------------------------------------------ arp
ARP_PAT = [0, 2, 1, 3, 2, 1, 3, 2, 0, 2, 1, 3, 2, 3, 1, 2]
def arp_note(m, n):
    L = n + int(0.08 * SR)
    y = saw(mtof(m), L) + 0.5 * pulse(mtof(m) * 1.003, L, 0.4)
    y = fenv(y, 600, 6000, 0.04)
    return y * adsr(n, 0.001, 0.07, 0.2, 0.08)[:L]

for bar in ARP:
    notes = [x + 12 + tr(bar) for x in PADV[chord(bar)]]
    for s in range(16):
        add(AR, T(bar, s), arp_note(notes[ARP_PAT[s]], ns(1)), 0.2)

# ------------------------------------------------------------------ pads, gated pad, choir, piano
for bar in PAD:
    n = int(BAR) if bar < 82 else int(BAR * 2)
    for m in PADV[chord(bar)]:
        env = adsr(n, 0.12, 0.4, 0.8, 0.8)[:, None]
        add(PD, T(bar), supersaw(mtof(m + tr(bar)), len(env), 7, 0.35) * env, 0.12)

GATE_PAT = [1, 0, 1, 1, 0, 1, 1, 0, 1, 0, 1, 1, 0, 1, 0, 1]
step_env = np.concatenate([np.linspace(0, 1, 60), np.ones(ns(1) - 60 - 700), np.linspace(1, 0, 700)])
for bar in GATE:
    n = int(BAR)
    gate = np.zeros(n + 200)
    for s, on in enumerate(GATE_PAT):
        if on:
            a = ns(s)
            gate[a:a + len(step_env)] = step_env[: len(gate) - a]
    gate = gate[:n]
    for m in PADV[chord(bar)]:
        add(GT, T(bar), supersaw(mtof(m + 12 + tr(bar)), n, 5, 0.25) * gate[:, None], 0.1)

FORMANTS = [(730, 6, 1.0), (1150, 7, 0.55), (2650, 9, 0.3), (3300, 10, 0.15)]
def choir_note(m, n):
    env = adsr(n, 0.35, 0.5, 0.85, 0.9)[:, None]
    L = len(env); t = np.arange(L) / SR
    f = mtof(m) * 2 ** (0.15 * np.sin(2 * np.pi * 4.8 * t + rng.random() * 6) / 12)
    src = supersaw(f, L, 5, 0.18, 0.7)
    y = sum(g * filt(src, "bp", fc, q) for fc, q, g in FORMANTS)
    return y * env

for bar in CHOIR:
    if bar % 2:
        continue
    n = int(BAR * 2) if bar < 82 else int(BAR * 2)
    for m in PADV[chord(bar)][:3]:
        add(CH, T(bar), choir_note(m + tr(bar), n), 0.5)
for m in PADV["Dm"][:3]:
    add(CH, T(82), choir_note(m + 2, int(BAR * 2)), 0.5)

def piano(m, n):
    L = n + int(1.2 * SR); t = np.arange(L) / SR
    f = mtof(m)
    y = sum(np.sin(2 * np.pi * k * f * (1 + 0.0004 * k * k) * t) * np.exp(-t * (1.2 + 1.4 * k)) / k ** 0.9
            for k in range(1, 9))
    y += filt(rng.uniform(-1, 1, L), "bp", 2500, 1) * np.exp(-t / 0.004) * 0.3
    rel = np.ones(L); rel[n:] = np.exp(-np.arange(L - n) / (0.25 * SR))
    return y * rel

for p0 in PIANO_PHRASES:
    for (s16, l16, m) in MAIN:
        bar = p0 + s16 // 16
        add(PN, T(p0, s16), piano(m + tr(bar), ns(l16)), 0.3)
        add(PN, T(p0, s16), piano(m - 12 + tr(bar), ns(l16)), 0.12)
# piano chords under the breakdown
for bar in range(32, 40):
    for m in PADV[chord(bar)]:
        add(PN, T(bar), piano(m - 12, int(BAR)), 0.09)
for m in PADV["Dm"]:
    add(PN, T(82), piano(m + 2 - 12, int(BAR * 2)), 0.12)

# ------------------------------------------------------------------ automation
AR = sweep(AR, "lp", auto([(0, 300), (8, 1600), (16, 6500), (31.9, 6500), (32, 1000), (40, 900),
                           (47.9, 7000), (64, 7000), (80, 7000), (82, 700)]), q=1.3)
HK = sweep(HK, "lp", auto([(8, 350), (15.9, 4000), (16, 9000), (84, 9000)]), q=1.2)
LD = sweep(LD, "lp", auto([(40, 450), (47.9, 6500), (48, 12000), (84, 12000)]), q=1.1)
PD = sweep(PD, "lp", auto([(16, 1600), (32, 2500), (40, 2500), (47.9, 6000), (80, 6000), (84, 1500)]))
BA = filt(BA, "hp", 60)

# ------------------------------------------------------------------ auto gain staging
def active_rms(x):
    per_bar = np.array([np.sqrt((x[T(b):T(b + 1)] ** 2).mean()) for b in range(N_BARS)])
    on = per_bar[per_bar > 0.15 * per_bar.max()]
    return on.mean() if len(on) else 1.0

TARGET = {"D": 0.25, "P": 0.06, "BA": 0.12, "SU": 0.10, "HK": 0.10, "LD": 0.16, "AR": 0.05,
          "PD": 0.06, "GT": 0.045, "CH": 0.05, "PN": 0.11}
buses = {"D": D, "P": P, "BA": BA, "SU": SU, "HK": HK, "LD": LD, "AR": AR, "PD": PD, "GT": GT, "CH": CH, "PN": PN}
for k, x in buses.items():
    x *= TARGET[k] / active_rms(x)
FX *= 0.55 / np.abs(FX).max()

# ------------------------------------------------------------------ sidechain, space, master
sc = np.ones(TOTAL)
dt_ = np.arange(int(0.25 * SR)) / SR
duck = 1 - 0.8 * np.exp(-dt_ / 0.075)
for s in kick_times:
    seg = sc[s:s + len(duck)]
    seg[:] = np.minimum(seg, duck[: len(seg)])
sc = sc[:, None]

def haas(x, ms=11):
    d = int(ms * SR / 1000)
    y = x.copy()
    y[d:, 1] = x[:-d, 1]
    return y

def pingpong(x, delay, fb=0.45, taps=6):
    y = np.zeros_like(x); g = 1.0
    mono = x.mean(axis=1)
    for i in range(1, taps + 1):
        g *= fb
        d = delay * i
        y[d:, i % 2] += mono[:-d] * g
    return filt(filt(y, "lp", 4500), "hp", 300)

def reverb(x, seconds, predelay=0.03, lo=300, hi=7000):
    n = int(seconds * SR); t = np.arange(n) / SR
    ir = rng.standard_normal((n, 2)) * np.exp(-t / (seconds / 6.9))[:, None]
    ir = filt(filt(ir, "lp", hi), "hp", lo)
    ir /= np.sqrt((ir ** 2).sum(axis=0))
    ir = np.concatenate([np.zeros((int(predelay * SR), 2)), ir])
    return np.stack([fftconvolve(x[:, c], ir[:, c])[: len(x)] for c in range(2)], axis=1)

music = (BA + HK + LD + AR + haas(PD) + GT + haas(CH)) * sc + PN * (0.5 + 0.5 * sc)
dly = pingpong(LD * 0.5 + HK * 0.4 + AR * 0.7 + PN * 0.8, int(3 * S16)) * 0.3
hall = reverb(LD * 0.6 + PD * 0.7 + CH + PN * 1.1 + AR * 0.5 + HK * 0.3 + FX * 0.25, 3.8) * 0.45
room = reverb(D * 0.15 + P * 0.5, 0.7, 0.005, 400, 9000) * 0.35
mix = D + P + SU * sc + FX + music + (dly + hall) * sc + room

mix = filt(mix, "hp", 25)
mix = np.tanh(mix * (1.5 / np.abs(mix).max()))
mix *= 0.95 / np.abs(mix).max()
fade = int(2.5 * SR)
mix[-fade:] *= np.linspace(1, 0, fade)[:, None] ** 2

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "track2")
with wave.open(out + ".wav", "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((mix * 32767).astype(np.int16).tobytes())
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", out + ".wav", "-b:a", "256k",
                "-metadata", "title=Ecos de Neon", out + ".mp3"], check=True)
print("duration %.1fs  peak %.2f  rms %.3f" % (len(mix) / SR, np.abs(mix).max(), np.sqrt((mix ** 2).mean())))
