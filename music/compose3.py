"""Third original track: hard techno / hard trance for the club.

152 BPM, F minor. Rumble kick, distorted 303-style acid line on an F pedal,
swung hats, rave stabs, dark pads, and one slow nostalgic lead in the breakdown/drop.
Progression (2 bars per chord): Fm - Db - Eb - Cm.
"""
import numpy as np
from scipy.signal import lfilter, fftconvolve
import subprocess, os, wave

SR = 44100
BPM = 152
BEAT = SR * 60 / BPM
S16 = BEAT / 4
BAR = BEAT * 4
N_BARS = 76
TOTAL = int(BAR * N_BARS + SR * 5)
rng = np.random.default_rng(23)
SWING = 0.08            # fraction of a 16th that off-16ths are delayed

def T(bar, s16=0.0, swing=False):
    if swing and int(s16) % 2 == 1:
        s16 += SWING
    return int(round(bar * BAR + s16 * S16))

def ns(n16):
    return int(round(n16 * S16))

def bus():
    return np.zeros((TOTAL, 2))

def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12)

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

# ------------------------------------------------------------------ arrangement
# 0-16 intro | 16-32 groove | 32-40 breakdown | 40-44 build | 44-68 drop | 68-76 outro
KICK = set(range(0, 32)) | set(range(44, 75))
CLAP = set(range(8, 32)) | set(range(44, 72))
OFFHAT = set(range(4, 32)) | set(range(44, 74))
HATS16 = set(range(8, 32)) | set(range(40, 72))
RIDE = set(range(24, 32)) | set(range(52, 68))
PERC = set(range(12, 32)) | set(range(44, 72))
ACID = set(range(4, 32)) | set(range(36, 76))
STABS = set(range(16, 32)) | set(range(52, 68))
LEAD_PHRASES = [(32, 8), (40, 4), (44, 8), (52, 8), (60, 8)]

PROG = ["Fm", "Db", "Eb", "Cm"]
PADV = {"Fm": [53, 60, 65, 68], "Db": [53, 61, 65, 68], "Eb": [55, 63, 67, 70], "Cm": [55, 60, 63, 67]}
STABV = {"Fm": [65, 68, 72, 77], "Db": [65, 68, 73, 77], "Eb": [67, 70, 75, 79], "Cm": [67, 72, 75, 79]}

def chord(bar):
    rel = bar - 44 if bar >= 44 else bar
    return PROG[(rel // 2) % 4] if bar >= 16 else "Fm"

# lead: (start beat, length beats, midi) over an 8-bar phrase
LEAD = [
    (0, 1.5, 72), (1.5, 0.5, 75), (2, 2, 77), (4, 1.5, 80), (5.5, 0.5, 79), (6, 2, 75),
    (8, 1.5, 77), (9.5, 0.5, 80), (10, 2, 82), (12, 3, 80), (15, 1, 77),
    (16, 1.5, 79), (17.5, 0.5, 82), (18, 2, 84), (20, 1.5, 82), (21.5, 0.5, 79), (22, 2, 75),
    (24, 4, 79), (28, 2, 75), (30, 2, 72),
]

DK, RUM, HT, CLB, PC, AC, SB, PD, LD, ATM, FX = (bus() for _ in range(11))
kick_times = []

# ------------------------------------------------------------------ drums
def kick():
    n = int(0.28 * SR); t = np.arange(n) / SR
    f = 52 + 150 * np.exp(-t / 0.022) + 900 * np.exp(-t / 0.002)
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.13)
    y = np.tanh(4.0 * y) / np.tanh(4.0)
    y = filt(y, "lp", 6000)
    y[-500:] *= np.linspace(1, 0, 500)
    return y / np.abs(y).max()

def metal_noise(n, fcs=(3050, 4100, 5270, 6830, 8160, 9400)):
    t = np.arange(n) / SR
    y = sum(np.sign(np.sin(2 * np.pi * f * t + rng.random() * 6)) for f in fcs) / len(fcs)
    return y * 0.6 + rng.uniform(-1, 1, n) * 0.6

def hat(decay, hp=7500):
    n = int(decay * 7 * SR); t = np.arange(n) / SR
    y = filt(metal_noise(n), "hp", hp) * np.exp(-t / decay)
    return y / np.abs(y).max()

def clap():
    n = int(0.35 * SR); t = np.arange(n) / SR
    env = np.zeros(n)
    for off, dec in ((0, 0.004), (0.011, 0.004), (0.02, 0.004), (0.028, 0.13)):
        k = int(off * SR)
        env[k:] += np.exp(-t[: n - k] / dec)
    y = filt(filt(rng.uniform(-1, 1, n), "bp", 1100, 0.7), "hp", 500) * env
    return np.tanh(2 * y / np.abs(y).max())

def tok():
    n = int(0.12 * SR); t = np.arange(n) / SR
    y = np.sin(2 * np.pi * 820 * t) * np.exp(-t / 0.018)
    y += filt(rng.uniform(-1, 1, n), "bp", 2400, 2) * np.exp(-t / 0.01) * 0.7
    return y / np.abs(y).max()

def ride():
    n = int(0.8 * SR); t = np.arange(n) / SR
    y = filt(metal_noise(n, (2950, 4370, 5310, 6880, 8110, 10300)), "hp", 5000) * np.exp(-t / 0.3)
    return y / np.abs(y).max()

def snare():
    n = int(0.2 * SR); t = np.arange(n) / SR
    y = 0.7 * filt(rng.uniform(-1, 1, n), "bp", 2800, 0.6) * np.exp(-t / 0.07)
    y += 0.4 * np.sin(2 * np.pi * 200 * t) * np.exp(-t / 0.03)
    return y / np.abs(y).max()

KI, OH, CHH, CLP, TOK, RD, SN = kick(), hat(0.055, 6500), hat(0.014, 8500), clap(), tok(), ride(), snare()
HAT_VEL = [0.9, 0.35, 0.6, 0.4, 0.85, 0.3, 0.65, 0.45, 0.9, 0.35, 0.6, 0.4, 0.85, 0.3, 0.7, 0.5]
TOK_PAT = {3: 0.8, 7: 0.5, 10: 0.9, 14: 0.6}

for bar in range(N_BARS):
    for beat in range(4):
        if bar in KICK and not (bar == 74 and beat > 1):
            s = T(bar, beat * 4)
            add(DK, s, KI)
            kick_times.append(s)
        if bar in CLAP and beat in (1, 3):
            add(CLB, T(bar, beat * 4) + int(0.004 * SR), CLP, 1.0)
        if bar in OFFHAT:
            add(HT, T(bar, beat * 4 + 2), OH, 0.9 * rng.uniform(0.85, 1.0))
    for s16 in range(16):
        if bar in HATS16:
            v = HAT_VEL[s16] * rng.uniform(0.8, 1.0)
            if bar in range(40, 44):
                v *= 0.4 + 0.6 * ((bar - 40) * 16 + s16) / 64
            add(HT, T(bar, s16, swing=True), CHH, 0.45 * v)
        if bar in PERC and s16 in TOK_PAT:
            add(PC, T(bar, s16, swing=True), TOK, TOK_PAT[s16] * rng.uniform(0.8, 1.0))
        if bar in RIDE and s16 % 4 == 2:
            add(HT, T(bar, s16), RD, 0.35)

# kick returns filtered in the last two bars of the build, as a teaser
for bar in (42, 43):
    for beat in range(4):
        add(DK, T(bar, beat * 4), filt(KI, "lp", 300 + 600 * (bar - 42)), 0.6)

# ------------------------------------------------------------------ rumble (reverb-ed, distorted, ducked kick)
rum_src = convolve(DK, reverb_ir(1.6, lo=30, hi=400, predelay=0.0))
rum = filt(filt(rum_src.mean(axis=1), "lp", 120), "hp", 35)
rum = np.tanh(rum * 6.0 / (np.abs(rum).max() + 1e-9))
rum = filt(rum, "lp", 140)
duck_env = np.ones(TOTAL)
dlen = int(BEAT * 0.55); dcurve = np.sin(np.linspace(0, np.pi / 2, dlen)) ** 2
for s in kick_times:
    seg = duck_env[s:s + dlen]
    seg[:] = np.minimum(seg, dcurve[: len(seg)])
RUM = st(rum * duck_env)

# ------------------------------------------------------------------ acid line (303-style)
# 2-bar pattern: (note offset from F2, accent, slide); None = rest
P1 = [(0, 1, 0), (0, 0, 0), (12, 0, 1), (0, 0, 0), None, (3, 0, 0), (0, 1, 0), (7, 0, 1),
      (0, 0, 0), None, (10, 1, 0), (0, 0, 0), (12, 0, 1), (7, 0, 0), (0, 1, 0), (3, 0, 0)]
P2 = [(0, 1, 0), (0, 0, 0), (12, 0, 1), (0, 0, 0), None, (3, 0, 0), (0, 1, 0), (7, 0, 1),
      (0, 0, 0), (0, 0, 0), (10, 1, 0), (0, 0, 1), (5, 0, 1), (7, 1, 0), (10, 0, 1), (12, 1, 0)]
BASE = 41  # F2

freq = np.full(TOTAL, mtof(BASE))
amp = np.zeros(TOTAL)
cut_env = np.zeros(TOTAL)
prev_f = mtof(BASE)
for bar in sorted(ACID):
    pat = P1 if bar % 2 == 0 else P2
    for s16, ev in enumerate(pat):
        a = T(bar, s16, swing=True); b = T(bar, s16 + 1, swing=True)
        n = b - a
        if ev is None:
            continue
        off, acc, slide = ev
        f = mtof(BASE + off)
        nxt = pat[(s16 + 1) % 16]
        legato = nxt is not None and nxt[2] == 1
        if slide:
            k = np.arange(n)
            freq[a:b] = f * (prev_f / f) ** np.exp(-k / (0.025 * SR))
        else:
            freq[a:b] = f
        prev_f = f
        gate_n = n if legato else int(n * 0.6)
        e = np.zeros(n)
        e[:gate_n] = 1.0
        if gate_n < n:
            k = min(200, n - gate_n)
            e[gate_n:gate_n + k] = np.linspace(1, 0, k)
        amp[a:b] = np.maximum(amp[a:b], e * (1.0 if acc else 0.7))
        t = np.arange(b - a + int(0.25 * SR)) / SR
        ce = (1.6 if acc else 0.8) * np.exp(-t / (0.07 if acc else 0.12))
        if slide:
            ce *= 0.5
        end = min(TOTAL, a + len(ce))
        cut_env[a:end] = np.maximum(cut_env[a:end], ce[: end - a])
        if nxt is None:
            freq[b:b + n] = f  # hold pitch into a following rest
amp = lfilter([0.02], [1, -0.98], amp)  # de-click
acid_osc = saw(freq, TOTAL) * amp

acid_base = auto([(4, 180), (16, 420), (31.9, 1100), (32, 300), (36, 250), (43.9, 900),
                  (44, 700), (56, 1400), (67.9, 1900), (68, 900), (76, 250)])
acid = np.zeros(TOTAL)
zi = np.zeros(2)
blk = 32
for s in range(0, TOTAL, blk):
    fc = acid_base(s / BAR) * (1 + 4.0 * cut_env[s])
    b_, a_ = biquad("lp", fc, 7.0)
    acid[s:s + blk], zi = lfilter(b_, a_, acid_osc[s:s + blk], zi=zi)
acid = np.tanh(3.0 * acid / (np.abs(acid).max() + 1e-9))
acid = filt(acid, "hp", 70)
AC = st(acid)

# ------------------------------------------------------------------ rave stabs
def stab(c, n):
    out = np.zeros((n, 2))
    for m in STABV[c]:
        out += supersaw(mtof(m), n, 5, 0.3)
    out += st(saw(mtof(STABV[c][0] - 12), n)) * 0.7
    out = fenv(out, 500, 5500, 0.07, 1.2)
    return np.tanh(1.5 * out) * fit(adsr(n - 400, 0.001, 0.12, 0.35, 0.009), n)[:, None]

for bar in STABS:
    if bar % 2:
        continue
    for s16 in (0, 3, 6, 10):
        add(SB, T(bar, s16), stab(chord(bar), ns(2)), 1.0)

# ------------------------------------------------------------------ dark pads / drone and atmosphere
for bar in range(0, N_BARS, 2):
    n = int(BAR * 2) if bar < 74 else int(BAR * 2)
    c = chord(bar)
    notes = PADV[c] if bar >= 16 else [41, 53, 60]
    for m in notes:
        env = adsr(n, 0.8, 0.5, 0.85, 1.5)[:, None]
        add(PD, T(bar), supersaw(mtof(m), len(env), 7, 0.4) * env, 1.0)
PD = sweep(PD, "lp", auto([(0, 400), (16, 900), (32, 1600), (40, 2600), (44, 1400), (68, 1600), (76, 300)]), q=1.0)
lfo = 0.75 + 0.25 * np.sin(2 * np.pi * np.arange(TOTAL) / (BAR * 2))
PD *= lfo[:, None]

noise = rng.standard_normal((TOTAL, 2))
ATM = sweep(noise, "bp", lambda bar: 1500 + 1200 * np.sin(bar * 0.4), q=2.0)
ATM *= (0.5 + 0.5 * np.sin(2 * np.pi * np.arange(TOTAL) / (BAR * 3.7)))[:, None]

# ------------------------------------------------------------------ nostalgic lead
def lead_note(m, n):
    env = adsr(n, 0.02, 0.4, 0.85, 0.35)[:, None]
    L = len(env); t = np.arange(L) / SR
    vib = 2 ** ((0.1 * np.sin(2 * np.pi * 5 * t) * np.clip((t - 0.25) / 0.3, 0, 1)) / 12)
    f = mtof(m) * vib
    y = supersaw(f, L, 9, 0.35) + 0.6 * supersaw(f / 2, L, 7, 0.3)
    return y * env

for p0, bars in LEAD_PHRASES:
    for (b0, lb, m) in LEAD:
        if b0 >= bars * 4:
            continue
        add(LD, T(p0, b0 * 4), lead_note(m, ns(lb * 4) - 200), 1.0)
        if p0 >= 60:
            add(LD, T(p0, b0 * 4), lead_note(m + 12, ns(lb * 4) - 200), 0.3)
LD = sweep(LD, "lp", auto([(32, 900), (39.9, 1800), (40, 1200), (43.9, 5000), (44, 3800), (68, 4200)]), q=1.1)
LD = np.tanh(1.6 * LD / np.abs(LD).max())

# ------------------------------------------------------------------ FX
def riser(bar0, bars, g=1.0):
    n = int(bars * BAR)
    y = rng.uniform(-1, 1, (n, 2)) * (np.linspace(0, 1, n) ** 2.5)[:, None]
    y = sweep(y, "bp", auto([(0, 250), (bars, 8000)]), q=1.4)
    add(FX, T(bar0), y / np.abs(y).max(), g)

def snare_roll(bar0, bars, g=0.6):
    steps = bars * 16
    for i in range(steps):
        frac = i / steps
        if frac < 0.5 and i % 2:
            continue
        add(FX, T(bar0, i), filt(SN, "hp", 300 + 2500 * frac), g * (0.15 + 0.85 * frac) ** 2)

def impact(g=1.0):
    n = int(2.5 * SR); t = np.arange(n) / SR
    y = np.sin(2 * np.pi * np.cumsum(32 + 60 * np.exp(-t / 0.2)) / SR) * np.exp(-t / 0.8)
    y += filt(rng.uniform(-1, 1, n), "lp", 1500) * np.exp(-t / 0.3) * 0.5
    return np.tanh(1.5 * y) * g

def crash():
    n = int(3 * SR); t = np.arange(n) / SR
    y = filt(metal_noise(n) [:, None] * np.ones((1, 2)) + rng.uniform(-1, 1, (n, 2)), "hp", 3500)
    return y * np.exp(-t / 0.9)[:, None] / np.abs(y).max()

riser(40, 4, 0.9); snare_roll(40, 4); riser(30, 2, 0.5)
for b in (16, 32, 44):
    add(FX, T(b), impact(), 0.8)
    add(FX, T(b), crash(), 0.4)

# ------------------------------------------------------------------ gain staging
def active_rms(x):
    per_bar = np.array([np.sqrt((x[T(b):T(b + 1)] ** 2).mean()) for b in range(N_BARS)])
    on = per_bar[per_bar > 0.15 * per_bar.max()]
    return on.mean() if len(on) else 1.0

TARGET = {"DK": 0.30, "RUM": 0.12, "HT": 0.058, "CLB": 0.065, "PC": 0.036, "AC": 0.11,
          "SB": 0.055, "PD": 0.05, "LD": 0.10, "ATM": 0.008}
buses = dict(DK=DK, RUM=RUM, HT=HT, CLB=CLB, PC=PC, AC=AC, SB=SB, PD=PD, LD=LD, ATM=ATM)
for k, x in buses.items():
    x *= TARGET[k] / active_rms(x)
FX *= 0.5 / np.abs(FX).max()

# ------------------------------------------------------------------ sidechain, space, master
sc = np.ones(TOTAL)
dt_ = np.arange(int(0.3 * SR)) / SR
duck = 1 - 0.85 * np.exp(-dt_ / 0.09)
for s in kick_times:
    seg = sc[s:s + len(duck)]
    seg[:] = np.minimum(seg, duck[: len(seg)])
sc = sc[:, None]

def pingpong(x, delay, fb=0.4, taps=5):
    y = np.zeros_like(x); g = 1.0
    mono = x.mean(axis=1)
    for i in range(1, taps + 1):
        g *= fb
        d = delay * i
        y[d:, i % 2] += mono[:-d] * g
    return filt(filt(y, "lp", 3500), "hp", 400)

hall = convolve(LD * 0.7 + PD * 0.6 + SB * 0.8 + CLB * 0.35 + AC * 0.15 + FX * 0.3, reverb_ir(4.0, 300, 5000, 0.04))
room = convolve(HT * 0.3 + PC * 0.6 + CLB * 0.4, reverb_ir(0.9, 500, 8000, 0.01))
dly = pingpong(SB * 0.6 + AC * 0.35 + LD * 0.3, int(3 * S16))

mix = DK + RUM + (AC + SB + PD + LD) * sc + HT + CLB + PC + ATM + FX + (hall * 0.5 + dly * 0.25) * sc + room * 0.4

# mono low end
low = filt(filt(mix, "lp", 140), "lp", 140)
mix = (mix - low) + st(low.mean(axis=1))

def compress(x, thr_db=-16, ratio=3.0, tc=0.04):
    a = 1 - np.exp(-1 / (tc * SR))
    lvl = np.sqrt(lfilter([a], [1, a - 1], (x ** 2).mean(axis=1)) + 1e-12)
    over = np.maximum(0, 20 * np.log10(lvl) - thr_db)
    g = 10 ** (-over * (1 - 1 / ratio) / 20)
    return x * g[:, None]

mix = filt(mix, "hp", 28)
mix /= np.abs(mix).max()
mix = compress(mix)
mix = filt(mix, "lp", 15000)
mix = np.tanh(mix * (1.6 / np.abs(mix).max()))
mix *= 0.95 / np.abs(mix).max()
fade = int(3 * SR)
mix[-fade:] *= np.linspace(1, 0, fade)[:, None] ** 2

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "track3")
with wave.open(out + ".wav", "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((mix * 32767).astype(np.int16).tobytes())
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", out + ".wav", "-b:a", "256k",
                "-metadata", "title=Nave Industrial", out + ".mp3"], check=True)
print("duration %.1fs  peak %.2f  rms %.3f" % (len(mix) / SR, np.abs(mix).max(), np.sqrt((mix ** 2).mean())))
