"""Compiler regression checks. Requires Free Pascal, PHP and Python 3."""
# Released under the GPL v3, like the compiler.
from pathlib import Path
import copy
import json
import random
import shutil
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASE = 0x8400
SOURCE = (ROOT / "examples/BBC_MINIMAL.DSF").read_text().split("/PRO 0")[0]


def word(data, at):
    return struct.unpack_from("<H", data, at)[0]


def entries(data):
    table = word(data, 10) - BASE
    pos = word(data, table) - BASE
    result = []
    while data[pos]:
        result.append(word(data, pos + 2) - BASE)
        pos += 4
    return result


def expand(data, encoded):
    """Independent decoder: text XOR FF; dictionary token ends in bit 7."""
    result = bytearray()
    for stored in encoded:
        char = stored ^ 255
        if char == 10:
            break
        if char < 128:
            result.append(char)
            continue
        pos = word(data, 8) - BASE
        for _ in range(char - 127):
            while data[pos] < 128:
                pos += 1
            pos += 1
        while True:
            value = data[pos]
            result.append(value & 127)
            pos += 1
            if value & 128:
                break
    return result.decode("ascii")


class BBCCompilerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for tool in ("fpc", "php"):
            if not shutil.which(tool):
                raise RuntimeError(f"{tool} is required; see docs/BBC.md")
        cls.build = tempfile.TemporaryDirectory(prefix="drc-bbc-build-")
        cls.binary = Path(cls.build.name) / ("drf.exe" if __import__("os").name == "nt" else "drf")
        cmd = ["fpc", "-B", f"-FE{cls.build.name}", f"-FU{cls.build.name}",
               f"-Fu{ROOT / 'src'}", str(ROOT / "src/drf.pas")]
        subprocess.run(cmd, cwd=ROOT, check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    @classmethod
    def tearDownClass(cls):
        cls.build.cleanup()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="drc-bbc-test-")
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)

    def front(self, body, *, v3=False, target="BBC", subtarget="MASTER", options=(), ok=True):
        source = self.path / "test.DSF"
        source.write_text(SOURCE + "/PRO 0\n" + body + "\n/END\n", encoding="ascii")
        cmd = [str(self.binary), target]
        if target.upper() == "BBC" and subtarget is not None:
            cmd += [subtarget]
        if target == "ZX":
            cmd += ["128K"]
        cmd += [str(source), str(self.path / "test.json")]
        cmd += ["-v3"] if v3 else []
        cmd += list(options)
        result = subprocess.run(cmd, cwd=self.path, capture_output=True, text=True)
        if ok:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return json.loads((self.path / "test.json").read_bytes().decode("latin1"))
        self.assertNotEqual(result.returncode, 0, result.stdout)
        return result.stdout + result.stderr

    def back(self, adventure=None, *, target="BBC", subtarget="MASTER", options=(), ok=True, language="EN"):
        if adventure is not None:
            (self.path / "test.json").write_text(json.dumps(adventure, ensure_ascii=True), encoding="ascii")
        cmd = ["php", "-d", "error_reporting=24575", str(ROOT / "src/drb.php"), target]
        if target.upper() == "BBC" and subtarget is not None:
            cmd += [subtarget]
        if target == "ZX":
            cmd += ["128K"]
        cmd += [language, str(self.path / "test.json"), str(self.path / "GAME.DDB"), *options]
        result = subprocess.run(cmd, cwd=self.path, capture_output=True, text=True)
        if ok:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertNotIn("Warning:", result.stderr)
            return (self.path / "GAME.DDB").read_bytes()
        self.assertNotEqual(result.returncode, 0, result.stdout)
        return result.stdout + result.stderr

    def code(self, data, expected, entry=0):
        start = entries(data)[entry]
        self.assertEqual(data[start:start + len(expected)], bytes(expected))

    def test_geometry_symbols_and_v2plus_setat(self):
        self.front('''> _ _ LET 200 COLS
LET 201 ROWS
#ifdef "BIT8"
LET 202 8
#endif
#ifdef "MASTER"
LET 203 1
#endif
#ifdef "MODE_MASTER"
LET 204 1
#endif
#ifdef "BBC_MASTER"
LET 205 1
#endif
#ifdef "BBC_V2PLUS"
SETAT 0 1
#endif
DONE''')
        data = self.back()
        self.assertEqual(data[:3], bytes([2, 0x90, 1]))
        self.assertEqual(word(data, 32) - BASE, len(data))
        self.code(data, [51, 200, 40, 51, 201, 32, 51, 202, 8, 51, 203, 1, 51, 204, 1, 51, 205, 1, 124, 0, 1, 22])
        self.assertFalse((self.path / "GAME.XM").exists())

    def test_master_subtarget_is_required(self):
        self.assertIn("MASTER", self.front("> _ _ DONE", subtarget=None, ok=False))
        original = self.front("> _ _ DONE")
        self.assertIn("MASTER", self.back(original, subtarget=None, ok=False))

    def test_unimplemented_bbc_subtargets_are_rejected(self):
        original = self.front("> _ _ DONE")
        for subtarget in ("B+", "128K", "BPLUS128"):
            with self.subTest(subtarget=subtarget):
                self.assertIn("subtarget", self.front("> _ _ DONE", subtarget=subtarget, ok=False))
                self.assertIn("subtarget", self.back(copy.deepcopy(original), subtarget=subtarget, ok=False))

    def test_master_subtarget_is_case_insensitive(self):
        self.front("> _ _ DONE", target="bbc", subtarget="Master")
        data = self.back(target="bbc", subtarget="master")
        self.assertEqual(data[:3], bytes([2, 0x90, 1]))

    def test_long_visual_metadata_comments_do_not_overflow_lexer(self):
        source = self.path / "test.DSF"
        source.write_text(
            SOURCE + "/PRO 0\n> _ _ DONE\n/END\n"
            + "; @DAAD-VISUAL-ROOMS " + ("r" * 10300) + "\n"
            + "; @DAAD-VISUAL-CONNECTORS " + ("c" * 16350) + "\n",
            encoding="ascii",
        )
        result = subprocess.run(
            [str(self.binary), "BBC", "MASTER", str(source),
             str(self.path / "test.json"), "-v3"],
            cwd=self.path, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.path / "test.json").exists())

    def test_bplus_subtarget_symbols_geometry_and_v2_header(self):
        self.front('''> _ _
LET 200 COLS
LET 201 ROWS
#ifdef "BPLUS"
LET 202 1
#endif
#ifdef "MODE_BPLUS"
LET 203 1
#endif
#ifdef "BBC_BPLUS"
LET 204 1
#endif
#ifdef "BBC_V2PLUS"
LET 205 1
#endif
DONE''', subtarget="BPLUS")
        data = self.back(target="BBC", subtarget="BPLUS")
        self.assertEqual(data[:3], bytes([2, 0x90, 2]))
        self.code(data, [51, 200, 40, 51, 201, 32, 51, 202, 1, 51, 203, 1, 51, 204, 1, 51, 205, 1, 22])

    def test_bplus_v3_spanish_header_and_case_insensitivity(self):
        self.front("> _ _ DONE", v3=True, target="bbc", subtarget="bplus")
        data = self.back(target="bbc", subtarget="bplus", language="ES")
        self.assertEqual(data[:3], bytes([3, 0x91, 2]))

    def test_spanish_header(self):
        self.front("> _ _ DONE")
        data = self.back(language="ES")
        self.assertEqual(data[1], 0x91)
        self.assertEqual(data[2], 1)

    def test_v3_symbols_indir_and_setat(self):
        self.front('''> _ _
#ifdef "BBC_V3"
INDIR 200
LET 201 0
SETAT 255 2
#endif
DONE''', v3=True)
        data = self.back()
        self.assertEqual(data[0], 3)
        self.code(data, [122, 200, 51, 201, 0, 124, 255, 2, 22])

    def test_native_beep_pause_and_extended_pitch_range(self):
        self.front("> _ _ BEEP 5 120\nBEEP 7 0\nBEEP 9 255\nPAUSE 50\nDONE")
        self.code(self.back(), [64, 5, 120, 64, 7, 0, 64, 9, 255, 35, 50, 22])

    def test_indirect_beep_operands_are_not_normalised(self):
        self.front("> _ _ BEEP @200 @201\nDONE", v3=True)
        self.code(self.back(), [122, 201, 192, 200, 201, 22])

    def test_xplay_uses_native_tick_and_pitch_units(self):
        self.front('> _ _ XPLAY "T120 O4 L4 C"\nDONE')
        self.code(self.back(), [64, 25, 120, 22])

    def test_split_screen_translation(self):
        self.front("> _ _ XSPLITSCR 2\nXSPLITSCR 0\nDONE", v3=True)
        self.code(self.back(), [87, 2, 15, 87, 0, 15, 22])

    def test_optimiser_does_not_share_different_indirection(self):
        self.front('''> _ _ LET 200 7
DONE
> _ _ LET @200 7
DONE
> _ _ LET 200 @7
DONE''', v3=True)
        data = self.back()
        self.assertEqual(len(set(entries(data))), 3)
        self.code(data, [51, 200, 7, 22], 0)
        self.code(data, [179, 200, 7, 22], 1)
        self.code(data, [122, 7, 51, 200, 7, 22], 2)

    def test_native_xmessages_share_actual_ddb_dictionary(self):
        texts = ["the house and the garden", "and the house is in the garden"]
        self.front(f'> _ _ XMES "{texts[0]}"\nXMESSAGE "{texts[1]}"\nDONE', v3=True)
        data = self.back()
        stream = (self.path / "GAME.XM").read_bytes()
        self.assertTrue(any((value ^ 255) >= 128 for value in stream))
        first = stream.index(0xF5) + 1
        self.assertEqual(expand(data, stream[:first]), texts[0])
        self.assertEqual(expand(data, stream[first:]), texts[1] + "\r")
        self.code(data, [120, 0, 0, 120, first & 255, first >> 8, 22])
        self.assertFalse(list(self.path.glob("*.XMB")))

    def test_oric_v3_uses_machine_id_10_and_disk_xmessages(self):
        self.front('''> _ _
LET 200 COLS
LET 201 ROWS
#ifdef "ORIC_V3"
LET 202 1
#endif
XMES "The Oric message"
DONE''', v3=True, target="ORIC")
        data = self.back(target="ORIC")
        self.assertEqual(data[:3], bytes([3, 0xA0, 95]))
        self.code(data, [51, 200, 40, 51, 201, 28, 51, 202, 1, 120, 0, 0, 22])
        stream = (self.path / "GAME.XM").read_bytes()
        self.assertEqual(expand(data, stream), "The Oric message")
        self.assertFalse(list(self.path.glob("*.XMB")))

    def test_oric_spanish_v3_uses_machine_id_10(self):
        self.front("> _ _ DONE", v3=True, target="ORIC")
        data = self.back(target="ORIC", language="ES")
        self.assertEqual(data[:3], bytes([3, 0xA1, 95]))

    def test_oric_v2_rejects_disk_xmessages_and_split_screen(self):
        self.assertIn(
            "requires -v3",
            self.front('> _ _ XMES "Not V2"\nDONE', target="ORIC", ok=False),
        )
        adventure = self.front(
            "> _ _ XSPLITSCR 10\nDONE", target="ORIC", v3=True
        )
        self.assertIn(
            "does not support XSPLITSCR",
            self.back(adventure, target="ORIC", ok=False),
        )

    def test_xmessages_cross_banks_without_chunk_gaps(self):
        rng = random.Random(1)
        texts = ["".join(rng.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", k=230)) for _ in range(80)]
        self.front("> _ _ " + "\n".join(f'XMES "{text}"' for text in texts) + "\nDONE", v3=True)
        data = self.back()
        stream = (self.path / "GAME.XM").read_bytes()
        self.assertGreater(len(stream), 16384)
        offset = 0
        start = entries(data)[0]
        for i, text in enumerate(texts):
            self.assertEqual(data[start + i*3:start + i*3 + 3], bytes([120, offset & 255, offset >> 8]))
            end = stream.index(0xF5, offset) + 1
            self.assertEqual(expand(data, stream[offset:end]), text)
            offset = end
        self.assertEqual(offset, len(stream))
        self.assertFalse(list(self.path.glob("*.XMB")))

    def test_v2_rejects_v3_extensions(self):
        for condact in ('XMES "test"', "XSPLITSCR 2", "INDIR 200"):
            with self.subTest(condact=condact):
                self.front("> _ _ " + condact + "\nDONE", ok=False)

    def test_v2_force_xmessages_cannot_bypass_backend_checks(self):
        adventure = self.front('> _ _ MES "test"\nDONE', options=["-force-x-messages"])
        self.assertIn("require", self.back(adventure, ok=False))

    def test_v2_can_explicitly_inline_xmessages(self):
        self.front('> _ _ XMESSAGE "Inline on V2+#n"\nDONE',
                   options=["-force-normal-messages"])
        data = self.back()
        self.assertEqual(data[0], 2)
        self.assertFalse((self.path / "GAME.XM").exists())

    def test_maluva_undone_is_rejected(self):
        for v3 in (False, True):
            with self.subTest(v3=v3):
                self.assertIn("XUNDONE", self.front("> _ _ XUNDONE", v3=v3, ok=False))

    def test_incompatible_backend_options_are_rejected(self):
        original = self.front("> _ _ DONE")
        for option in ("-b=0x2880", "-p", "-np", "-x", "-ch", "-3h"):
            with self.subTest(option=option):
                self.back(copy.deepcopy(original), options=[option], ok=False)
        self.back(copy.deepcopy(original), options=["-b=0x8400"])

    def test_oversized_ddb_is_rejected(self):
        rng = random.Random(2)
        body = "> _ _ " + "\n".join('MES "' + "".join(rng.choices("ABCDEFGHIJKLMNOPQRSTUVXYZ0123456789", k=400)) + '"' for _ in range(90))
        self.front(body + "\nDONE")
        self.assertIn("boundary", self.back(ok=False))

    def test_oversized_xmessages_are_rejected(self):
        adventure = self.front('> _ _ XMES "test"\nDONE', v3=True)
        adventure["xmessages"] = [{"Text": "Q" * 500} for _ in range(140)]
        self.assertIn("65535", self.back(adventure, ok=False))

    def test_combined_assets_limit_is_checked(self):
        rng = random.Random(3)
        body = '> _ _ XMES "test"\n' + "\n".join(
            'MES "' + "".join(rng.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", k=400)) + '"'
            for _ in range(20))
        adventure = self.front(body + "\nDONE", v3=True)
        adventure["xmessages"] = [{"Text": "Q" * 500} for _ in range(120)]
        self.assertIn("combined", self.back(adventure, ok=False))

    def test_upstream_blank_games_compile_for_both_languages_and_versions(self):
        for lang in ("EN", "ES"):
            for v3 in (False, True):
                with self.subTest(language=lang, v3=v3):
                    cmd = [str(self.binary), "BBC", "MASTER", str(ROOT / f"BLANK_{lang}.DSF"),
                           str(self.path / "test.json")]
                    if v3:
                        cmd.append("-v3")
                    result = subprocess.run(cmd, cwd=self.path, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    data = self.back(language=lang)
                    self.assertEqual(data[0], 3 if v3 else 2)
                    self.assertEqual(data[1], 0x90 | int(lang == "ES"))
                    self.assertEqual(data[2], 1)

    def test_other_targets_still_compile(self):
        for target in ("CPC", "ZX"):
            with self.subTest(target=target):
                self.front("> _ _ BEEP 5 120\nDONE", target=target)
                data = self.back(target=target)
                self.assertEqual(data[0], 2)
                self.assertEqual(data[1] >> 4, 3 if target == "CPC" else 1)


if __name__ == "__main__":
    unittest.main()
