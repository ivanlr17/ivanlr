"""Fourth original track: nostalgic hardbounce.

162 BPM, B minor. Hard kick, makina-style offbeat bounce bass with pitch "boing",
melancholic progression Bm - G - D - A - Bm - G - Em - F#m, vocal-chop formant synth,
supersaw + pluck lead, wobbly tape pads with vinyl crackle.
"""
import numpy as np
from scipy.signal import lfilter, fftconvolve
import subprocess, os, wave

SR = 44100
BPM = 162
BEAT = SR * 60 / BPM
S16 = BEAT / 4
BAR = BEAT * 4
N_BARS = 80
TOTAL = int(BAR * N_BARS + SR * 5)
rng = np.random.default_rng(42)

def T(bar, s16=0.0):
    return int(round(bar * BAR + s16 * S16))

def ns(n16):
    return int(round(n16 * S16))

def bus():
    return np.zeros((TOTAL, 2))

def mtof(m):
    return 440.0 * 2 ** ((np.asarray(m, float) - 69) / 12)

def st(x):
    return np.stack([x, x], axis=1) if x.ndim == 1 else x

def fit(env, n):
    return env[:n] if len(env) >= n else np.pad(env, (0, n - len(env)))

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
    env[n_on:] = env[k - 1] * np.exp(-6 * np.linspace(0, 1, r_n))
    return env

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

def reverb_ir(seconds, lo=250, hi=6000, predelay=0.02):
    n = int(seconds * SR); t = np.arange(n) / SR
    ir = rng.standard_normal((n, 2)) * np.exp(-t / (seconds / 6.9))[:, None]
    ir = filt(filt(ir, "lp", hi), "hp", lo)
    ir /= np.sqrt((ir ** 2).sum(axis=0))
    return np.concatenate([np.zeros((int(predelay * SR), 2)), ir])

def convolve(x, ir):
    return np.stack([fftconvolve(x[:, c], ir[:, c])[: len(x)] for c in range(2)], axis=1)

# ------------------------------------------------------------------ harmony
# 0-8 intro | 8-24 bounce drop | 24-32 breakdown | 32-36 build | 36-68 main drop | 68-80 outro
PROG = ["Bm", "G", "D", "A", "Bm", "G", "Em", "F#m"]
ROOT = {"Bm": 35, "G": 31, "D": 38, "A": 33, "Em": 40, "F#m": 30}          # bass octave
TONES = {"Bm": [71, 74, 78], "G": [71, 74, 79], "D": [74, 78, 81], "A": [73, 76, 81],
         "Em": [71, 76, 79], "F#m": [73, 78, 81]}                           # chop register
PADV = {"Bm": [59, 62, 66, 71], "G": [59, 62, 67, 71], "D": [57, 62, 66, 69], "A": [57, 61, 64, 69],
        "Em": [59, 64, 67, 71], "F#m": [57, 61, 66, 69]}

def chord(bar):
    rel = bar - 36 if bar >= 36 else bar
    return PROG[rel % 8]

# lead melody: (start 8th, length 8ths, midi) over an 8-bar phrase
MEL = [
    (0, 3, 78), (3, 1, 76), (4, 2, 74), (6, 2, 73),
    (8, 3, 74), (11, 1, 73), (12, 2, 71), (14, 2, 74),
    (16, 3, 78), (19, 1, 81), (20, 4, 81),
    (24, 2, 76), (26, 2, 78), (28, 4, 73),
    (32, 3, 78), (35, 1, 76), (36, 2, 74), (38, 2, 78),
    (40, 3, 83), (43, 1, 81), (44, 2, 79), (46, 2, 78),
    (48, 3, 79), (51, 1, 78), (52, 2, 76), (54, 2, 71),
    (56, 3, 73), (59, 1, 76), (60, 4, 78),
]
# vocal-chop riff over 2 bars: (start16, len16, chord-tone index; 3 = octave of root)
CHOP = [(0, 2, 2), (3, 2, 1), (6, 2, 0), (8, 4, 1), (14, 2, 2),
        (16, 2, 3), (19, 2, 2), (22, 2, 1), (24, 6, 0)]
VOWELS = {"a": [(800, 1.0), (1150, 0.5), (2900, 0.25)], "o": [(450, 1.0), (800, 0.6), (2830, 0.15)],
          "e": [(400, 1.0), (1700, 0.45), (2600, 0.3)], "u": [(325, 1.0), (700, 0.4), (2530, 0.1)]}

KICK = set(range(0, 24)) | set(range(36, 76))
CLAP = set(range(8, 24)) | set(range(36, 72))
OHAT = set(range(4, 24)) | set(range(36, 74))
HAT16 = set(range(8, 24)) | set(range(32, 72))
RIDE = set(range(52, 68))
BOUNCE = set(range(2, 24)) | set(range(36, 76))
CHOPS = set(range(8, 24)) | set(range(24, 32)) | set(range(52, 68))
LEAD_PHRASES = [(24, 8, False), (32, 4, False), (36, 8, False), (44, 8, False), (52, 8, True), (60, 8, True)]

DK, HT, CLB, BA, SU, CHP, LD, PL, PD, VIN, FX = (bus() for _ in range(11))
kick_times = []

# ------------------------------------------------------------------ drums
def kick():
    n = int(0.24 * SR); t = np.arange(n) / SR
    f = mtof(35 + 12) * 0.5 + 0 * t      # tail tuned to B1
    f = f + 220 * np.exp(-t / 0.018) + 1200 * np.exp(-t / 0.0015)
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.11)
    y = np.tanh(5.0 * y) / np.tanh(5.0)
    y = filt(y, "lp", 7000)
    y[-600:] *= np.linspace(1, 0, 600)
    return y / np.abs(y).max()

def metal_noise(n, fcs=(3050, 4100, 5270, 6830, 8160, 9400)):
    t = np.arange(n) / SR
    y = sum(np.sign(np.sin(2 * np.pi * f * t + rng.random() * 6)) for f in fcs) / len(fcs)
    return y * 0.5 + rng.uniform(-1, 1, n) * 0.7

def hat(decay, hp=7500):
    n = int(decay * 7 * SR); t = np.arange(n) / SR
    y = filt(metal_noise(n), "hp", hp) * np.exp(-t / decay)
    return y / np.abs(y).max()

def clap():
    n = int(0.35 * SR); t = np.arange(n) / SR
    env = np.zeros(n)
    for off, dec in ((0, 0.004), (0.01, 0.004), (0.019, 0.004), (0.027, 0.12)):
        k = int(off * SR)
        env[k:] += np.exp(-t[: n - k] / dec)
    y = filt(filt(rng.uniform(-1, 1, n), "bp", 1200, 0.7), "hp", 500) * env
    y += 0.3 * np.sin(2 * np.pi * 210 * t) * np.exp(-t / 0.03)
    return np.tanh(1.8 * y / np.abs(y).max())

def snare():
    n = int(0.2 * SR); t = np.arange(n) / SR
    y = 0.7 * filt(rng.uniform(-1, 1, n), "bp", 2800, 0.6) * np.exp(-t / 0.07)
    y += 0.4 * np.sin(2 * np.pi * 200 * t) * np.exp(-t / 0.03)
    return y / np.abs(y).max()

def ride():
    n = int(0.8 * SR); t = np.arange(n) / SR
    y = filt(metal_noise(n, (2950, 4370, 5310, 6880, 8110, 10300)), "hp", 5000) * np.exp(-t / 0.3)
    return y / np.abs(y).max()

KI, OH, CHH, CLP, SN, RD = kick(), hat(0.06, 6500), hat(0.013, 8500), clap(), snare(), ride()
HAT_VEL = [0.8, 0.3, 0.55, 0.35] * 4

for bar in range(N_BARS):
    for beat in range(4):
        if bar in KICK:
            s = T(bar, beat * 4)
            add(DK, s, KI)
            kick_times.append(s)
        if bar in CLAP and beat in (1, 3):
            add(CLB, T(bar, beat * 4), CLP)
            add(CLB, T(bar, beat * 4), SN, 0.35)
        if bar in OHAT:
            add(HT, T(bar, beat * 4 + 2), OH, rng.uniform(0.85, 1.0))
        if bar in RIDE:
            add(HT, T(bar, beat * 4 + 2), RD, 0.45)
    if bar in HAT16:
        for s16 in range(16):
            v = HAT_VEL[s16] * rng.uniform(0.8, 1.0)
            if 32 <= bar < 36:
                v *= ((bar - 32) * 16 + s16) / 64
            add(HT, T(bar, s16 + (0.06 if s16 % 2 else 0)), CHH, 0.45 * v)

# ------------------------------------------------------------------ makina bounce bass
def bounce_note(m, n, accent=1.0):
    t = np.arange(n) / SR
    f = mtof(m) * 2 ** ((7 * np.exp(-t / 0.012)) / 12)      # pitch "boing"
    y = saw(f, n) + 0.6 * saw(f * 1.005, n) + 0.5 * sine(f, n)
    y = fenv(y, 300, 3500 * accent, 0.045, 1.4)
    y = np.tanh(2.2 * y)
    return y * fit(adsr(n - 250, 0.001, 0.07, 0.55, 0.005), n)

def sub_note(m, n):
    return sine(mtof(m), n) * fit(adsr(n - 250, 0.003, 0.1, 0.8, 0.005), n)

# (start16, interval, len16, accent)
BOUNCE_PAT = [(2, 0, 2, 1.0), (6, 0, 1, 0.8), (7, 12, 1, 1.0), (10, 0, 2, 1.0),
              (14, 0, 1, 0.8), (15, 12, 1, 1.0)]
for bar in BOUNCE:
    r = ROOT[chord(bar)]
    for s16, iv, l16, acc in BOUNCE_PAT:
        if bar < 8 and s16 not in (2, 10):
            continue
        add(BA, T(bar, s16), bounce_note(r + 12 + iv, ns(l16) - 80, acc), 0.6)
        if iv == 0:
            add(SU, T(bar, s16), sub_note(r, ns(l16) - 80), 1.0)
for bar in range(24, 36):            # soft sustained sub under the breakdown
    add(SU, T(bar), sub_note(ROOT[chord(bar)], int(BAR)), 0.5)
BA = sweep(BA, "lp", auto([(2, 500), (8, 6000), (24, 6000), (36, 7000), (76, 7000), (80, 600)]))
BA = filt(BA, "hp", 70)

# ------------------------------------------------------------------ vocal chops (formant synth)
def chop(m, n, vowel):
    env = adsr(n, 0.006, 0.12, 0.7, 0.12)
    L = len(env); t = np.arange(L) / SR
    f = mtof(m) * 2 ** ((-1.0 * np.exp(-t / 0.03) + 0.12 * np.sin(2 * np.pi * 5.5 * t)) / 12)
    src = saw(f, L) + saw(f * 1.004, L) + 0.3 * rng.uniform(-1, 1, L) * np.exp(-t / 0.02)
    y = sum(g * filt(src, "bp", fc, 6.0) for fc, g in VOWELS[vowel])
    y = filt(y, "hp", 200)
    return y * env

vowel_cycle = "aoaeauoa"
for bar in sorted(CHOPS):
    if (bar - 8) % 2:
        continue
    for i, (s16, l16, idx) in enumerate(CHOP):
        b = bar + s16 // 16
        tones = TONES[chord(b)]
        m = tones[0] + 12 if idx == 3 else tones[idx]
        g = 0.55 if 24 <= bar < 32 else 1.0
        add(CHP, T(bar, s16), chop(m, ns(l16) - 100, vowel_cycle[i % len(vowel_cycle)]), g)

# ------------------------------------------------------------------ lead (supersaw) + pluck double
def lead_note(m, n):
    env = adsr(n, 0.01, 0.35, 0.85, 0.3)[:, None]
    L = len(env); t = np.arange(L) / SR
    vib = 2 ** ((0.11 * np.sin(2 * np.pi * 5.2 * t) * np.clip((t - 0.2) / 0.25, 0, 1)) / 12)
    f = mtof(m) * vib
    return (supersaw(f, L, 9, 0.35) + 0.6 * supersaw(f / 2, L, 7, 0.3)) * env

def pluck(m, n):
    L = n + int(0.5 * SR); t = np.arange(L) / SR
    f = mtof(m)
    y = saw(f, L) + saw(f * 1.006, L) + 0.5 * sine(f * 2, L)
    y = fenv(y, 400, 6000, 0.08, 1.0) * np.exp(-t / 0.35)
    return y

for p0, bars, octave in LEAD_PHRASES:
    for (s8, l8, m) in MEL:
        if s8 >= bars * 2 * 4:
            continue
        n = ns(l8 * 2) - 150
        add(LD, T(p0, s8 * 2), lead_note(m, n), 1.0)
        if octave:
            add(LD, T(p0, s8 * 2), lead_note(m + 12, n), 0.28)
        add(PL, T(p0, s8 * 2), pluck(m + 12, n), 1.0)
LD = sweep(LD, "lp", auto([(24, 1100), (31.9, 2500), (32, 1500), (35.9, 6000), (36, 5200), (68, 5200)]), q=1.0)
PL = sweep(PL, "lp", auto([(24, 3000), (36, 6000), (68, 6000)]))

# ------------------------------------------------------------------ pads with tape wobble, vinyl
for bar in range(0, N_BARS, 1):
    c = chord(bar)
    n = int(BAR)
    t = np.arange(n + int(1.2 * SR)) / SR
    wob = 2 ** ((0.09 * np.sin(2 * np.pi * 0.6 * (t + bar * BAR / SR))) / 12)
    for m in PADV[c]:
        env = adsr(n, 0.15, 0.5, 0.8, 1.2)[:, None]
        add(PD, T(bar), supersaw(mtof(m) * wob[: len(env)], len(env), 7, 0.35) * env, 1.0)
PD = sweep(PD, "lp", auto([(0, 900), (8, 1800), (24, 2600), (32, 4000), (36, 3000), (68, 3200), (80, 700)]))

crackle = np.zeros(TOTAL)
pops = rng.integers(0, TOTAL, int(TOTAL / SR * 25))
crackle[pops] = rng.uniform(-1, 1, len(pops)) * rng.uniform(0.2, 1, len(pops)) ** 3
crackle = filt(filt(crackle, "hp", 1500), "lp", 9000) + filt(rng.standard_normal(TOTAL), "bp", 4000, 0.5) * 0.02
vin_level = np.interp(np.arange(TOTAL) / BAR, [0, 8, 9, 24, 25, 32, 34, 76, 80], [1, 1, 0.25, 0.25, 1, 1, 0.2, 0.2, 1])
VIN = st(crackle * vin_level)

# ------------------------------------------------------------------ FX
def riser(bar0, bars, g=1.0):
    n = int(bars * BAR)
    y = rng.uniform(-1, 1, (n, 2)) * (np.linspace(0, 1, n) ** 2.5)[:, None]
    y = sweep(y, "bp", auto([(0, 250), (bars, 9000)]), q=1.4)
    add(FX, T(bar0), y / np.abs(y).max(), g)

def snare_roll(bar0, bars, g=0.6):
    steps = bars * 16
    for i in range(steps):
        frac = i / steps
        if frac < 0.5 and i % 2:
            continue
        add(FX, T(bar0, i), filt(SN, "hp", 300 + 2500 * frac), g * (0.15 + 0.85 * frac) ** 2)

def impact():
    n = int(2.5 * SR); t = np.arange(n) / SR
    y = np.sin(2 * np.pi * np.cumsum(32 + 60 * np.exp(-t / 0.2)) / SR) * np.exp(-t / 0.8)
    y += filt(rng.uniform(-1, 1, n), "lp", 1500) * np.exp(-t / 0.3) * 0.5
    return np.tanh(1.5 * y)

def crash():
    n = int(3 * SR); t = np.arange(n) / SR
    y = filt(metal_noise(n)[:, None] * np.ones((1, 2)) + rng.uniform(-1, 1, (n, 2)), "hp", 3500)
    return y * np.exp(-t / 0.9)[:, None] / np.abs(y).max()

def downlifter(bar0, bars, g=0.6):
    n = int(bars * BAR)
    y = rng.uniform(-1, 1, (n, 2)) * (np.linspace(1, 0, n) ** 2)[:, None]
    y = sweep(y, "bp", auto([(0, 8000), (bars, 200)]), q=1.4)
    add(FX, T(bar0), y / np.abs(y).max(), g)

riser(32, 4, 0.9); snare_roll(32, 4); riser(6, 2, 0.5); downlifter(24, 2)
for b in (8, 24, 36, 52):
    add(FX, T(b), impact(), 0.8)
    add(FX, T(b), crash(), 0.4)

# ------------------------------------------------------------------ gain staging
def active_rms(x):
    per_bar = np.array([np.sqrt((x[T(b):T(b + 1)] ** 2).mean()) for b in range(N_BARS)])
    on = per_bar[per_bar > 0.15 * per_bar.max()]
    return on.mean() if len(on) else 1.0

TARGET = {"DK": 0.26, "HT": 0.055, "CLB": 0.065, "BA": 0.11, "SU": 0.085, "CHP": 0.095,
          "LD": 0.145, "PL": 0.065, "PD": 0.065, "VIN": 0.012}
buses = dict(DK=DK, HT=HT, CLB=CLB, BA=BA, SU=SU, CHP=CHP, LD=LD, PL=PL, PD=PD, VIN=VIN)
for k, x in buses.items():
    x *= TARGET[k] / active_rms(x)
FX *= 0.5 / np.abs(FX).max()

# ------------------------------------------------------------------ sidechain, space, master
sc = np.ones(TOTAL)
dt_ = np.arange(int(0.3 * SR)) / SR
duck = 1 - 0.85 * np.exp(-dt_ / 0.08)
for s in kick_times:
    seg = sc[s:s + len(duck)]
    seg[:] = np.minimum(seg, duck[: len(seg)])
sc = sc[:, None]

def pingpong(x, delay, fb=0.42, taps=6):
    y = np.zeros_like(x); g = 1.0
    mono = x.mean(axis=1)
    for i in range(1, taps + 1):
        g *= fb
        d = delay * i
        y[d:, i % 2] += mono[:-d] * g
    return filt(filt(y, "lp", 4000), "hp", 400)

hall = convolve(LD * 0.6 + PD * 0.7 + CHP * 0.9 + PL * 0.8 + CLB * 0.3 + FX * 0.3, reverb_ir(4.2, 300, 6000, 0.04))
room = convolve(HT * 0.3 + CLB * 0.4, reverb_ir(0.8, 500, 8000, 0.01))
dly = pingpong(CHP * 0.7 + PL * 0.6 + LD * 0.3, int(3 * S16))

mix = DK + (BA + SU + LD + PL + PD + CHP) * sc + HT + CLB + VIN + FX + (hall * 0.5 + dly * 0.3) * sc + room * 0.4

low = filt(filt(mix, "lp", 140), "lp", 140)
mix = (mix - low) + st(low.mean(axis=1))

def compress(x, thr_db=-16, ratio=2.5, tc=0.04):
    a = 1 - np.exp(-1 / (tc * SR))
    lvl = np.sqrt(lfilter([a], [1, a - 1], (x ** 2).mean(axis=1)) + 1e-12)
    over = np.maximum(0, 20 * np.log10(lvl) - thr_db)
    return x * (10 ** (-over * (1 - 1 / ratio) / 20))[:, None]

mix = filt(mix, "hp", 28)
mix /= np.abs(mix).max()
mix = compress(mix)
mix = filt(mix, "lp", 15500)
mix = np.tanh(mix * (1.5 / np.abs(mix).max()))
mix *= 0.95 / np.abs(mix).max()
fade = int(3 * SR)
mix[-fade:] *= np.linspace(1, 0, fade)[:, None] ** 2

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "track4")
with wave.open(out + ".wav", "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((mix * 32767).astype(np.int16).tobytes())
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", out + ".wav", "-b:a", "256k",
                "-metadata", "title=Lo Que Fuimos", out + ".mp3"], check=True)
print("duration %.1fs  peak %.2f  rms %.3f" % (len(mix) / SR, np.abs(mix).max(), np.sqrt((mix ** 2).mean())))
