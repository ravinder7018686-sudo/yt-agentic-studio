"""Original music and sound effects for the stickman Shorts.

Everything is synthesised here from sine waves and noise, so there is nothing
to license or credit. Effect times follow the animation in src/Stickman.jsx.
"""
import math
import random
import wave
from array import array

RATE = 24000
TAU = 2 * math.pi


class Track:
    def __init__(self, seconds):
        self.data = [0.0] * max(1, int(seconds * RATE))

    def tone(self, start, freq, length, vol, decay=0.0, attack=0.005,
             end_freq=None, harmonic=0.0):
        first = int(start * RATE)
        count = int(length * RATE)
        phase = 0.0
        for i in range(count):
            index = first + i
            if index >= len(self.data):
                break
            t = i / RATE
            f = freq if end_freq is None else freq + (end_freq - freq) * i / count
            phase += TAU * f / RATE
            env = min(1.0, t / attack) * min(1.0, (length - t) / 0.02 if length > 0.02 else 1.0)
            if decay:
                env *= math.exp(-t * decay)
            value = math.sin(phase) + harmonic * math.sin(2 * phase)
            if index >= 0:
                self.data[index] += value * env * vol

    def noise(self, start, length, vol, smooth=0.0, decay=0.0, attack=0.005, seed=1):
        """smooth near 1 gives a dull rumble, near 0 a bright hiss."""
        rng = random.Random(seed)
        first = int(start * RATE)
        count = int(length * RATE)
        last = 0.0
        gain = 1.0 + smooth * 3
        for i in range(count):
            index = first + i
            if index >= len(self.data):
                break
            t = i / RATE
            last = last * smooth + rng.uniform(-1, 1) * (1 - smooth)
            env = min(1.0, t / attack, max(0.0, (length - t) / min(0.2, length)))
            if decay:
                env *= math.exp(-t * decay)
            if index >= 0:
                self.data[index] += last * gain * env * vol

    def save(self, path, peak):
        top = max(1e-9, max(abs(v) for v in self.data))
        scale = peak / top * 32767
        samples = array("h", (int(v * scale) for v in self.data))
        with wave.open(str(path), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(RATE)
            out.writeframes(samples.tobytes())
        return path


# ---------------- small sound building blocks

def step(track, at, vol=0.5, seed=1):
    track.noise(at, 0.09, vol, smooth=0.9, decay=40, seed=seed)
    track.tone(at, 95, 0.08, vol * 0.6, decay=35)


def ping(track, at, low=880, vol=0.35):
    track.tone(at, low, 0.18, vol, decay=18)
    track.tone(at + 0.07, low * 1.5, 0.3, vol, decay=14)


def chime(track, at, vol=0.35):
    for i, freq in enumerate((784, 988, 1175, 1568)):
        track.tone(at + i * 0.08, freq, 0.9, vol, decay=4.5, harmonic=0.15)


def thud(track, at, vol=0.9):
    track.tone(at, 130, 0.35, vol, decay=12, end_freq=45)
    track.noise(at, 0.2, vol * 0.6, smooth=0.92, decay=20, seed=5)


def whoosh(track, at, vol=0.25):
    track.noise(at, 0.5, vol, smooth=0.75, attack=0.25, seed=9)


# ---------------- one sound design per action: (track, scene start, seconds)

def _repeat(start, length, every, first=0.15):
    at = first
    while at < length - 0.1:
        yield start + at
        at += every


def sfx_phone(t, s, d):
    for i, at in enumerate(_repeat(s, d, 0.95, 0.3)):
        ping(t, at, 880 if i % 2 == 0 else 988)


def sfx_sleep(t, s, d):
    for i, at in enumerate(_repeat(s, d, 2.0, 0.2)):
        t.noise(at, 1.4, 0.22, smooth=0.93, attack=0.7, seed=20 + i)


def sfx_wake(t, s, d):
    for at in _repeat(s, d * 0.35, 0.16, 0.05):
        t.tone(at, 1760, 0.09, 0.4, harmonic=0.3)
    chime(t, s + d * 0.62)


def sfx_walk(t, s, d):
    for i, at in enumerate(_repeat(s, d, 0.545)):
        step(t, at, seed=i)


def sfx_run(t, s, d):
    for i, at in enumerate(_repeat(s, d, 0.314)):
        step(t, at, 0.6, seed=i)
    for i, at in enumerate(_repeat(s, d, 1.2, 0.5)):
        whoosh(t, at, 0.18)


def sfx_sad(t, s, d):
    t.noise(s, d, 0.16, smooth=0.35, attack=0.4, seed=31)
    t.tone(s + 0.2, 220, min(2.5, d - 0.3), 0.18, decay=1.2, attack=0.4, end_freq=175)


def sfx_think(t, s, d):
    for at in _repeat(s, d * 0.7, 0.5, 0.2):
        t.tone(at, 1250, 0.05, 0.22, decay=60)
    chime(t, s + d * 0.76)


def sfx_idea(t, s, d):
    whoosh(t, s + d * 0.15, 0.2)
    chime(t, s + d * 0.27, 0.45)


def sfx_read(t, s, d):
    for i, at in enumerate(_repeat(s, d, 1.5, 0.9)):
        t.noise(at, 0.3, 0.3, smooth=0.3, attack=0.12, seed=40 + i)


def sfx_work(t, s, d):
    rng = random.Random(7)
    at = 0.1
    while at < d - 0.1:
        t.noise(s + at, 0.03, 0.3, smooth=0.2, decay=120, seed=int(at * 1000))
        at += rng.uniform(0.1, 0.24)
    for i, u in enumerate((0.12, 0.32, 0.52, 0.72)):
        t.tone(s + d * u, 520 + i * 110, 0.15, 0.3, decay=20, end_freq=760 + i * 110)


def sfx_exercise(t, s, d):
    for at in _repeat(s, d, 1.05, 0.26):
        t.tone(at, 1850, 0.35, 0.18, decay=12, harmonic=0.6)
        t.tone(at, 140, 0.12, 0.4, decay=25)


def sfx_climb(t, s, d):
    for i, freq in enumerate((392, 440, 523, 587)):
        at = s + d * 0.82 * (i + 1) / 4 - 0.05
        step(t, at, 0.7, seed=i)
        t.tone(at, freq, 0.35, 0.3, decay=8, harmonic=0.2)
    chime(t, s + d * 0.86, 0.4)


def sfx_push(t, s, d):
    t.noise(s, d, 0.35, smooth=0.97, attack=0.3, seed=51)
    for i, at in enumerate(_repeat(s, d, 0.8, 0.3)):
        thud(t, at, 0.3)


def sfx_fall(t, s, d):
    for i, at in enumerate(_repeat(s, d * 0.28, 0.545)):
        step(t, at, seed=i)
    t.tone(s + d * 0.28, 900, d * 0.1, 0.25, end_freq=220)
    thud(t, s + d * 0.39)
    t.tone(s + d * 0.6, 262, d * 0.16, 0.25, attack=0.2, end_freq=523)
    for i, at in enumerate(_repeat(s + d * 0.8, d * 0.2, 0.545, 0.05)):
        step(t, at, seed=i)


def sfx_plant(t, s, d):
    thud(t, s + d * 0.2, 0.4)
    for i, at in enumerate(_repeat(s + d * 0.42, d * 0.34, 0.17, 0.0)):
        t.tone(at, 900 + (i % 3) * 180, 0.07, 0.22, decay=35, end_freq=1500)
    chime(t, s + d * 0.86)


def sfx_compare(t, s, d):
    t.tone(s + 0.2, 196, d * 0.45, 0.22, attack=0.3, end_freq=165)
    t.tone(s + d * 0.65, 330, 0.6, 0.3, decay=3, end_freq=660, harmonic=0.2)


def sfx_crowd(t, s, d):
    t.noise(s, d, 0.14, smooth=0.9, attack=0.4, seed=61)
    rng = random.Random(3)
    for i in range(int(d * 7)):
        step(t, s + rng.uniform(0, d - 0.1), 0.18, seed=i)
    for i, at in enumerate(_repeat(s, d, 0.545)):
        step(t, at, 0.55, seed=i)


def sfx_talk(t, s, d):
    for i, at in enumerate(_repeat(s, d, 0.22, 0.2)):
        speaker = int((at - s) / 1.5) % 2
        t.tone(at, (330 if speaker else 440) + (i % 3) * 35, 0.11, 0.22, decay=15, harmonic=0.4)


def sfx_celebrate(t, s, d):
    for i, freq in enumerate((523, 659, 784, 1047)):
        t.tone(s + 0.05 + i * 0.12, freq, 0.8, 0.35, decay=4, harmonic=0.3)
    rng = random.Random(11)
    for i in range(int(d * 45)):
        t.noise(s + rng.uniform(0.3, d - 0.05), 0.03, rng.uniform(0.08, 0.25),
                smooth=0.4, decay=90, seed=i)


def sfx_relax(t, s, d):
    t.noise(s, d, 0.07, smooth=0.92, attack=0.8, seed=71)
    for i, at in enumerate(_repeat(s, d, 1.3, 0.3)):
        for n in range(3):
            t.tone(at + n * 0.12, 2300 + (i % 2) * 300, 0.08, 0.16, decay=20, end_freq=3300)


EFFECTS = {name[4:]: func for name, func in globals().items() if name.startswith("sfx_")}


def render_effects(path, seconds, scenes):
    """scenes: list of (start_seconds, length_seconds, action)."""
    track = Track(seconds)
    for number, (start, length, action) in enumerate(scenes):
        if number:
            whoosh(track, start)
        if action in EFFECTS:
            EFFECTS[action](track, start, length)
    return track.save(path, 0.9)


# ---------------- background music

CHORDS = [  # Am, F, C, G
    (220.00, 261.63, 329.63),
    (174.61, 220.00, 261.63),
    (196.00, 261.63, 329.63),
    (196.00, 246.94, 293.66),
]
BEAT = 60 / 84


def render_music(path, seconds, moods):
    """moods: list of (start_seconds, mood). The arrangement follows the story:
    only soft chords while sad, plucked notes once thinking, drums when rising."""
    track = Track(seconds)
    bar = BEAT * 4

    def mood_at(time):
        current = moods[0][1] if moods else "neutral"
        for start, mood in moods:
            if start <= time + 0.05:
                current = mood
        return current

    for number in range(int(seconds / bar) + 1):
        at = number * bar
        chord = CHORDS[number % len(CHORDS)]
        for freq in chord:
            track.tone(at, freq, bar, 0.10, attack=0.35, harmonic=0.18)
        track.tone(at, chord[0] / 2, bar, 0.14, attack=0.05, decay=0.6)

        for eighth in range(8):
            when = at + eighth * BEAT / 2
            mood = mood_at(when)
            if mood == "sad":
                if eighth == 0:
                    track.tone(when, chord[2] * 2, 1.2, 0.08, decay=2.5)
                continue
            note = chord[(0, 1, 2, 1)[eighth % 4]] * 2
            track.tone(when, note, 0.35, 0.09, decay=9, harmonic=0.35)
            if mood in ("determined", "happy"):
                if eighth % 2 == 0:
                    track.tone(when, 110, 0.16, 0.28, decay=22, end_freq=45)
                else:
                    track.noise(when, 0.05, 0.06, smooth=0.05, decay=80, seed=eighth)

    # gentle fade in and out
    data = track.data
    fade_in, fade_out = int(0.8 * RATE), int(2.0 * RATE)
    for i in range(min(fade_in, len(data))):
        data[i] *= i / fade_in
    for i in range(min(fade_out, len(data))):
        data[-1 - i] *= i / fade_out
    return track.save(path, 0.8)
