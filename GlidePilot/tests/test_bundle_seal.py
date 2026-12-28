"""An edited script must never load. Uses a throwaway signed bundle and a stub runtime."""
import os
import plistlib
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'macos'
CLANG = Path('/Library/Developer/CommandLineTools/usr/bin/clang')
SDK = '/Library/Developer/CommandLineTools/SDKs/MacOSX.sdk'
STUB = '#include <stdio.h>\nint Py_BytesMain(int c, char **v) { puts("python loaded"); return 0; }\n'


@unittest.skipUnless(sys.platform == 'darwin' and CLANG.exists(), 'Mac command line tools')
class Seal(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.app = root / 'GlidePilot.app'
        contents = self.app / 'Contents'
        self.binary = contents / 'MacOS/GlidePilot'
        self.script = contents / 'Resources/pilot/app.py'
        library = contents / 'Resources/runtime/lib/libpython3.12.dylib'
        for path in (self.binary, self.script, library):
            path.parent.mkdir(parents=True)
        self.script.write_text('print("original")\n')
        stub = root / 'stub.c'
        stub.write_text(STUB)
        clang = [str(CLANG), '-isysroot', SDK, '-arch', 'arm64', '-mmacosx-version-min=14.0']
        self.run_ok(*clang, '-dynamiclib', str(stub), '-o', str(library))
        self.run_ok(*clang, str(SOURCE/'main.c'), str(SOURCE/'keychain.m'), '-fobjc-arc',
                    '-framework', 'Foundation', '-framework', 'Security', '-o', str(self.binary))
        self.info = contents / 'Info.plist'
        self.sign('local.glidepilot.optic')

    def run_ok(self, *args):
        subprocess.run(args, check=True, capture_output=True)

    def sign(self, identifier):
        self.info.write_bytes(plistlib.dumps(dict(CFBundleExecutable='GlidePilot', CFBundlePackageType='APPL',
                                                  CFBundleIdentifier=identifier)))
        self.run_ok('/usr/bin/codesign', '--force', '--sign', '-', str(self.app))

    def launch(self):
        # An argument keeps the failure on stderr instead of showing an alert.
        return subprocess.run([str(self.binary), '--smoke-test'], capture_output=True, text=True, timeout=20)

    def configure(self, *args):
        return subprocess.run([sys.executable, '-I', '-B', str(SOURCE/'bundle_cache.py'),
                               *args, str(self.script.parents[1])], capture_output=True, text=True)

    @unittest.skipIf(sys.platform == "darwin" and os.geteuid() == 0, 'Root can write to read-only directories')
    def test_external_import_preserves_signature_even_without_dash_b(self):
        runtime = self.script.parents[1]/'runtime/lib'
        module = runtime/'fixture_lib.py'
        module.write_text('value = 42\n')
        self.script.write_text('from fixture_lib import value\n')
        self.addCleanup(runtime.chmod, 0o700)
        self.addCleanup(self.script.parent.chmod, 0o700)
        self.configure().check_returncode()
        self.sign('local.glidepilot.optic')
        self.run_ok(sys.executable, '-I', '-c',
                    'import sys; assert not sys.dont_write_bytecode; sys.path[:0] = sys.argv[1:]; '
                    'import app; assert app.value == 42', str(self.script.parent), str(runtime))
        self.assertFalse(list(self.app.rglob('__pycache__')))
        self.assertEqual(self.launch().returncode, 0)
        self.configure('--prepare-copy').check_returncode()
        (self.script.parent/'added.py').write_text('pass\n')
        self.assert_refused()

    def test_reject_cached_bundle_before_changing_modes(self):
        cache = self.script.parents[1]/'runtime/lib/__pycache__'
        cache.mkdir()
        before = self.script.parent.stat().st_mode
        for mode in ((), ('--prepare-copy',)):
            result = self.configure(*mode)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Python cache in bundle', result.stderr)
            self.assertEqual(before, self.script.parent.stat().st_mode)
            self.assertTrue(cache.is_dir())

    def test_only_an_untouched_bundle_loads_python(self):
        result = self.launch()
        self.assertEqual((result.returncode, result.stdout), (0, 'python loaded\n'), result.stderr)
        self.script.write_text('print("edited")\n')
        self.assert_refused()

    def test_added_script_and_other_identity_are_refused(self):
        extra = self.script.with_name('extra.py')
        extra.write_text('pass\n')
        self.assert_refused()
        extra.unlink()
        self.assertEqual(self.launch().returncode, 0)
        self.sign('local.example.other')
        self.assert_refused()

    def assert_refused(self):
        result = self.launch()
        self.assertEqual((result.returncode, result.stdout), (1, ''))
        self.assertIn('changed after it was signed', result.stderr)


if __name__ == '__main__':
    unittest.main()
