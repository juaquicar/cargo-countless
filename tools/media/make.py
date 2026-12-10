#!/usr/bin/env python3
"""Screenshots and film for cargo-countless.

    python make.py shots          # media/{en,es}/*.png, final step of every scene, no subtitle
    python make.py video LANG     # build/cargo-countless_LANG.mp4 (+ .chapters.json)

Needs piper (voices from countless/tools/video/voices), ffmpeg, node + puppeteer-core, Chrome.
"""
import json
import os
import subprocess as sp
import sys
import wave
from pathlib import Path

from scenes import SCRIPT

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BUILD = HERE / 'build'
VOICES = Path(os.environ.get('VOICES', Path.home() / 'REPOSITORIOS/countless/tools/video/voices'))
VOICE = {'es': 'es_ES-davefx-medium', 'en': 'en_US-ryan-high'}
SHOT_NAMES = {'title': '01-title', 'model': '02-model', 'count': '03-count', 'matrix': '04-matrix', 'check': '05-check',
              'hidden': '06-hidden-rules', 'repair': '07-repair', 'diff': '08-diff', 'cta': '09-links'}


def render(jobs, name):
    sp.run([sys.executable, str(HERE / 'scenes.py')], check=True, cwd=HERE, stdout=sp.DEVNULL)
    jf = BUILD / f'{name}.jobs.json'
    jf.write_text(json.dumps(jobs))
    sp.run(['node', str(HERE / 'render.mjs'), str(jf)], check=True, cwd=HERE)


def shots():
    jobs = []
    for lang, script in SCRIPT.items():
        d = ROOT / 'media' / lang
        d.mkdir(parents=True, exist_ok=True)
        for sid, _, lines in script:
            jobs.append({'lang': lang, 's': sid, 'step': len(lines) - 1, 'out': str(d / f'{SHOT_NAMES[sid]}.png')})
    render(jobs, 'shots')
    for j in jobs:  # keep the repo light: 8-bit palette PNG
        sp.run(['convert', j['out'], '+dither', '-colors', '256', '-strip', j['out']], check=True)


def wav_len(p):
    with wave.open(str(p)) as w:
        return w.getnframes() / w.getframerate()


def tts(lang, text, out):
    stamp = out.with_suffix('.txt')
    if out.exists() and stamp.exists() and stamp.read_text() == text:
        return
    sp.run([str(Path.home() / '.local/bin/piper'), '-m', str(VOICES / f'{VOICE[lang]}.onnx'), '-f', str(out),
            '--length-scale', '1.04'], input=text.encode(), check=True, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
    stamp.write_text(text)


def chunks(text, limit=150):
    """Split a subtitle into pieces of at most ~2 lines, at sentence or clause ends when possible."""
    words, out, cur = text.split(), [], ''
    for w in words:
        if cur and len(cur) + 1 + len(w) > limit:
            out.append(cur)
            cur = w
        else:
            cur = (cur + ' ' + w).strip()
            if len(cur) > limit * 0.55 and cur[-1] in '.:;' and w is not words[-1]:
                out.append(cur)
                cur = ''
    if cur:
        out.append(cur)
    if len(out) > 1 and len(out[-1]) < 30:  # no orphan words at the end
        last = out.pop()
        out[-1] += ' ' + last
    return out


LEAD, GAP, TAIL, FPS = 0.6, 0.45, 1.1, 25


def video(lang):
    out = BUILD / lang
    out.mkdir(parents=True, exist_ok=True)
    segs, audio, chapters, t = [], [], [], 0.0
    for sid, _, lines in SCRIPT[lang]:
        chapters.append({'scene': sid, 'at': round(t, 2)})
        for i, (sub, spoken) in enumerate(lines):
            w = out / f'{sid}_{i}.wav'
            tts(lang, spoken or sub, w)
            d = wav_len(w)
            lead = LEAD if i == 0 else GAP
            tail = TAIL if i == len(lines) - 1 else 0
            audio.append((w, t + lead))
            parts = chunks(sub)
            total = sum(len(p) for p in parts)
            span = lead + d + tail
            # first piece also covers the lead-in, last one the tail
            for k, p in enumerate(parts):
                dd = d * len(p) / total + (lead if k == 0 else 0) + (tail if k == len(parts) - 1 else 0)
                segs.append({'lang': lang, 's': sid, 'step': i, 'sub': p, 'dur': dd,
                             'out': str(out / f'f{len(segs):03d}.png')})
            t += span
    render([{k: v for k, v in s.items() if k != 'dur'} for s in segs], f'video_{lang}')
    # picture track: concat of stills with exact durations (rounded to frames, drift carried over)
    lst, acc, done = [], 0.0, 0
    for s in segs:
        acc += s['dur']
        n = round(acc * FPS) - done
        done += n
        lst.append(f"file '{s['out']}'\nduration {n / FPS:.3f}")
    lst.append(f"file '{segs[-1]['out']}'")
    (out / 'stills.txt').write_text('\n'.join(lst) + '\n')
    total = done / FPS
    # sound track: every line placed at its start
    inputs, filt = [], []
    for k, (w, at) in enumerate(audio):
        inputs += ['-i', str(w)]
        filt.append(f'[{k}]adelay={int(at * 1000)}|{int(at * 1000)}[a{k}]')
    filt.append(''.join(f'[a{k}]' for k in range(len(audio))) + f'amix=inputs={len(audio)}:normalize=0,apad,atrim=0:{total:.3f}[a]')
    wav = out / 'voice.wav'
    sp.run(['ffmpeg', '-y', '-loglevel', 'error', *inputs, '-filter_complex', ';'.join(filt), '-map', '[a]', '-ar', '48000', str(wav)], check=True)
    mp4 = BUILD / f'cargo-countless_{lang}.mp4'
    sp.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', str(out / 'stills.txt'), '-i', str(wav),
            '-vf', f'fps={FPS},format=yuv420p', '-c:v', 'libx264', '-preset', 'slow', '-crf', '18', '-tune', 'stillimage',
            '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', str(mp4)], check=True)
    (BUILD / f'cargo-countless_{lang}.chapters.json').write_text(json.dumps(chapters))
    print(mp4, f'{total:.1f} s', len(segs), 'stills')


if __name__ == '__main__':
    BUILD.mkdir(exist_ok=True)
    if sys.argv[1] == 'shots':
        shots()
    else:
        video(sys.argv[2])
