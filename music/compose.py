"""Original nostalgic-trance / makina-flavoured track, synthesised from scratch.

150 BPM, A minor, progression Am - F - C - G. Around 2 minutes long.
Every sound (kick, bass, supersaws, pads, plucks, FX) is generated here with numpy.
"""
import numpy as np
from scipy.signal import lfilter, fftconvolve
import subprocess, sys, os

SR = 44100
BPM = 150
BEAT = int(SR * 60 / BPM)        # 17640 samples
S16 = BEAT // 4                  # 4410 samples
BAR = BEAT * 4
N_BARS = 75
TOTAL = BAR * N_BARS + SR * 4    # 4 s of tail
rng = np.random.default_rng(7)

def bus():
    return np.zeros((TOTAL, 2))

def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12)

def t_of(bar, step16=0):
    return int(bar * BAR + step16 * S16)

# ---------------------------------------------------------------- oscillators
def saw(freq, n, phase0=0.0):
    dt = freq / SR
    ph = (phase0 + dt * np.arange(n)) % 1.0
    y = 2 * ph - 1
    m = ph < dt
    t = ph[m] / dt
    y[m] -= t + t - t * t - 1
    m = ph > 1 - dt
    t = (ph[m] - 1) / dt
    y[m] -= t * t + t + t + 1
    return y

def adsr(n_on, a, d, s, r):
    a_n, d_n, r_n = max(1, int(a * SR)), max(1, int(d * SR)), max(1, int(r * SR))
    env = np.full(n_on + r_n, s)
    seg = np.concatenate([np.linspace(0, 1, a_n), 1 - (1 - s) * (1 - np.exp(-5 * np.linspace(0, 1, d_n)))])
    k = min(len(seg), n_on)
    env[:k] = seg[:k]
    last = env[k - 1] if k > 0 else 0
    env[n_on:] = last * np.exp(-6 * np.linspace(0, 1, r_n))
    return env

def supersaw(freq, n, voices=7, detune=0.22, width=0.9):
    cents = np.linspace(-1, 1, voices) * detune * 100 * 0.5
    out = np.zeros((n, 2))
    for i, c in enumerate(cents):
        f = freq * 2 ** (c / 1200)
        y = saw(f, n, rng.random())
        pan = 0.5 + width * 0.5 * (np.linspace(-1, 1, voices)[i])
        out[:, 0] += y * np.sqrt(1 - pan)
        out[:, 1] += y * np.sqrt(pan)
    return out / np.sqrt(voices)

# ---------------------------------------------------------------- filters
def biquad(kind, fc, q=0.707):
    fc = min(fc, SR * 0.45)
    w = 2 * np.pi * fc / SR
    al = np.sin(w) / (2 * q)
    c = np.cos(w)
    if kind == "lp":
        b = [(1 - c) / 2, 1 - c, (1 - c) / 2]
    elif kind == "hp":
        b = [(1 + c) / 2, -(1 + c), (1 + c) / 2]
    else:  # band-pass
        b = [al, 0, -al]
    a = [1 + al, -2 * c, 1 - al]
    return np.array(b) / a[0], np.array(a) / a[0]

def filt(x, kind, fc, q=0.707):
    b, a = biquad(kind, fc, q)
    return lfilter(b, a, x, axis=0)

def auto(points):
    """Piecewise automation over the song: points = [(bar, value), ...] (log-interp)."""
    bars, vals = zip(*points)
    return lambda bar: float(np.exp(np.interp(bar, bars, np.log(vals))))

def sweep(x, kind, curve, q=0.707, block=512):
    """Time-varying biquad; curve(bar) -> cutoff."""
    y = np.zeros_like(x)
    zi = np.zeros((2, x.shape[1]))
    for s in range(0, len(x), block):
        b, a = biquad(kind, curve(s / BAR), q)
        y[s:s + block], zi = lfilter(b, a, x[s:s + block], axis=0, zi=zi)
    return y

def add(dst, start, sig, gain=1.0):
    if sig.ndim == 1:
        sig = np.stack([sig, sig], axis=1)
    end = min(len(dst), start + len(sig))
    dst[start:end] += sig[:end - start] * gain

# ---------------------------------------------------------------- harmony
PROG = ["Am", "F", "C", "G"]
ROOT = {"Am": 45, "F": 41, "C": 48, "G": 43}
PAD = {"Am": [57, 60, 64, 69], "F": [57, 60, 65, 69], "C": [55, 60, 64, 67], "G": [55, 59, 62, 67]}
ARP = {"Am": [69, 72, 76, 81], "F": [65, 69, 72, 77], "C": [67, 72, 76, 79], "G": [67, 71, 74, 79]}
ARP_PAT = [0, 1, 2, 3, 2, 1, 2, 3, 0, 2, 1, 3, 2, 1, 3, 2]
chord_at = lambda bar: PROG[bar % 4]

# melody: (start in 8ths, length in 8ths, midi) over an 8-bar phrase
MEL = [
    (0, 1, 76), (1, 1, 81), (2, 2, 84), (4, 1, 83), (5, 1, 81), (6, 2, 76),
    (8, 1, 77), (9, 1, 81), (10, 2, 84), (12, 1, 86), (13, 1, 84), (14, 2, 81),
    (16, 1, 79), (17, 1, 84), (18, 2, 88), (20, 1, 86), (21, 1, 84), (22, 2, 79),
    (24, 2, 83), (26, 2, 86), (28, 1, 83), (29, 1, 81), (30, 2, 79),
    (32, 1, 76), (33, 1, 81), (34, 2, 84), (36, 1, 83), (37, 1, 81), (38, 2, 76),
    (40, 1, 77), (41, 1, 81), (42, 2, 84), (44, 1, 86), (45, 1, 84), (46, 2, 81),
    (48, 2, 88), (50, 1, 86), (51, 1, 84), (52, 2, 79), (54, 2, 84),
    (56, 3, 83), (59, 1, 86), (60, 4, 88),
]

# ---------------------------------------------------------------- arrangement
KICK_BARS = set(range(0, 16)) | set(range(32, 48)) | set(range(52, 74))
CLAP_BARS = set(range(8, 16)) | set(range(32, 48)) | set(range(52, 72))
OHAT_BARS = set(range(8, 16)) | set(range(32, 48)) | set(range(52, 72))
BASS_BARS = set(range(0, 16)) | set(range(32, 48)) | set(range(52, 72))
ARP_BARS = set(range(0, 48)) | set(range(52, 74))
PAD_BARS = set(range(16, 75))
LEAD_PHRASES = [24, 32, 40, 52, 60]          # supersaw lead phrase starts
PLUCK_PHRASES = [16, 24, 48]                # piano-ish pluck phrase starts
MAKINA_BARS = set(range(52, 68))            # bouncy offbeat stabs

drums, bass_b, pads, lead, arp_b, fx, pluck_b = (bus() for _ in range(7))

# ---- drums
def kick():
    n = int(0.38 * SR); t = np.arange(n) / SR
    f = 46 + 190 * np.exp(-t / 0.028)
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.16)
    y = np.tanh(2.2 * y) / np.tanh(2.2)
    y[: int(0.002 * SR)] += rng.uniform(-1, 1, int(0.002 * SR)) * 0.4
    return y

def clap():
    n = int(0.25 * SR); t = np.arange(n) / SR
    env = np.zeros(n)
    for off in (0, 0.009, 0.018):
        k = int(off * SR)
        env[k:] += np.exp(-(t[: n - k]) / (0.006 if off < 0.018 else 0.09))
    y = filt(rng.uniform(-1, 1, n), "bp", 1400, 0.9) * env
    return y / np.abs(y).max()

def hat(decay):
    n = int((decay * 6) * SR); t = np.arange(n) / SR
    y = filt(rng.uniform(-1, 1, n), "hp", 7500) * np.exp(-t / decay)
    return y / np.abs(y).max()

def snare():
    n = int(0.15 * SR); t = np.arange(n) / SR
    y = 0.6 * filt(rng.uniform(-1, 1, n), "bp", 2500, 0.6) * np.exp(-t / 0.05)
    y += 0.4 * np.sin(2 * np.pi * 190 * t) * np.exp(-t / 0.03)
    return y / np.abs(y).max()

def crash():
    n = int(2.5 * SR); t = np.arange(n) / SR
    y = filt(rng.uniform(-1, 1, (n, 2)), "hp", 4000) * np.exp(-t / 0.7)[:, None]
    return y / np.abs(y).max()

K, CL, CH, OH, SN = kick(), clap(), hat(0.018), hat(0.07), snare()
for bar in range(N_BARS):
    for beat in range(4):
        s = t_of(bar, beat * 4)
        if bar in KICK_BARS:
            add(drums, s, K, 0.5)
        if bar in CLAP_BARS and beat in (1, 3):
            add(drums, s, CL, 0.24)
        if bar in KICK_BARS:
            add(drums, s + S16 * 2, OH if bar in OHAT_BARS else CH, 0.10 if bar in OHAT_BARS else 0.08)
            for st in (1, 3):
                add(drums, s + S16 * st, CH, 0.035)

def snare_roll(bar0, bars, gain=0.35):
    total = bars * 16
    for i in range(total * 2):  # 32nd grid
        frac = i / (total * 2)
        div = 8 if frac < 0.25 else 4 if frac < 0.5 else 2 if frac < 0.8 else 1
        if i % div == 0:
            add(fx, t_of(bar0) + i * S16 // 2, SN, gain * (0.25 + 0.75 * frac) ** 1.5)

def riser(bar0, bars, gain=0.25):
    n = bars * BAR
    y = rng.uniform(-1, 1, (n, 2)) * np.linspace(0, 1, n)[:, None] ** 2
    y = sweep(y, "bp", auto([(0, 300), (bars, 9000)]), q=1.5)
    add(fx, t_of(bar0), y / np.abs(y).max(), gain)

snare_roll(28, 4); riser(28, 4)
snare_roll(50, 2, 0.3); riser(48, 4, 0.2)
riser(14, 2, 0.15)
for b in (16, 32, 52, 74):
    add(fx, t_of(b), crash(), 0.25)

# ---- bass: offbeat in intro, rolling (3 of every 4 sixteenths) afterwards
def bass_note(m, n):
    y = saw(mtof(m), n) + 0.5 * np.sin(2 * np.pi * mtof(m - 12) * np.arange(n) / SR)
    return y * adsr(n - int(0.01 * SR), 0.002, 0.05, 0.7, 0.01)[:n]

for bar in BASS_BARS:
    root = ROOT[chord_at(bar)]
    for beat in range(4):
        steps = [2] if bar < 8 else [1, 2, 3]
        for st in steps:
            n = S16 * (2 if bar < 8 else 1)
            m = root + (12 if (bar in MAKINA_BARS and st == 3 and beat % 2) else 0)
            add(bass_b, t_of(bar, beat * 4 + st), bass_note(m, n), 0.32)
bass_b = filt(bass_b, "lp", 1100, 1.0)

# ---- pads
for bar in PAD_BARS:
    n = BAR if bar < 74 else BAR * 2
    for m in PAD[chord_at(bar)]:
        env = adsr(n, 0.25, 0.4, 0.8, 0.6)[:, None]
        add(pads, t_of(bar), supersaw(mtof(m), len(env), 5, 0.3) * env, 0.15)
pads = sweep(pads, "lp", auto([(16, 900), (24, 1400), (31.9, 4500), (32, 3200), (48, 3200),
                               (49, 1500), (52, 3500), (68, 3500), (75, 700)]))

# ---- arp
for bar in ARP_BARS:
    notes = ARP[chord_at(bar)]
    for st in range(16):
        m = notes[ARP_PAT[st]]
        n = S16
        env = adsr(n, 0.002, 0.09, 0.15, 0.1)
        y = saw(mtof(m), len(env)) * env
        add(arp_b, t_of(bar, st), y, 0.2)
arp_b = sweep(arp_b, "lp", auto([(0, 350), (8, 1800), (16, 4200), (17, 1300), (28, 1500), (32, 7000),
                                 (48, 7000), (49, 900), (52, 6500), (68, 6500), (74, 500)]), q=1.4)

# ---- pluck (piano-like) for breakdown / bridge
def pluck(m, n):
    n2 = n + int(0.8 * SR); t = np.arange(n2) / SR
    f = mtof(m)
    y = sum(np.sin(2 * np.pi * k * f * t) * np.exp(-t * (1.5 + 1.8 * k)) / k for k in range(1, 7))
    return y

for p0 in PLUCK_PHRASES:
    for (s8, l8, m) in MEL:
        bar = p0 + s8 // 8
        if bar >= p0 + (4 if p0 == 48 else 8):
            continue
        add(pluck_b, t_of(p0, s8 * 2), pluck(m, l8 * 2 * S16), 0.35)

# ---- supersaw lead
for p0 in LEAD_PHRASES:
    octave_up = p0 >= 52
    for (s8, l8, m) in MEL:
        n = l8 * 2 * S16 - int(0.01 * SR)
        env = adsr(n, 0.004, 0.2, 0.75, 0.18)[:, None]
        y = supersaw(mtof(m), len(env), 9, 0.28)
        y += 0.5 * supersaw(mtof(m - 12), len(env), 5, 0.2)
        if octave_up:
            y += 0.35 * supersaw(mtof(m + 12), len(env), 5, 0.2)
        add(lead, t_of(p0, s8 * 2), y * env, 0.40)

# makina offbeat stabs (drop 2)
for bar in MAKINA_BARS:
    for beat in range(4):
        n = int(S16 * 1.3)
        for m in PAD[chord_at(bar)][:3]:
            env = adsr(n, 0.001, 0.06, 0.4, 0.05)[:, None]
            y = supersaw(mtof(m + 12), len(env), 5, 0.15) * env
            add(lead, t_of(bar, beat * 4 + 2), y, 0.12)

lead = sweep(lead, "lp", auto([(24, 700), (31.9, 6000), (32, 9000), (48, 9000), (52, 9500), (75, 9500)]))

# ---------------------------------------------------------------- FX & mix
def pingpong(x, delay_s, fb=0.42, taps=6):
    d = int(delay_s * SR); y = np.zeros_like(x)
    g = 1.0
    for i in range(1, taps + 1):
        g *= fb
        src = x[:-d * i] if d * i < len(x) else x[:0]
        ch = i % 2
        y[d * i:, ch] += src[:, 0] * g * 0.5 + src[:, 1] * g * 0.5
    return filt(y, "lp", 5000)

def reverb(x, seconds=2.6, gain=0.3):
    n = int(seconds * SR); t = np.arange(n) / SR
    ir = rng.standard_normal((n, 2)) * np.exp(-t / (seconds / 6.9))[:, None]
    ir = filt(filt(ir, "lp", 6000), "hp", 250)
    ir /= np.sqrt((ir ** 2).sum(axis=0))
    return np.stack([fftconvolve(x[:, c], ir[:, c])[: len(x)] for c in range(2)], axis=1) * gain

# sidechain pump from the kick grid
sc = np.ones(TOTAL)
duck_t = np.arange(int(0.3 * SR)) / SR
duck = 1 - 0.7 * np.exp(-duck_t / 0.09)
for bar in KICK_BARS:
    for beat in range(4):
        s = t_of(bar, beat * 4)
        sc[s:s + len(duck)] = np.minimum(sc[s:s + len(duck)], duck)
sc = sc[:, None]

music = bass_b * sc + (pads + lead) * sc + arp_b * sc + pluck_b
dly = pingpong(lead * 0.6 + arp_b * 0.8 + pluck_b, delay_s=3 * S16 / SR)
verb = reverb(pads * 0.6 + lead * 0.8 + pluck_b * 1.2 + arp_b * 0.4 + fx * 0.3 + drums * 0.05)
mix = drums + fx + music + dly * 0.35 * sc + verb * sc

# master: gentle high-pass, glue saturation, normalise
mix = filt(mix, "hp", 28)
mix = np.tanh(mix * (1.25 / np.abs(mix).max()))
mix *= 0.93 / np.abs(mix).max()
fade = int(3.5 * SR)
mix[-fade:] *= np.linspace(1, 0, fade)[:, None] ** 2

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "track")
pcm = (mix * 32767).astype(np.int16)
import wave
with wave.open(out + ".wav", "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", out + ".wav", "-b:a", "256k",
                "-metadata", "title=Horizonte de Cristal", out + ".mp3"], check=True)
print("duration %.1fs  peak %.2f  rms %.3f" % (len(mix) / SR, np.abs(mix).max(), np.sqrt((mix ** 2).mean())))
