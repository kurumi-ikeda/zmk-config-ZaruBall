#!/usr/bin/env python3
"""Generate a Windows JIS punctuation variant of a canonical ZMK 0.3 keymap.

Usage:
    python generate_jis.py --source config/ZaruBall.keymap --output ZaruBall-jis.keymap

Only affected &kp arguments and bare &lt ... BACKSLASH arguments inside
bindings properties are changed. Comments, strings, directives, unrelated
bindings, layer indices, and source-file bytes are preserved.

The supplied Windows Japan 106/109 mapping assumes IME is off.
"""

from __future__ import annotations

import argparse
import bisect
import os
from pathlib import Path
import re
import sys
from dataclasses import dataclass


MARKER = "ZARUBALL_GENERATED_WINDOWS_JIS_V1"
PREFIX = "zaruball_jis_gen_"


@dataclass(frozen=True)
class Token:
    value: str
    start: int
    end: int


# Each target is (HID key-code spelling, implicit Shift).
# The two entries are selected by unshifted / physically shifted US input.
PAIRS = {
    "N2": (("N2", False), ("LBKT", False)),
    "N6": (("N6", False), ("EQUAL", False)),
    "N7": (("N7", False), ("N6", True)),
    "N8": (("N8", False), ("SQT", True)),
    "N9": (("N9", False), ("N8", True)),
    "N0": (("N0", False), ("N9", True)),
    "MINUS": (("MINUS", False), ("INT1", True)),
    "EQUAL": (("MINUS", True), ("SEMI", True)),
    "LBKT": (("RBKT", False), ("RBKT", True)),
    "RBKT": (("NON_US_HASH", False), ("NON_US_HASH", True)),
    "BACKSLASH": (("INT3", False), ("INT3", True)),
    "SEMI": (("SEMI", False), ("SQT", False)),
    "SQT": (("N7", True), ("N2", True)),
    "GRAVE": (("LBKT", True), ("EQUAL", True)),
}

# alias -> (canonical US key, US implicit Shift)
ALIASES: dict[str, tuple[str, bool]] = {}


def aliases(key: str, shifted: bool, *names: str) -> None:
    for name in names:
        ALIASES[name] = (key, shifted)


for _key in PAIRS:
    aliases(_key, False, _key)

for _digit in (2, 6, 7, 8, 9, 0):
    aliases(f"N{_digit}", False, f"NUMBER_{_digit}")

aliases("MINUS", False, "MINUS")
aliases("EQUAL", False, "EQUAL")
aliases("LBKT", False, "LEFT_BRACKET")
aliases("RBKT", False, "RIGHT_BRACKET")
aliases("BACKSLASH", False, "BSLH")
aliases("SEMI", False, "SEMICOLON")
aliases("SQT", False, "SINGLE_QUOTE", "APOSTROPHE", "APOS")
aliases("GRAVE", False, "GRAVE_ACCENT")

aliases("N2", True, "AT", "AT_SIGN")
aliases("N6", True, "CARET")
aliases("N7", True, "AMPS", "AMPERSAND")
aliases("N8", True, "ASTRK", "ASTERISK", "STAR")
aliases("N9", True, "LPAR", "LEFT_PARENTHESIS")
aliases("N0", True, "RPAR", "RIGHT_PARENTHESIS")
aliases("MINUS", True, "UNDER", "UNDERSCORE")
aliases("EQUAL", True, "PLUS")
aliases("LBKT", True, "LBRC", "LEFT_BRACE")
aliases("RBKT", True, "RBRC", "RIGHT_BRACE")
aliases("BACKSLASH", True, "PIPE")
aliases("SEMI", True, "COLON")
aliases("SQT", True, "DQT", "DOUBLE_QUOTES", "DOUBLE_QUOTE")
aliases("GRAVE", True, "TILDE")

SHIFT_WRAPPERS = {"LS", "RS"}
OTHER_WRAPPERS = {"LC", "RC", "LA", "RA", "LG", "RG"}
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")
NUMBER = re.compile(r"(?:0[xX][0-9A-Fa-f]+|[0-9]+)[uUlL]*")


def tokenize(text: str) -> list[Token]:
    """Lex significant DTS tokens while leaving all original trivia in place."""
    result: list[Token] = []
    i = 0
    line_has_token = False

    while i < len(text):
        c = text[i]

        if c.isspace() or (i == 0 and c == "\ufeff"):
            if c in "\r\n":
                line_has_token = False
            i += 1
            continue

        if text.startswith("//", i):
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
            continue

        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            if end < 0:
                raise ValueError("Unterminated block comment")
            if "\n" in text[i:end + 2] or "\r" in text[i:end + 2]:
                line_has_token = False
            i = end + 2
            continue

        # Ignore CPP directives, including backslash-continued lines.
        # DTS properties such as #binding-cells are not CPP directives.
        if c == "#" and not line_has_token:
            directive = re.match(
                r"#\s*(include|define|undef|if|ifdef|ifndef|elif|else|endif|"
                r"error|warning|pragma|line)\b",
                text[i:],
            )
            if directive:
                while True:
                    end = text.find("\n", i)
                    if end < 0:
                        i = len(text)
                        break
                    continued = text[i:end].rstrip("\r").endswith("\\")
                    i = end + 1
                    if not continued:
                        break
                line_has_token = False
                continue

        start = i
        if c in "\"'":
            quote = c
            i += 1
            while i < len(text):
                if text[i] == "\\":
                    i += 2
                elif text[i] == quote:
                    i += 1
                    break
                else:
                    i += 1
            else:
                raise ValueError("Unterminated quoted string")
            if i > len(text):
                raise ValueError("Unterminated quoted string")
        else:
            match = IDENTIFIER.match(text, i) or NUMBER.match(text, i)
            i = match.end() if match else i + 1

        result.append(Token(text[start:i], start, i))
        line_has_token = True

    return result


def expression_end(tokens: list[Token], start: int, limit: int) -> int:
    """Return the end of one bare, function-like, or parenthesized cell."""
    if start >= limit or tokens[start].value in {"&", "<", ">", ",", ";"}:
        raise ValueError("Missing behavior parameter")

    if tokens[start].value == "(":
        opening = start
    elif start + 1 < limit and tokens[start + 1].value == "(":
        opening = start + 1
    else:
        return start + 1

    depth = 0
    for i in range(opening, limit):
        value = tokens[i].value
        if value == "(":
            depth += 1
        elif value == ")":
            depth -= 1
            if depth == 0:
                return i + 1
    raise ValueError("Unbalanced parentheses in behavior parameter")


def decode_key(
    values: list[str],
) -> tuple[str, bool, tuple[str, ...]] | None:
    """Decode supported aliases and nested ZMK modifier functions."""
    if len(values) == 1:
        found = ALIASES.get(values[0])
        return (found[0], found[1], ()) if found else None

    if len(values) >= 3 and values[0] == "(" and values[-1] == ")":
        return decode_key(values[1:-1])

    if (
        len(values) >= 4
        and values[1] == "("
        and values[-1] == ")"
        and values[0] in SHIFT_WRAPPERS | OTHER_WRAPPERS
    ):
        inner = decode_key(values[2:-1])
        if inner is None:
            return None
        key, shifted, wrappers = inner
        if values[0] in SHIFT_WRAPPERS:
            return key, True, wrappers
        return key, shifted, (values[0],) + wrappers

    return None


def render_target(target: tuple[str, bool], wrappers: tuple[str, ...]) -> str:
    usage, shifted = target
    result = f"LS({usage})" if shifted else usage
    for wrapper in reversed(wrappers):
        result = f"{wrapper}({result})"
    return result


def transform(text: str, *, by_profile: bool = False) -> str:
    """Return generated DTS text without modifying or accessing any files."""
    if not isinstance(text, str):
        raise TypeError("transform() requires str")
    if MARKER in text:
        raise ValueError("Generated input is not allowed; use the canonical US file")

    tokens = tokenize(text)
    if any(t.value.startswith(PREFIX) for t in tokens):
        raise ValueError("Input contains reserved generated behavior identifiers")

    newline = "\r\n" if "\r\n" in text else "\n"
    line_starts = [0]
    line_starts.extend(m.end() for m in re.finditer("\n", text))

    edits: dict[int, tuple[int, str]] = {}
    audit: list[str] = []
    morphs: dict[tuple[str, str], str] = {}
    visited: set[int] = set()
    routes: dict[tuple[str, str], str] = {}

    def replace_token(index: int, replacement: str) -> None:
        token = tokens[index]
        if token.start in edits:
            raise ValueError("Overlapping transformation")
        edits[token.start] = (token.end, replacement)

    def replace_expression(start: int, end: int, replacement: str) -> None:
        # Replace significant tokens separately so embedded comments survive.
        replace_token(start, replacement)
        for index in range(start + 1, end):
            replace_token(index, "")

    def morph_label(low: str, high: str) -> str:
        pair = (low, high)
        if pair not in morphs:
            morphs[pair] = f"{PREFIX}m{len(morphs)}"
        return morphs[pair]

    def add_route(start: int, end: int, target: str) -> str:
        # Bind the original logical key/hold-tap as US, and the proven conversion as JIS.
        original = "&" + tokens[start + 1].value
        if end > start + 2:
            original += " " + " ".join(t.value for t in tokens[start + 2:end])
        pair = (original, target)
        label = routes.setdefault(pair, f"{PREFIX}r{len(routes)}")
        replace_token(start + 1, label)
        for index in range(start + 2, end):
            replace_token(index, "")
        return "&" + label

    def record(start: int, end: int, replacement: str) -> None:
        line = bisect.bisect_right(line_starts, tokens[start].start)
        original = " ".join(t.value for t in tokens[start:end])
        audit.append(f" * Source line {line}: {original} -> {replacement}")

    # Match only the exact property name "bindings", never sensor-bindings,
    # input-processors, quoted text, comments, or preprocessor definitions.
    for property_index, token in enumerate(tokens):
        if token.value != "bindings":
            continue
        if property_index and tokens[property_index - 1].value in {"-", ","}:
            continue
        if (
            property_index + 1 >= len(tokens)
            or tokens[property_index + 1].value != "="
        ):
            continue

        end = property_index + 2
        while end < len(tokens) and tokens[end].value != ";":
            end += 1
        if end == len(tokens):
            raise ValueError("Unterminated bindings property")

        angle_depth = 0
        paren_depth = 0
        i = property_index + 2
        while i < end:
            value = tokens[i].value
            if value == "(":
                paren_depth += 1
            elif value == ")":
                paren_depth -= 1
            elif paren_depth == 0:
                if value == "<":
                    angle_depth += 1
                elif value == ">":
                    angle_depth -= 1

            if (
                value != "&"
                or angle_depth != 1
                or paren_depth != 0
                or i + 1 >= end
                or tokens[i + 1].value not in {"kp", "lt"}
            ):
                i += 1
                continue

            if i in visited:
                raise ValueError("Repeated binding context")
            visited.add(i)

            behavior = tokens[i + 1].value
            arg_start = i + 2
            # Parameterless &kp is legitimate in hold-tap definitions.
            if arg_start >= end or tokens[arg_start].value in {"&", ">", ","}:
                i += 2
                continue

            first_end = expression_end(tokens, arg_start, end)

            if behavior == "lt":
                tap_start = first_end
                if tap_start >= end or tokens[tap_start].value in {"&", ">", ","}:
                    i = first_end
                    continue
                tap_end = expression_end(tokens, tap_start, end)
                tap_values = [t.value for t in tokens[tap_start:tap_end]]

                # INT3 naturally gives backslash / Shift+pipe on Windows JIS.
                # Keep the original &lt behavior and first parameter verbatim:
                # its hold layer, flavor, timing, and overrides remain intact.
                # No zero-cell tap behavior is passed through hold-tap, so no
                # assumption about hold-tap parameter substitution is needed.
                if (
                    len(tap_values) == 1
                    and ALIASES.get(tap_values[0]) == ("BACKSLASH", False)
                ):
                    layer = " ".join(t.value for t in tokens[arg_start:first_end])
                    target = f"&lt {layer} INT3"
                    if by_profile:
                        target = add_route(i, tap_end, target)
                    else:
                        replace_expression(tap_start, tap_end, "INT3")
                    record(i, tap_end, target)
                elif by_profile and decode_key(tap_values) is not None:
                    raise ValueError("JIS symbol in layer-tap needs an explicit conversion rule")
                i = tap_end
                continue

            values = [t.value for t in tokens[arg_start:first_end]]
            decoded = decode_key(values)
            if decoded is None:
                if any(v in ALIASES for v in values):
                    line = bisect.bisect_right(line_starts, tokens[i].start)
                    raise ValueError(
                        f"Unsupported affected &kp expression on line {line}: "
                        + " ".join(values)
                    )
                i = first_end
                continue

            key, forced_shift, wrappers = decoded
            low_target, high_target = PAIRS[key]

            if forced_shift:
                low_target = high_target

            low = render_target(low_target, wrappers)
            high = render_target(high_target, wrappers)

            # Natural JIS shift pairs need no mod-morph.
            natural_pair = (
                not forced_shift
                and low_target[0] == high_target[0]
                and not low_target[1]
                and high_target[1]
            )

            # A fixed shifted symbol is unaffected by additional physical
            # Shift. A fixed unshifted symbol must mask physical Shift.
            fixed_shifted = forced_shift and low_target[1]

            if natural_pair or fixed_shifted:
                replacement = f"&kp {low}"
                if by_profile:
                    replacement = add_route(i, first_end, replacement)
                else:
                    replace_expression(arg_start, first_end, low)
                record(i, first_end, replacement)
            else:
                label = morph_label(low, high)
                replacement = f"&{label}"
                if by_profile:
                    replacement = add_route(i, first_end, replacement)
                else:
                    replace_token(i + 1, label)
                    replace_expression(arg_start, first_end, "")
                record(i, first_end, replacement)

            i = first_end

    output = text
    for start, (end, replacement) in sorted(edits.items(), reverse=True):
        output = output[:start] + replacement + output[end:]

    header = newline.join([
        f"/* {MARKER}",
        (" * Generated per-endpoint US/Windows JIS variant."
         if by_profile else " * Generated Windows Japan 106/109 variant; IME off."),
        " * Edit the canonical US keymap and regenerate this file.",
        " */",
        "",
    ])
    if output.startswith("\ufeff"):
        output = "\ufeff" + header + output[1:]
    else:
        output = header + output

    trailer = [
        "",
        "/*",
        " * Transformation audit: line numbers refer to the canonical input.",
        *audit,
        " *",
        " * Bare &lt BACKSLASH uses INT3 and retains the original &lt behavior.",
        " * Mod-morph nodes below have zero binding cells and are called directly.",
        " * Default mod-morph masking suppresses physical left/right Shift only",
        " * on the morphed branch; keep-mods is deliberately omitted.",
        " * ZMK explicit modifier masks affect explicit modifiers only.",
        " * LS(...) supplies implicit Shift, which survives that mask, including",
        " * when the same HID usage is pressed with an implicit Shift modifier.",
        " */",
    ]

    if morphs:
        trailer.extend([
            "",
            "#include <dt-bindings/zmk/modifiers.h>",
            "",
            "/ {",
            "    behaviors {",
        ])
        for (low, high), label in morphs.items():
            trailer.extend([
                f"        {label}: {label} {{",
                '            compatible = "zmk,behavior-mod-morph";',
                "            #binding-cells = <0>;",
                f"            bindings = <&kp {low}>, <&kp {high}>;",
                "            mods = <(MOD_LSFT | MOD_RSFT)>;",
                "        };",
            ])
        trailer.extend(["    };", "};"])

    if by_profile:
        trailer.extend(["", "/ {", "    behaviors {"])
        for (us, jis), label in routes.items():
            trailer.extend([
                f"        {label}: {label} {{",
                '            compatible = "zaruball,behavior-host-route";',
                "            #binding-cells = <0>;",
                f"            bindings = <{us}>, <{jis}>;",
                "        };",
            ])
        trailer.extend(["    };", "};"])

    if not output.endswith(("\r", "\n")):
        output += newline
    return output + newline.join(trailer) + newline


def same_file(source: Path, output: Path) -> bool:
    if source.resolve() == output.resolve():
        return True
    if output.exists():
        return os.path.samefile(source, output)
    return False


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate a standalone Windows JIS variant of a ZMK keymap."
    )
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--by-profile", action="store_true",
                        help="generate US/JIS routing by Bluetooth profile, preserving the canonical Bluetooth layer")
    args = parser.parse_args()

    try:
        if not args.source.is_file():
            raise ValueError(f"Source is not a regular file: {args.source}")
        if same_file(args.source, args.output):
            raise ValueError("Source and output must be different files")
        if args.output.exists() and not args.output.is_file():
            raise ValueError(f"Output is not a regular file: {args.output}")

        # Binary reads preserve CRLF, UTF-8 BOM, and all source bytes.
        original = args.source.read_bytes()
        generated = transform(original.decode("utf-8"),
                              by_profile=args.by_profile).encode("utf-8")

        # Perform all parsing and validation before opening the output.
        if same_file(args.source, args.output):
            raise ValueError("Source and output must be different files")
        with args.output.open("wb") as stream:
            stream.write(generated)
        return 0

    except (OSError, UnicodeError, ValueError) as exc:
        print(f"{parser.prog}: error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
