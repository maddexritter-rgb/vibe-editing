"""Big source files are hashed once; any change to them is still noticed."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/render'))
import engine


class SourceHashTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / 'master.mp4'
        self.source.write_bytes(b'a' * 2000)
        self.cache = self.root / 'source_hashes.json'
        self.enterContext(patch.object(engine, 'BIG_FILE', 1000))
        engine.load_hash_cache(self.cache)

    def key(self):
        return engine.hash_config_with_refs({'v': 'master.mp4', 'a': 'master.mp4'}, self.root)

    def test_reads_once_across_keys_and_runs(self):
        with patch.object(engine, 'sha256_file', wraps=engine.sha256_file) as read:
            first = self.key()
            engine.load_hash_cache(self.cache)   # a new engine run
            self.assertEqual(self.key(), first)
            self.assertEqual(read.call_count, 1)

    def test_same_size_and_mtime_edit_is_noticed(self):
        first, st = self.key(), self.source.stat()
        self.source.write_bytes(b'b' * 2000)
        os.utime(self.source, ns=(st.st_atime_ns, st.st_mtime_ns))
        self.assertNotEqual(self.key(), first)

    def test_key_matches_uncached_and_survives_a_corrupt_cache(self):
        plain = {k: f'file:{engine.sha256_file(self.source)}' for k in 'va'}
        self.cache.write_text('{broken')
        engine.load_hash_cache(self.cache)
        self.assertEqual(self.key(), engine.hash_json(plain))

    def test_small_files_are_always_read(self):
        small = self.root / 'cuts.json'
        small.write_text('{}')
        engine.sha256_source(small)
        self.assertNotIn(str(small.resolve()), engine._hash_cache)


if __name__ == '__main__':
    unittest.main()
