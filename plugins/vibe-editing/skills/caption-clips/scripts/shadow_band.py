"""Limit the two-layer caption shadow to the rows of the frame that captions occupy.

The gblur shadow is the most expensive part of a caption burn: blurring, curving and
alpha-merging two full 2160x3840 layers per frame to shade a strip of text. The pixels outside
that strip are fully transparent, so doing the same work on a crop gives the same picture.

The strip is measured, not guessed: the shadow .ass files are drawn at low resolution over the
whole clip and the rows that were ever touched are collected. If that fails for any reason,
the full frame is used, which is the original behaviour.
"""
from __future__ import annotations

import subprocess

import numpy as np

MEASURE_H = 480
# gblur is a recursive filter with an exponential tail (~exp(-1.41*d/sigma)), so it needs more
# room than a true Gaussian before the tail rounds to zero.
PAD_SIGMAS = 9
# A wide blur has no fine detail left, so it can be drawn and blurred at 1/SHRINK size and scaled
# back up. Narrower blurs (small captions, 1080p) stay at full size. 1 turns this off.
SHRINK = 4
MIN_SHRINK_SIGMA = 16


def _filter_path(p) -> str:
    return str(p).replace(":", r"\:")


def measure_rows(ass_path, fontsdir, width, height, fps, duration):
    """(first, last+1) rows of a width x height frame that ass_path ever draws on; None if none."""
    mh = MEASURE_H
    mw = max(2, round(width * mh / height / 2) * 2)
    r = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi",
         "-i", f"color=c=black:s={mw}x{mh}:r={fps}:d={duration}",
         "-vf", f"ass='{_filter_path(ass_path)}':fontsdir='{fontsdir}'",
         "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        capture_output=True, check=True)
    frames = np.frombuffer(r.stdout, np.uint8).reshape(-1, mh, mw)
    if not len(frames):
        raise ValueError("no frames measured")
    rows = np.flatnonzero((frames > frames.min()).any(axis=(0, 2)))
    if not len(rows):
        return None
    scale = height / mh
    return int((rows[0] - 1) * scale), int((rows[-1] + 2) * scale) + 1


def shadow_band(ass_paths, fontsdir, width, height, fps, duration, max_sigma):
    """(y, h) of the strip to blur: even-aligned for 4:2:0, or (0, height) if it can't be measured."""
    try:
        spans = [s for s in (measure_rows(p, fontsdir, width, height, fps, duration)
                             for p in ass_paths) if s]
        if not spans:
            return 0, height
        pad = PAD_SIGMAS * max_sigma
        step = 2 * SHRINK   # still even after shrinking
        top = max(0, int(min(s[0] for s in spans) - pad)) // step * step
        bottom = min(height, -(-int(max(s[1] for s in spans) + pad) // step) * step)
        return top, bottom - top
    except Exception as e:
        print(f"shadow band: measuring failed ({e}); blurring the full frame")
        return 0, height


def shadow_graph(layers, text_ass, fontsdir, band, width):
    """filter_complex for the shadow layers (first = underneath) plus crisp text -> [final].

    layers: dicts with ass, sigma, intensity, dx, dy.
    """
    y, h = band
    n = len(layers)
    crop = f"crop=iw:{h}:0:{y}"
    # yuva444p matters: a 4:2:0 layer blends luma slightly differently and changes the locked look.
    parts = [f"[0:v]split={n + 2}[v0][solid]" + "".join(f"[b{i}]" for i in range(n)),
             f"[solid]{crop},drawbox=c=black:t=fill,format=yuva444p,split={n}"
             + "".join(f"[s{i}]" for i in range(n))]
    for i, l in enumerate(layers):
        k = SHRINK if l["sigma"] >= MIN_SHRINK_SIGMA and not (width % SHRINK or h % SHRINK or y % SHRINK) else 1
        # libass scales the .ass to whatever frame it draws on, so its coordinates need no changes.
        down = f"scale=iw/{k}:ih/{k}:flags=neighbor," if k > 1 else ""
        up = f",scale={width}:{h}:flags=bicubic" if k > 1 else ""
        parts += [
            # The .ass is drawn on the full frame (its coordinates are frame-relative), then cropped.
            f"[b{i}]{down}drawbox=c=black:t=fill,ass='{_filter_path(l['ass'])}':fontsdir='{fontsdir}',"
            f"crop=iw:{h // k}:0:{y // k},gblur=sigma={l['sigma'] / k},"
            f"curves=all='0/0 1/{l['intensity']:.2f}'{up}[g{i}]",
            f"[s{i}][g{i}]alphamerge[l{i}]",
            f"[v{i}][l{i}]overlay=x={l['dx']}:y={l['dy'] + y}:format=auto:shortest=1[v{i + 1}]"]
    parts.append(f"[v{n}]ass='{_filter_path(text_ass)}':fontsdir='{fontsdir}'[final]")
    return ";".join(parts)
