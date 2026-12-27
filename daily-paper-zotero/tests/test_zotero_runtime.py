import sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch, Mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import zotero_runtime

class StartupTests(unittest.TestCase):
    def test_ready_endpoint_does_not_launch(self):
        with patch.object(zotero_runtime, 'endpoint_available', return_value=True), patch.object(zotero_runtime.subprocess, 'Popen') as popen:
            result = zotero_runtime.ensure_zotero({'mcp_endpoint':'http://127.0.0.1:23120/mcp'}, executable='C:/Zotero/zotero.exe', timeout=1, interval=0)
        self.assertFalse(result['started'])
        self.assertTrue(result['ready'])
        popen.assert_not_called()

    def test_missing_endpoint_launches_and_waits(self):
        with tempfile.TemporaryDirectory() as td:
            exe = str(Path(td) / 'zotero.exe'); Path(exe).write_bytes(b'fake')
            with patch.object(zotero_runtime, 'endpoint_available', side_effect=[False, True]), patch.object(zotero_runtime.subprocess, 'Popen') as popen:
                popen.return_value.pid = 123
                result = zotero_runtime.ensure_zotero({'mcp_endpoint':'http://127.0.0.1:23120/mcp'}, executable=exe, timeout=1, interval=0)
        self.assertTrue(result['started']); self.assertTrue(result['ready']); self.assertEqual(result['pid'], 123)
        popen.assert_called_once()
        self.assertEqual(popen.call_args.args[0], [exe])

    def test_missing_executable_is_clear_block(self):
        with patch.object(zotero_runtime, 'endpoint_available', return_value=False), patch.object(zotero_runtime, 'find_executable', return_value=None):
            with self.assertRaisesRegex(zotero_runtime.ZoteroStartupError, 'executable'):
                zotero_runtime.ensure_zotero({}, timeout=1, interval=0)

    def test_timeout_reports_startup_block(self):
        with tempfile.TemporaryDirectory() as td:
            exe = str(Path(td) / 'zotero.exe'); Path(exe).write_bytes(b'fake')
            with patch.object(zotero_runtime, 'endpoint_available', return_value=False), patch.object(zotero_runtime.subprocess, 'Popen') as popen:
                popen.return_value.pid = 456
                with self.assertRaisesRegex(zotero_runtime.ZoteroStartupError, 'timed out'):
                    zotero_runtime.ensure_zotero({}, executable=exe, timeout=0, interval=0)

    def test_loopback_endpoint_only(self):
        with self.assertRaises(ValueError): zotero_runtime.validate_endpoint('https://example.com/mcp')
        self.assertEqual(zotero_runtime.validate_endpoint('http://127.0.0.1:23120/mcp'), 'http://127.0.0.1:23120/mcp')

if __name__ == '__main__': unittest.main()
