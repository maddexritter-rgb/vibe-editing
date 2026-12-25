"""--detect-every skips detector calls only between frames that found the face."""
import contextlib
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

SKILLS = Path(__file__).resolve().parents[1] / 'skills'
SCRIPT = SKILLS / 'horizontal-to-vertical/scripts/qa_reframe_v2.py'
FRAMES = 9


class FakeCapture:
    def __init__(self, *_):
        self.left = FRAMES

    def isOpened(self):
        return True

    def get(self, prop):
        return {cv2.CAP_PROP_FRAME_WIDTH: 1920, cv2.CAP_PROP_FRAME_HEIGHT: 1080,
                cv2.CAP_PROP_FPS: 24, cv2.CAP_PROP_FRAME_COUNT: FRAMES}.get(prop, 0)

    def read(self):
        self.left -= 1
        return (True, np.zeros((1080, 1920, 3), np.uint8)) if self.left >= 0 else (False, None)

    def release(self):
        pass


class FakeDetector:
    def __init__(self, found):
        self.found, self.calls = found, 0

    def detect(self, small):
        self.calls += 1
        if not self.found:
            return 0, None
        h, w = small.shape[:2]
        face = [w * .45, h * .3, w * .1, h * .2] + [w * .5, h * .35] * 5 + [.99]
        return 1, np.array([face], np.float32)

    def __getattr__(self, _):
        return lambda *a, **k: None


def track(every, found=True):
    detector = FakeDetector(found)
    code = SCRIPT.read_text().split('OW, OH = (2160')[0]
    scope = {'__file__': str(SCRIPT), '__name__': 'reframe'}
    argv = [str(SCRIPT), 'in.mp4', 'out.mp4', '--preset', 'talking-head', '--detect-every', str(every)]
    with patch.object(sys, 'argv', argv), patch.object(cv2, 'VideoCapture', FakeCapture), \
            patch.object(cv2.FaceDetectorYN, 'create', lambda *a, **k: detector), \
            contextlib.redirect_stdout(io.StringIO()):
        exec(compile(code, str(SCRIPT), 'exec'), scope)
    return detector.calls, scope['hits'], scope['xss']


class DetectStrideTests(unittest.TestCase):
    def test_every_second_frame_same_path(self):
        calls, hits, path = track(2)
        self.assertEqual((calls, hits), (5, FRAMES))
        np.testing.assert_allclose(path, track(1)[2])

    def test_misses_are_never_skipped_or_counted(self):
        calls, hits, _ = track(2, found=False)
        self.assertEqual((calls, hits), (FRAMES, 0))

    def test_both_copies_match(self):
        self.assertEqual(SCRIPT.read_text(), (SKILLS / 'edit/scripts/qa_reframe_v2.py').read_text())


if __name__ == '__main__':
    unittest.main()
