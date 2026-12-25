"""The band-limited caption shadow matches a full-frame shadow; wide blurs may differ slightly."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

SKILL = Path(__file__).resolve().parents[1] / 'skills/caption-clips'
sys.path.insert(0, str(SKILL / 'scripts'))
import shadow_band as sb

W, H = 272, 480
ASS = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BorderStyle, Outline, Shadow, Alignment
Style: S,Montserrat,20,&H00FFFFFF,&H00FFFFFF,1,2,0,5

[Events]
Format: Layer, Start, End, Style, Text
"""
CUE = 'Dialogue: 0,0:00:0{}.00,0:00:0{}.00,S,{{\\pos(135,{})}}HELLO THERE\n'


class ShadowBandTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.ass = Path(self.temporary.name) / 'a.ass'
        self.fonts = str(SKILL / 'fonts')

    def band(self, cues, sigma=4):
        self.ass.write_text(ASS + cues)
        return sb.shadow_band([self.ass], self.fonts, W, H, 24, 2, sigma)

    def frames(self, band, sigma=4):
        layer = dict(ass=self.ass, sigma=sigma, intensity=1.0, dx=2, dy=3)
        graph = sb.shadow_graph([layer, dict(layer, sigma=2)], self.ass, self.fonts, band, W)
        raw = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', f'testsrc2=s={W}x{H}:r=24:d=2,format=yuv420p',
                              '-filter_complex', graph, '-map', '[final]', '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-'],
                             capture_output=True, check=True).stdout
        return np.frombuffer(raw, np.uint8)

    def test_identical_to_full_frame(self):
        for cues in (CUE.format(0, 2, 300), CUE.format(0, 1, 150) + CUE.format(1, 2, 300), CUE.format(0, 2, 470)):
            band = self.band(cues)
            self.assertLess(band[1], H)
            self.assertEqual((band[0] % 2, band[1] % 2), (0, 0))
            np.testing.assert_array_equal(self.frames(band), self.frames((0, H)))

    def test_wide_blur_at_quarter_size_stays_close(self):
        band = self.band(CUE.format(0, 2, 300), sigma=20)
        small = self.frames(band, 20).astype(int)
        with patch.object(sb, 'SHRINK', 1):
            full = self.frames(band, 20)
        self.assertFalse(np.array_equal(small, full))   # the small path really ran
        self.assertLessEqual(abs(small - full).max(), 6)

    def test_falls_back_to_full_frame(self):
        self.assertEqual(self.band(''), (0, H))
        self.assertEqual(sb.shadow_band(['/nope.ass'], self.fonts, W, H, 24, 2, 4), (0, H))


if __name__ == '__main__':
    unittest.main()
