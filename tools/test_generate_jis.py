"""Independent Windows 106 output oracle for generated ZMK bindings."""
import hashlib
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from generate_jis import MARKER, transform

ROOT = Path(__file__).resolve().parents[1]
# Physically pressed Shift column. Microsoft kbd106.c + QMK HID aliases.
JIS = {
    "N2": '2"', "N6": "6&", "N7": "7'", "N8": "8(", "N9": "9)",
    "N0": "0\0", "MINUS": "-=", "EQUAL": "^~", "LBKT": "@"+chr(96),
    "RBKT": "[{", "NON_US_HASH": "]}", "INT1": "\\_", "INT3": "\\|",
    "SEMI": ";+", "SQT": ":*",
}
US_PRINTED = {
    "N2": "2@", "N6": "6^", "N7": "7&", "N8": "8*", "N9": "9(",
    "N0": "0)", "MINUS": "-_", "EQUAL": "=+", "LBKT": "[{",
    "RBKT": "]}", "BACKSLASH": "\\|", "SEMI": ";:", "SQT": "'\"",
    "GRAVE": chr(96)+"~",
}
MORPH = re.compile(
    r"(\w+): \w+ \{[^{}]*?bindings = <&kp ([^>]+)>, <&kp ([^>]+)>;"
    r"\s*mods = <\(MOD_LSFT \| MOD_RSFT\)>;", re.S,
)


def parse_sample(binding):
    result = transform(f'/ {{ bindings = <{binding}>; }};\n')
    rendered = re.search(r"/ \{ bindings = <(.+?)>; \};", result)[1].strip()
    return rendered, {m[0]: (m[1], m[2]) for m in MORPH.findall(result)}


def output(rendered, morphs, shift):
    if rendered.startswith("&kp "):
        code, effective_shift = rendered.split()[1], shift
    else:
        code = morphs[rendered[1:]][shift]
        effective_shift = False  # mod-morph's default masks the explicit Shift
    if code.startswith("LS("):
        code, effective_shift = code[3:-1], True
    return JIS[code][effective_shift]


class GenerateJis(unittest.TestCase):
    def test_all_changed_printable_pairs(self):
        self.assertEqual(len(US_PRINTED), 14)
        for usage, expected in US_PRINTED.items():
            actual, morphs = parse_sample("&kp " + usage)
            for pressed_shift in ("none", "left", "right"):
                with self.subTest(usage=usage, shift=pressed_shift):
                    self.assertEqual(output(actual, morphs, pressed_shift != "none"),
                                     expected[pressed_shift != "none"])

    def test_existing_lower_parens(self):
        for name, expected in [("LPAR", "("), ("RPAR", ")")]:
            code, morphs = parse_sample("&kp " + name)
            self.assertEqual(output(code, morphs, False), expected)

    def test_hold_retains_same_layer(self):
        self.assertEqual(parse_sample("&lt 3 BACKSLASH")[0], "&lt 3 INT3")
        self.assertEqual(parse_sample("&lt 2 RET")[0], "&lt 2 RET")

    def test_editor_changes_propagate(self):
        old = "/ { bindings = <&kp A>; };\n"
        new = old.replace(" A>", " NUMBER_6>")
        self.assertIn("&kp A", transform(old))
        actual, morphs = parse_sample("&kp NUMBER_6")
        self.assertEqual(output(actual, morphs, True), "^")

    def test_ignores_unrelated_bindings_and_comments(self):
        old = ('/ { // &kp GRAVE\n'
               'display-name = "&kp SQT"; sensor-bindings = <&m N2>;\n'
               'bindings = <&mkp LCLK &SandS LSHFT SPACE &kp A '
               '&kp KP_N8 &lt 2 RET &lt 5 LANG1 &kp N2 /* preserve */>;\n};')
        new = transform(old)
        for unchanged in ('// &kp GRAVE', '"&kp SQT"', 'sensor-bindings = <&m N2>',
                          '&mkp LCLK', '&SandS LSHFT SPACE', '&kp A',
                          '&kp KP_N8', '&lt 2 RET', '&lt 5 LANG1', '/* preserve */'):
            self.assertIn(unchanged, new)

    def test_canonical_invariant_and_generated_file_reject(self):
        path = ROOT / "config/ZaruBall.keymap"
        original = path.read_bytes()
        generated = transform(original.decode())
        self.assertIn(MARKER, generated)
        self.assertEqual(generated, transform(original.decode()))
        self.assertEqual(hashlib.sha256(path.read_bytes()).digest(),
                         hashlib.sha256(original).digest())
        self.assertEqual(generated.count('layers = <0>'), original.count(b'layers = <0>'))
        self.assertIn('&lt 3 INT3', generated)
        with self.assertRaises(ValueError):
            transform(generated)

    def test_cli_cannot_write_over_canonical(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "src.keymap"
            original = b"/ { bindings = <&kp N2>; };\r\n"
            path.write_bytes(original)
            script = ROOT / "tools/generate_jis.py"
            run = [sys.executable, str(script), "--source", str(path), "--output"]
            self.assertNotEqual(subprocess.run(run + [str(path)], capture_output=True).returncode, 0)
            self.assertEqual(path.read_bytes(), original)
            output = path.with_name("jis.keymap")
            subprocess.run(run + [str(output)], check=True)
            self.assertEqual(output.read_bytes().decode(), transform(original.decode()))


if __name__ == "__main__":
    unittest.main()
