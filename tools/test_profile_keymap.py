
import re
import unittest
from pathlib import Path
from generate_jis import transform
from test_generate_jis import output, MORPH

ROOT=Path(__file__).resolve().parents[1]
TOP_ROW=("N1","N2","N3","N4","N5","NUMBER_6","N7","N8","N9","N0")
ROUTES=re.compile(r"(\w+): \w+ \{\s*compatible = \"zaruball,behavior-host-route\";"
                  r"\s*#binding-cells = <0>;\s*bindings = <([^>]+)>, <([^>]+)>;")
class ProfileKeymap(unittest.TestCase):
    def test_full_number_row_both_paths(self):
        expected = "!@#$%^&*()"
        for key, expected_char in zip(TOP_ROW, expected):
            with self.subTest(key=key):
                sample=f"/ {{ bindings = <&kp {key}>; }};\n"
                generated=transform(sample,by_profile=True)
                binding=re.search(r"/ \{ bindings = <(.+?)>; \};",generated)[1].strip()
                routes={a:(b,c) for a,b,c in ROUTES.findall(generated)}
                if binding.startswith("&kp "):
                    self.assertIn(key,{"N1","N3","N4","N5"})
                    self.assertEqual(binding,"&kp "+key)
                    continue
                us,jis=routes[binding[1:]]
                self.assertEqual(us,"&kp "+key)
                morphs={a:(b,c) for a,b,c in MORPH.findall(generated)}
                self.assertEqual(output(jis,morphs,True),expected_char)
                self.assertEqual(output(jis,morphs,False),key[-1])
    def test_ten_bluetooth_slots_and_hold_tap_preserved(self):
        canonical=(ROOT/"config/ZaruBall.keymap").read_text()
        generated=transform(canonical,by_profile=True)
        routes={a:(b,c) for a,b,c in ROUTES.findall(generated)}
        self.assertIn(("&lt 3 BACKSLASH","&lt 3 INT3"),routes.values())
        self.assertEqual(re.findall(r"&bt BT_(?:SEL \d+|CLR_ALL|CLR)\b",canonical),
                         re.findall(r"&bt BT_(?:SEL \d+|CLR_ALL|CLR)\b",generated))
        self.assertEqual(re.findall(r"&bt BT_SEL (\d+)",generated),[str(i) for i in range(10)])
        self.assertNotIn("behavior-host-mode",generated)
