import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from android.tools import bootstrap


class Download(unittest.TestCase):
    @patch.object(bootstrap.time, 'sleep')
    @patch.object(bootstrap.u, 'urlopen')
    def test_untrusted_body_never_replaces_cached_tool(self, get, sleep):
        url='https://repo.maven.apache.org/maven2/example.jar'
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'tool.jar'
            expected=hashlib.sha256(b'example').hexdigest()
            get.side_effect=[HTTPError(url,429,'limit',{},None),io.BytesIO(b'example')]
            bootstrap.fetch(path,url,expected)
            self.assertEqual(path.read_bytes(),b'example')
            self.assertIn('storage-download.googleapis.com',get.call_args.args[0])
            self.assertEqual(sleep.call_count,1)
            get.side_effect=[io.BytesIO(b'incomplete')]
            with self.assertRaises(ValueError):
                bootstrap.fetch(path,url,expected)
            self.assertEqual(path.read_bytes(),b'example')
            self.assertEqual(list(Path(d).iterdir()),[path])
            get.side_effect=HTTPError(url,404,'missing',{},None)
            with self.assertRaises(HTTPError):
                bootstrap.fetch(path,url,expected)
            self.assertEqual(sleep.call_count,1)
