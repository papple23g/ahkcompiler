import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch
import zipfile

import onlineToOffline


ROOT = Path(__file__).resolve().parents[1]


def snapshot(folder: Path) -> dict[str, str]:
    return {
        path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in folder.rglob('*') if path.is_file()
    }


class ExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.files = onlineToOffline.collect_files()

    def setUp(self) -> None:
        self.work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.work, True)
        self.output = self.work / 'protable'
        self.zip = self.work / 'dist' / 'offline.zip'

    def publish(self) -> None:
        onlineToOffline.publish(self.output, self.zip)

    def seed_previous_release(self) -> tuple[dict[str, str], bytes]:
        (self.output / 'lib').mkdir(parents=True)
        (self.output / 'ahktool.html').write_text('old form', encoding='utf-8')
        (self.output / 'lib' / 'old.js').write_text('old library', encoding='utf-8')
        self.zip.parent.mkdir()
        self.zip.write_bytes(b'old zip')
        return snapshot(self.output), self.zip.read_bytes()

    def assert_untouched(self, before: tuple[dict[str, str], bytes]) -> None:
        self.assertEqual((snapshot(self.output), self.zip.read_bytes()), before)
        self.assertEqual(sorted(p.name for p in self.work.iterdir()), ['dist', 'protable'])
        self.assertEqual([p.name for p in self.zip.parent.iterdir()], ['offline.zip'])

    def test_package_is_complete_and_reproducible(self) -> None:
        self.seed_previous_release()
        self.publish()
        first = self.zip.read_bytes()
        with zipfile.ZipFile(self.zip) as archive:
            self.assertIsNone(archive.testzip())
            packaged = {name: hashlib.sha256(archive.read(name)).hexdigest() for name in archive.namelist()}
        self.assertEqual(packaged, snapshot(self.output))
        self.assertNotIn('lib/old.js', packaged)
        media = {path.name for path in (ROOT / 'static' / 'blockly' / 'media').iterdir()}
        self.assertEqual(
            set(packaged),
            {'ahkblockly.html', 'ahktool.html', 'LICENSE', 'README.txt',
             'LICENSES/Blockly-2.20190722.0.txt', 'LICENSES/Brython-3.11.3.txt',
             'lib/brython.min.js', 'lib/brython_stdlib.js', 'lib/w3.css', 'lib/workspace.js',
             'lib/favicon200218-2.ico', *(f'lib/blockly/media/{name}' for name in media)},
        )
        self.publish()
        self.assertEqual(self.zip.read_bytes(), first)

    def test_both_tools_are_standalone_pages(self) -> None:
        for tool, title in (('ahktool', 'AHK 填表語法產生器'), ('ahkblockly', 'AHK 積木語法產生器')):
            with self.subTest(tool=tool):
                html = self.files[f'{tool}.html'].decode('utf-8')
                self.assertEqual(html.count('<h1>'), 1)
                self.assertIn(f'<h1><b>{title}</b></h1>', html)
                self.assertIn('<script src="lib/brython.min.js"></script>', html)
                self.assertIn('<script src="lib/brython_stdlib.js"></script>', html)
                self.assertIn('href="ahktool.html"', html)
                self.assertIn('href="ahkblockly.html"', html)
                self.assertNotIn('{% ', html)
                self.assertNotIn('下載.exe檔', html)
                self.assertNotIn('<iframe src=', html.lower())
                self.assertIsNone(onlineToOffline.REMOTE_ELEMENT.search(html))
        blockly = self.files['ahkblockly.html'].decode('utf-8')
        self.assertIn('<script src="lib/workspace.js"></script>', blockly)
        self.assertIn('/ahkblockly#comments', blockly)
        self.assertEqual(self.files['lib/workspace.js'],
                         (ROOT / 'static' / 'workspace.js').read_bytes().replace(b'\r\n', b'\n'))

    def test_committed_protable_matches_the_current_source(self) -> None:
        expected = {name: hashlib.sha256(data).hexdigest() for name, data in self.files.items()}
        self.assertEqual(snapshot(ROOT / 'protable'), expected,
                         '原始碼已變更，請執行 python onlineToOffline.py')

    def test_second_page_failure_keeps_the_previous_release(self) -> None:
        before = self.seed_previous_release()
        render = onlineToOffline.render_page

        def fail_on_blockly(tool: str) -> str:
            if tool == 'ahkblockly':
                raise RuntimeError('render failed')
            return render(tool)

        with patch.object(onlineToOffline, 'render_page', side_effect=fail_on_blockly):
            with self.assertRaisesRegex(RuntimeError, 'render failed'):
                self.publish()
        self.assert_untouched(before)

    def test_leftover_online_content_keeps_the_previous_release(self) -> None:
        before = self.seed_previous_release()
        for page in (
            '<script src="https://example.com/a.js"></script>',
            '<link rel="stylesheet" href="//example.com/a.css">',
            '<iframe title="help" src="https://example.com/"></iframe>',
            '<meta name="google-adsense-account" content="ca-pub-1">',
            '<script src="lib/missing.js"></script>',
        ):
            with self.subTest(page=page):
                with patch.object(onlineToOffline, 'render_page', return_value=page):
                    with self.assertRaises(ValueError):
                        self.publish()
                self.assert_untouched(before)

    def test_replacement_failures_restore_the_previous_release(self) -> None:
        before = self.seed_previous_release()
        rename = os.rename

        def fail_new_folder(source: Path, target: Path) -> None:
            if Path(source).name == 'new':
                raise PermissionError('folder in use')
            rename(source, target)

        for name, effect in (('replace', PermissionError('zip in use')), ('rename', fail_new_folder)):
            with self.subTest(step=name):
                with patch.object(onlineToOffline.os, name, side_effect=effect):
                    with self.assertRaises(PermissionError):
                        self.publish()
                self.assert_untouched(before)

    def test_concurrent_export_cannot_mix_artifacts(self) -> None:
        ready, release = Event(), Event()
        replace = os.replace

        def wait_before_replace(source: Path, target: Path) -> None:
            ready.set()
            if not release.wait(10):
                raise TimeoutError()
            replace(source, target)

        with patch.object(onlineToOffline.os, 'replace', side_effect=wait_before_replace):
            with ThreadPoolExecutor(1) as executor:
                first = executor.submit(self.publish)
                try:
                    self.assertTrue(ready.wait(10))
                    for folder, archive in ((self.output, self.work / 'other.zip'),
                                            (self.work / 'other', self.zip)):
                        with self.assertRaisesRegex(RuntimeError, '鎖定'):
                            onlineToOffline.publish(folder, archive)
                finally:
                    release.set()
                first.result()
        with zipfile.ZipFile(self.zip) as archive:
            for name in archive.namelist():
                self.assertEqual(archive.read(name), (self.output / name).read_bytes())

    def test_failed_rollback_keeps_recoverable_backup(self) -> None:
        old_files, old_zip = self.seed_previous_release()
        rename = os.rename

        def fail_rollback(source: Path, target: Path) -> None:
            if Path(source) == self.output and Path(target).name == 'new':
                raise PermissionError('folder in use')
            rename(source, target)

        with patch.object(onlineToOffline.os, 'rename', side_effect=fail_rollback):
            with patch.object(onlineToOffline.os, 'replace', side_effect=PermissionError('zip in use')):
                with self.assertRaisesRegex(PermissionError, 'folder in use') as failure:
                    self.publish()
        backup, = self.work.glob('.offline-*/previous')
        self.assertIn(str(backup.parent), failure.exception.__notes__[0])
        self.assertEqual(snapshot(backup), old_files)
        self.assertEqual(self.zip.read_bytes(), old_zip)

    def test_changed_vendor_file_is_rejected(self) -> None:
        vendor = self.work / 'vendor'
        shutil.copytree(onlineToOffline.VENDOR, vendor)
        (vendor / 'lib' / 'w3.css').write_bytes(b'changed')
        with patch.object(onlineToOffline, 'VENDOR', vendor):
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                onlineToOffline.collect_files()


if __name__ == '__main__':
    unittest.main()
