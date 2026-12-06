"""Regression test for the context and precedence of Proteus overrides."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from qm_reader import QmFile


class BuildPackTest(unittest.TestCase):
    def test_applies_built_in_and_user_overrides_to_their_contexts(self):
        script = Path(__file__).with_name("build_pack.py")
        with TemporaryDirectory(prefix="proteus-pack-test-") as folder:
            directory = Path(folder)
            original = [
                {"context": "DrillTable", "source": "Pad", "translation": "旧焊盘"},
                {"context": "OtherTable", "source": "Pad", "translation": "普通焊盘"},
                {"context": "StackupLayers", "source": "plane", "translation": "旧层"},
            ]
            overrides = [{
                "contexts": ["ARES_Stackup", "ReviewLayers"],
                "source": "plane",
                "translation": "自定义平面层",
            }]
            for name, entries in (
                ("dict_picdupe.json", original),
                ("overrides.json", overrides),
            ):
                (directory / name).write_text(
                    json.dumps(entries, ensure_ascii=False), encoding="utf-8"
                )

            qm_path = directory / "test.qm"
            subprocess.run(
                [sys.executable, str(script), "--dict-dir", str(directory),
                 "--out", str(qm_path), "--report", str(directory / "build.txt")],
                check=True,
                capture_output=True,
            )
            packed = {
                (row["context"], row["source"]): row["translation"]
                for row in QmFile(qm_path).entries()
            }
            self.assertEqual(packed, {
                ("DrillTable", "Pad"): "焊盘",
                ("OtherTable", "Pad"): "普通焊盘",
                ("StackupLayers", "plane"): "平面层",
                ("ARES_Stackup", "plane"): "自定义平面层",
                ("ReviewLayers", "plane"): "自定义平面层",
            })


    def test_shipped_qm_preserves_numbered_arguments(self):
        package = Path(__file__).resolve().parents[1] / '成品' / 'proteus_zh_CN.qm'
        # Match clear Qt positions, avoiding escaped percent signs and printf widths.
        positions = re.compile(r'(?<!%)%(?:L?[1-9][0-9]?)(?![A-Za-z0-9.$])')
        encoded_url = re.compile(r'(?:https?://|www\.)\S+')

        def arguments(text):
            text = encoded_url.sub(
                lambda match: re.sub(r'%[0-9a-fA-F]{2}', '   ', match[0]), text
            )
            return Counter(positions.findall(text.replace('%%', '  ')))

        missing = []
        for entry in QmFile(package).entries():
            source, translation = entry['source'], entry['translation']
            if source and translation:
                deficit = arguments(source) - arguments(translation)
                if deficit:
                    missing.append((entry['context'], source, dict(deficit)))
        self.assertFalse(missing[:8], f'{len(missing)} translations lost Qt arguments: {missing[:8]}')

    def test_shipped_qm_preserves_clear_printf_arguments(self):
        package = Path(__file__).resolve().parents[1] / '成品' / 'proteus_zh_CN.qm'
        specifier = re.compile(
            r"(?<![0-9%])%(?:[-+#0]*[0-9]*(?:\.[0-9]+)?(?:hh|ll|[hl])?)?"
            r"[sdiuoxXfFeEgGc](?![A-Za-z0-9])"
        )
        # A width-like token such as %1s can also be Qt position %1 followed by a unit.
        ambiguous = re.compile(r'%[1-9][0-9]*[A-Za-z]')
        url = re.compile(r'(?:https?://|www\.)\S+')

        def arguments(text):
            text = url.sub(' ', text.replace('%%', '  '))
            return [value for value in specifier.findall(text) if not ambiguous.fullmatch(value)]

        mismatches = []
        for entry in QmFile(package).entries():
            source, translation = entry['source'], entry['translation']
            if source and translation:
                expected = arguments(source)
                actual = arguments(translation)
                if expected and expected != actual:
                    mismatches.append((entry['context'], source, expected, actual))
        self.assertFalse(
            mismatches[:8],
            f'{len(mismatches)} translations changed clear printf arguments: {mismatches[:8]}',
        )

    def test_shipped_qm_matches_current_wordbanks(self):
        root = Path(__file__).resolve().parents[1]
        current = root / '成品' / 'proteus_zh_CN.qm'
        with TemporaryDirectory(prefix='proteus-pack-test-') as folder:
            directory = Path(folder)
            rebuilt = directory / 'proteus_zh_CN.qm'
            subprocess.run(
                [sys.executable, str(Path(__file__).with_name('build_pack.py')),
                 '--dict-dir', str(root / '词库'), '--out', str(rebuilt),
                 '--report', str(directory / 'build.txt')],
                check=True,
                capture_output=True,
            )
            self.assertEqual(hashlib.sha256(current.read_bytes()).hexdigest(),
                             hashlib.sha256(rebuilt.read_bytes()).hexdigest(),
                             'The shipped QM needs to be rebuilt after a wordbank change.')

    def test_shipped_qm_preserves_alert_buttons_and_clean_ampersands(self):
        package = Path(__file__).resolve().parents[1] / '成品' / 'proteus_zh_CN.qm'
        broken_buttons = []
        broken_amps = []
        for entry in QmFile(package).entries():
            src, tr = entry['source'], entry['translation']
            if not src or not tr:
                continue
            if '\\' in src and ('&' in src or '+' in src) and len(src) < 90 and src.count('\\') != tr.count('\\'):
                broken_buttons.append((entry['context'], src, tr))
            if '&' in src and ';' not in src and len(src) < 60 and ';' in tr:
                broken_amps.append((entry['context'], src, tr))
        self.assertFalse(broken_buttons[:8], f'Broken Alert button bars: {broken_buttons[:8]}')
        self.assertFalse(broken_amps[:8], f'Broken HTML-ampersand semicolons: {broken_amps[:8]}')

if __name__ == "__main__":
    unittest.main()
