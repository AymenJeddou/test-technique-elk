#!/usr/bin/env python3
"""Injecte du texte dans une VM VirtualBox via scancodes, clavier invite AZERTY (fr).

keyboardputstring envoie des scancodes US : sur un invite configure en AZERTY
le texte arrive deforme. Ce module traduit chaque caractere ASCII vers la
touche physique et les modificateurs qui le produisent sur un clavier francais.

Usage:
    python vbtype.py "<vm>" "commande a taper"      # tape puis Entree
    python vbtype.py "<vm>" --no-enter "texte"
"""
import subprocess
import sys
import time

VBOXMANAGE = r"C:\Program Files\Oracle\VirtualBox\VBoxManage.exe"

SHIFT, ALTGR = "SHIFT", "ALTGR"
ENTER = [0x1c, 0x9c]
TAB = [0x0f, 0x8f]

# touche physique (scancode make) -> (normal, shift, altgr) sur layout fr
_ROWS = {
    0x02: ("&", "1", None),     0x03: ("\u00e9", "2", "~"),
    0x04: ('"', "3", "#"),      0x05: ("'", "4", "{"),
    0x06: ("(", "5", "["),      0x07: ("-", "6", "|"),
    0x08: ("\u00e8", "7", "`"), 0x09: ("_", "8", "\\"),
    0x0a: ("\u00e7", "9", "^"), 0x0b: ("\u00e0", "0", "@"),
    0x0c: (")", "\u00b0", "]"), 0x0d: ("=", "+", "}"),
    0x1b: ("$", "\u00a3", "\u00a4"),
    0x28: ("\u00f9", "%", None), 0x2b: ("*", "\u00b5", None),
    0x29: ("\u00b2", None, None),
    0x32: (",", "?", None),     0x33: (";", ".", None),
    0x34: (":", "/", None),     0x35: ("!", "\u00a7", None),
    0x56: ("<", ">", None),     0x39: (" ", None, None),
}
_LETTERS = {
    "a": 0x10, "z": 0x11, "e": 0x12, "r": 0x13, "t": 0x14, "y": 0x15,
    "u": 0x16, "i": 0x17, "o": 0x18, "p": 0x19,
    "q": 0x1e, "s": 0x1f, "d": 0x20, "f": 0x21, "g": 0x22, "h": 0x23,
    "j": 0x24, "k": 0x25, "l": 0x26, "m": 0x27,
    "w": 0x2c, "x": 0x2d, "c": 0x2e, "v": 0x2f, "b": 0x30, "n": 0x31,
}

CHARMAP = {"\n": None, "\t": None}
for _code, (_plain, _shifted, _altgr) in _ROWS.items():
    if _plain is not None:
        CHARMAP.setdefault(_plain, (_code, None))
    if _shifted is not None:
        CHARMAP.setdefault(_shifted, (_code, SHIFT))
    if _altgr is not None:
        CHARMAP.setdefault(_altgr, (_code, ALTGR))
for _char, _code in _LETTERS.items():
    CHARMAP[_char] = (_code, None)
    CHARMAP[_char.upper()] = (_code, SHIFT)


def scancodes(text):
    """Traduit le texte en groupes de scancodes, un groupe par caractere.

    Le groupe est l'unite indivisible : couper entre l'appui de Shift et la
    touche elle-meme ferait perdre le modificateur.
    """
    groups = []
    for char in text:
        if char == "\n":
            groups.append(list(ENTER))
            continue
        if char == "\t":
            groups.append(list(TAB))
            continue
        entry = CHARMAP.get(char)
        if entry is None:
            raise ValueError("caractere hors du mappage fr: %r" % char)
        code, mod = entry
        group = []
        if mod is SHIFT:
            group.append(0x2a)
        elif mod is ALTGR:
            group += [0xe0, 0x38]
        group += [code, code | 0x80]
        if mod is SHIFT:
            group.append(0xaa)
        elif mod is ALTGR:
            group += [0xe0, 0xb8]
        groups.append(group)
    return groups


def _flush(vm, batch):
    subprocess.run(
        [VBOXMANAGE, "controlvm", vm, "keyboardputscancode",
         *("%02x" % code for code in batch)],
        check=True, capture_output=True)
    time.sleep(0.06)


def send(vm, text, enter=True, chunk=32):
    """Tape le texte dans la VM, sans jamais scinder un groupe entre deux appels."""
    batch = []
    for group in scancodes(text + ("\n" if enter else "")):
        if len(batch) + len(group) > chunk:
            _flush(vm, batch)
            batch = []
        batch += group
    if batch:
        _flush(vm, batch)


if __name__ == "__main__":
    args = sys.argv[1:]
    enter = True
    if "--no-enter" in args:
        args.remove("--no-enter")
        enter = False
    send(args[0], args[1], enter=enter)
