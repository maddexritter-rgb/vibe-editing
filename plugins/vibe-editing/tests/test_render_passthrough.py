"""grade/mix must not re-encode video they don't change."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

STAGES = Path(__file__).resolve().parents[1] / 'skills/render/stages'
sys.path.insert(0, str(STAGES))
import grade
import mix


def video_md5(path):
    return subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-map', '0:v', '-c', 'copy', '-f', 'md5', '-'],
                          capture_output=True, text=True, check=True).stdout


class PassthroughTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.clip = self.root / 'in.mp4'
        self.music = self.root / 'music.wav'
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=s=180x320:r=24:d=2',
                        '-f', 'lavfi', '-i', 'sine=d=2', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac',
                        str(self.clip)], check=True)
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=220:d=4', str(self.music)], check=True)

    def run_stage(self, stage, config):
        out = self.root / 'out.mp4'
        stage.run(self.root, config, {'prev': str(self.clip)}, {'prev': {'total_duration_s': 2}},
                  self.root, {}, out)
        return out

    def test_null_grade_keeps_the_video_stream(self):
        for filt in ('null', ''):
            out = self.run_stage(grade, {'filter': filt})
            self.assertEqual(video_md5(out), video_md5(self.clip))

    @unittest.skipUnless(sys.platform == 'darwin', 'h264_videotoolbox')
    def test_real_grade_still_applies(self):
        self.assertNotEqual(video_md5(self.run_stage(grade, {'filter': 'negate'})), video_md5(self.clip))

    def test_mix_keeps_the_video_stream(self):
        for music in (None, str(self.music)):
            out = self.run_stage(mix, {'music': music})
            self.assertEqual(video_md5(out), video_md5(self.clip))


if __name__ == '__main__':
    unittest.main()
