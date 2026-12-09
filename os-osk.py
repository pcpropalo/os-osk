#!/usr/bin/env python3
# os-osk — onscreen keyboard v26.12-alpha
# https://github.com/pcpropalo/os-osk
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 pcpropalo
# Developed with AI tools
# deps: gtk3 python-gobject libX11 libXtst


import ctypes
import ctypes.util
import gi
import re
import subprocess
import sys

gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib

# ─── Window, scale, font, spacing settings ───────────────────────────────────
SCALES = (0.8, 0.9, 1.0, 1.1, 1.2)       # window scales (cycled by the ⤢ key)
SCALE_START = 1                          # starting scale — index into SCALES
WINDOW_WIDTH_RATIO = 0.33                # window width as a fraction of the screen width
WINDOW_HEIGHT_RATIO = 0.25               # window height as a fraction of the screen height
WINDOW_X_DIVISOR = 3.8                   # left margin = screen width / this number
WINDOW_BOTTOM_GAP = 64                   # gap of the bottom edge from the bottom of the screen, px
KEY_SPACING = 3                          # gap between keys, px
GRID_MARGIN = 3                          # margin around the grid, px
FONT_FAMILY = ''                         # font family; empty — system font
FONT_SIZE = 14                           # font size at scale 1.0
PRESSED_BOLD = True                      # bold font for the pressed key

# ─── Behavior settings ──────────────────────────────────────────────────────
MOD_HOLD_MS = 1500                       # modifier hold without a following key, ms
SYNC_MS = 400                            # period of syncing the grid with the server, ms
GROUP_CHECK_US = 250000                  # minimum interval of a server query, us
FN_MAP_US = 15000                        # pause after remapping the map to type an Fn character, us
FN_TAP_US = 15000                        # pause after tapping an Fn character, us

# Special keys: grid label -> (keysym, width in buttons, height in buttons).
# keysym None means an interface key: language, tray, enter, scale, layer.
special_keys = {
    'Esc': ('Escape', 1, 1), 'Print': ('Print', 1, 1), 'Tab': ('Tab', 1, 1),
    'Caps': ('Caps_Lock', 1, 1), 'Enter\n\n  ↲': ('Return', 1, 2), 'Back': ('BackSpace', 1, 1),
    'Del': ('Delete', 1, 1), 'Shift': ('Shift_L', 1, 1), 'Shift.': ('Shift_R', 1, 1),
    'Ctrl': ('Control_L', 1, 1), 'Ctrl.': ('Control_R', 1, 1), 'Alt': ('Alt_L', 1, 1),
    'Alt.': ('Alt_R', 1, 1), 'Super': ('Super_L', 1, 1), 'Menu': ('Menu', 1, 1),
    'Space': ('space', 5, 1), 'Home': ('Home', 1, 1), 'End': ('End', 1, 1),
    'Pgup': ('Prior', 1, 1), 'Pgdn': ('Next', 1, 1), 'Ins': ('Insert', 1, 1),
    '←': ('Left', 1, 1), '↑': ('Up', 1, 1), '↓': ('Down', 1, 1), '→': ('Right', 1, 1),
    '🌐': (None, 1, 1), '▼': (None, 1, 1), '⠿': (None, 1, 2),
    '⤢': (None, 1, 2), 'Fn': (None, 1, 1),
}
special_keys.update({f'F{n}': (f'F{n}', 1, 1) for n in range(1, 13)})

# Keys that repeat input while held (like character keys).
REPEAT_KEYS = {'Back', 'Del'}

# Modifiers acting on the next key; on the right — the "left/right" index
modifiers = {'Shift': 0, 'Shift.': 1, 'Ctrl': 0, 'Ctrl.': 1, 'Alt': 0, 'Alt.': 1, 'Super': 0}

# ─── Layouts ─────────────────────────────────────────────────────────────────
# XKB code -> grid language; the language of a new layout is added here.
LANG_CODES = {'us': 'en', 'ru': 'ru', 'de': 'de', 'es': 'es', 'fr': 'fr'}

# Language -> {grid: labels by grid positions, shift: Shift level}.
layouts = {
    'en': {
        'grid': [
            ['Esc', 'F1', 'F2', 'F3', 'F4', 'F5', 'F6', 'F7', 'F8', 'F9', 'F10', 'F11', 'F12', 'Print', 'Ins', '▼'],
            ['`', '1', '2', '3', '4', '5', '6', '7', '8', '9', '0', '-', '=', 'Back', 'Del', '⠿'],
            ['Tab', 'q', 'w', 'e', 'r', 't', 'y', 'u', 'i', 'o', 'p', '[', ']', 'Enter\n\n  ↲', 'Pgup', ''],
            ['Caps', 'a', 's', 'd', 'f', 'g', 'h', 'j', 'k', 'l', ';', '\'', '\\', '', 'Pgdn', '⤢'],
            ['Shift', 'z', 'x', 'c', 'v', 'b', 'n', 'm', ',', '.', '/', 'Shift.', 'Home', '↑', 'End', ''],
            ['Ctrl', 'Super', '🌐', 'Alt', 'Space', '', '', '', '', 'Alt.', 'Menu', 'Ctrl.', '←', '↓', '→', 'Fn'],
        ],
        'shift': {
            '`': '~', '1': '!', '2': '@', '3': '#', '4': '$', '5': '%', '6': '^', '7': '&',
            '8': '*', '9': '(', '0': ')', '-': '_', '=': '+', '[': '{', ']': '}',
            ';': ':', '\'': '"', '\\': '|', ',': '<', '.': '>', '/': '?',
        },
    },
    'ru': {
        'grid': [
            ['Esc', 'F1', 'F2', 'F3', 'F4', 'F5', 'F6', 'F7', 'F8', 'F9', 'F10', 'F11', 'F12', 'Print', 'Ins', '▼'],
            ['ё', '1', '2', '3', '4', '5', '6', '7', '8', '9', '0', '-', '=', 'Back', 'Del', '⠿'],
            ['Tab', 'й', 'ц', 'у', 'к', 'е', 'н', 'г', 'ш', 'щ', 'з', 'х', 'ъ', 'Enter\n\n  ↲', 'Pgup', ''],
            ['Caps', 'ф', 'ы', 'в', 'а', 'п', 'р', 'о', 'л', 'д', 'ж', 'э', '\\', '', 'Pgdn', '⤢'],
            ['Shift', 'я', 'ч', 'с', 'м', 'и', 'т', 'ь', 'б', 'ю', '.', 'Shift.', 'Home', '↑', 'End', ''],
            ['Ctrl', 'Super', '🌐', 'Alt', 'Space', '', '', '', '', 'Alt.', 'Menu', 'Ctrl.', '←', '↓', '→', 'Fn'],
        ],
        'shift': {
            '1': '!', '2': '"', '3': '№', '4': ';', '5': '%', '6': ':', '7': '?',
            '8': '*', '9': '(', '0': ')', '-': '_', '=': '+', '\\': '/', '.': ',',
            'ё': 'Ё',
        },
    },
    # de — QWERTZ: z and y are swapped, ü ö ä ß in their standard positions
    'de': {
        'grid': [
            ['Esc', 'F1', 'F2', 'F3', 'F4', 'F5', 'F6', 'F7', 'F8', 'F9', 'F10', 'F11', 'F12', 'Print', 'Ins', '▼'],
            ['^', '1', '2', '3', '4', '5', '6', '7', '8', '9', '0', 'ß', '´', 'Back', 'Del', '⠿'],
            ['Tab', 'q', 'w', 'e', 'r', 't', 'z', 'u', 'i', 'o', 'p', 'ü', '+', 'Enter\n\n  ↲', 'Pgup', ''],
            ['Caps', 'a', 's', 'd', 'f', 'g', 'h', 'j', 'k', 'l', 'ö', 'ä', '#', '', 'Pgdn', '⤢'],
            ['Shift', 'y', 'x', 'c', 'v', 'b', 'n', 'm', ',', '.', '-', 'Shift.', 'Home', '↑', 'End', ''],
            ['Ctrl', 'Super', '🌐', 'Alt', 'Space', '', '', '', '', 'Alt.', 'Menu', 'Ctrl.', '←', '↓', '→', 'Fn'],
        ],
        'shift': {
            '1': '!', '2': '"', '3': '§', '4': '$', '5': '%', '6': '&', '7': '/', '8': '(',
            '9': ')', '0': '=', 'ß': '?', '^': '°', '´': '`', '+': '*', '#': "'",
            ',': ';', '.': ':', '-': '_',
        },
    },
    # fr — AZERTY: letters are rearranged, digits are typed through Shift
    'fr': {
        'grid': [
            ['Esc', 'F1', 'F2', 'F3', 'F4', 'F5', 'F6', 'F7', 'F8', 'F9', 'F10', 'F11', 'F12', 'Print', 'Ins', '▼'],
            ['²', '&', 'é', '"', "'", '(', '-', 'è', '_', 'ç', 'à', ')', '=', 'Back', 'Del', '⠿'],
            ['Tab', 'a', 'z', 'e', 'r', 't', 'y', 'u', 'i', 'o', 'p', '^', '$', 'Enter\n\n  ↲', 'Pgup', ''],
            ['Caps', 'q', 's', 'd', 'f', 'g', 'h', 'j', 'k', 'l', 'm', 'ù', '*', '', 'Pgdn', '⤢'],
            ['Shift', 'w', 'x', 'c', 'v', 'b', 'n', ',', ';', ':', '!', 'Shift.', 'Home', '↑', 'End', ''],
            ['Ctrl', 'Super', '🌐', 'Alt', 'Space', '', '', '', '', 'Alt.', 'Menu', 'Ctrl.', '←', '↓', '→', 'Fn'],
        ],
        'shift': {
            '²': '~', '&': '1', 'é': '2', '"': '3', "'": '4', '(': '5', '-': '6', 'è': '7',
            '_': '8', 'ç': '9', 'à': '0', ')': '°', '=': '+', 'ù': '%', '*': 'µ', ',': '?',
            ';': '.', ':': '/', '!': '§', '^': '¨', '$': '£',
        },
    },
    # es — QWERTY with ñ, ´ and ¿ ¡ in their standard positions
    'es': {
        'grid': [
            ['Esc', 'F1', 'F2', 'F3', 'F4', 'F5', 'F6', 'F7', 'F8', 'F9', 'F10', 'F11', 'F12', 'Print', 'Ins', '▼'],
            ['º', '1', '2', '3', '4', '5', '6', '7', '8', '9', '0', "'", '¡', 'Back', 'Del', '⠿'],
            ['Tab', 'q', 'w', 'e', 'r', 't', 'y', 'u', 'i', 'o', 'p', '`', '+', 'Enter\n\n  ↲', 'Pgup', ''],
            ['Caps', 'a', 's', 'd', 'f', 'g', 'h', 'j', 'k', 'l', 'ñ', '´', 'ç', '', 'Pgdn', '⤢'],
            ['Shift', 'z', 'x', 'c', 'v', 'b', 'n', 'm', ',', '.', '-', 'Shift.', 'Home', '↑', 'End', ''],
            ['Ctrl', 'Super', '🌐', 'Alt', 'Space', '', '', '', '', 'Alt.', 'Menu', 'Ctrl.', '←', '↓', '→', 'Fn'],
        ],
        'shift': {
            'º': 'ª', '1': '!', '2': '"', '3': '·', '4': '$', '5': '%', '6': '&', '7': '/',
            '8': '(', '9': ')', '0': '=', "'": '?', '¡': '¿', '`': '^', '+': '*', '´': '¨',
            ',': ';', '.': ':', '-': '_',
        },
    },
}

# ─── Fn layer: sublayers of typography, symbols, emoji, TUI box-drawing  ──────────────────────────
# Keys that keep their action in the Fn layer; the rest receive characters.
FN_KEEP = ('Shift', 'Shift.', 'Space', 'Fn', '▼', '⠿', '⤢', 'Enter\n\n  ↲')

# Sublayer -> labels by grid positions; None — an empty cell of the base grid.

FN_LAYERS = {
    'fn': [
        ['←', '↑', '→', '↓', '↔', '↕', '➜', '⇌', '⇄', '⇅', '⬅', '➡', '⇤', '⇥', '⟶', '▼'],
        ['№', '½', '⅓', '⅔', '¼', '¾', '°', '′', '″', '‰', '´', '±', '×', '÷', '−', '⠿'],
        ['€', '£', '¥', '¢', '₽', '₴', '©', '®', '™', '§', '¶', '†', '∠', None, '⌀', None],
        ['α', 'β', 'γ', 'δ', 'ε', 'η', 'θ', 'λ', 'μ', 'π', 'σ', 'φ', 'ω', None, 'Ω', '⤢'],
        ['Shift', '∑', '∫', '∂', '∆', '∇', '√', '∞', '≈', '≠', '≤', 'Shift.', '≥', '℉', '℃', None],
        ['«', '»', '„', '“', 'Space', None, None, None, None, '”', '‘', '’', '–', '—', '…', 'Fn'],
    ],
    'fn_shift': [
        ['∏', '↺', '↻', '↩', '↪', '⤴', '⤵', '∕', '≡', '≢', '≅', '≃', '≪', '≫', '⋯', '▼'],
        [ '²', '₂', '³', '₃', '₄', '∧', '∨', '¬', '⌒', '∡', '∥', '⋮', '∴', '∵', '∦', '⠿'],
        ['⌘', '∟', '⌃', '⇧', '⏎', '⌫', '⌦', '⎋', '⏏', '⌧', '␣', '⁂', '⁖', None, '⁗', None],
        ['♪', '♫', '♭', '♮', '♯', '♀', '♂', '↖', '↗', '↘', '↙', '⎆', '∗', None, '⁕', '⤢'],
        ['Shift', '▲', '△', '■', '□', '●', '○', '◆', '◇', '★', '☆', 'Shift.', '▪', '▫', '▣', None],
        ['☞', '☜', '☟', '☝', 'Space', None, None, None, None, '∓', '‹', '›', '➔', '⇱', '⇲', 'Fn'],
    ],
    'emoji': [
        ['🙂', '😊', '😄', '😁', '😂', '🤣', '😅', '😉', '😍', '🥰', '😘', '😋', '😎', '🤔', '😐', '▼'],
        ['🙄', '😏', '😒', '😔', '😢', '😭', '😤', '😠', '😱', '🤯', '😴', '🥱', '🤗', '🤒', '😷', '⠿'],
        ['👍', '👎', '👌', '✌️', '🤞', '👏', '🙌', '🙏', '💪', '👋', '🤝', '👉', '👈', None, '☝️', None],
        ['👶', '👦', '👧', '👨', '👩', '👴', '👵', '🧑', '🎓', '💻', '⌚', '🚗', '🏠', None, '🏫', '⤢'],
        ['Shift', '❤️', '💔', '💕', '✅', '❌', '⚠️', '❗', '❓', '🔥', '🎉', 'Shift.', '💯', '💬', '💡', None],
        ['📎', '✏️', '📱', '📚', 'Space', None, None, None, None, '🗓', '🎁', '🎈', '💰', '🛒', '📌', 'Fn'],
    ],
    'emoji_shift': [
        ['🐶', '🐱', '🐭', '🐹', '🐰', '🦊', '🐻', '🐼', '🐨', '🐯', '🦁', '🐮', '🐷', '🐸', '🐵', '▼'],
        ['🐺', '🐴', '🦄', '🐔', '🐧', '🐦', '🦆', '🦅', '🦉', '🐝', '🦋', '🐢', '🐬', '🐳', '🐘', '⠿'],
        ['🌸', '🌺', '🌻', '🌹', '🌷', '🌼', '💐', '🌱', '🌿', '🍀', '🍁', '🍂', '🌳', None, '🌴', None],
        ['🌈', '☀️', '⛅', '🌧️', '⛈️', '❄️', '⛄', '🌊', '🌙', '⭐', '✨', '🌍', '🌋', None, '🏔', '⤢'],
        ['Shift', '🍎', '🍌', '🍓', '🍇', '🍕', '🍔', '🍟', '🍞', '🍰', '🍫', 'Shift.', '🍦', '☕', '🍵', None],
        ['⚽', '🏆', '🎯', '🎨', 'Space', None, None, None, None, '🎮', '🎬', '🎤', '🚀', '📷', '⚡', 'Fn'],
    ],
    'TUI': [
        ['⎡', '⌉', '⎧', '⎫', '⌜', '⌝', '┌', '┐', '╭', '╮', '⎇', '▀', '▄', '▌', '▐', '▼'],
        ['⎣', '⌋', '⎩', '⎭', '⌞', '⌟', '└', '┘', '╰', '╯', '⌥', '░', '▒', '▓', '█', '⠿'],
        ['⎬', '⎨', '⎛', '⎞', '⊢', '⊣', '┬', '├', '┼', '┤', '▤', '▥', '▦', None, '▭', None],
        ['⌐', '¬', '⎝', '⎠', '⎪', '╳', '┴', '╌', '╴', '─', '▧', '▨', '▩', None, '▱', '⤢'],
        [None, '›', '╲', '╱', '╎', '╵', '╷', '▏', '│', '▕', '⎕', None, '▬', '▰', '▮', None],
        ['⌃', '‹', '⌌', '⌍', None,  None, None, None, None, '␣', '▁', '▂', '▃', '▅', '▆', 'Fn'],
    ],
}

# Labels that type a different character: the stress mark — a combining acute.
FN_ALIASES = {'´': '\u0301'}

# ─── Service constants ──────────────────────────────────────────────────────
COLS = max(len(row) for row in layouts['en']['grid'])
ROWS = len(layouts['en']['grid'])
XKB_CORE_KBD = 0x0100     # XkbUseCoreKbd
XKB_GROUPS = 4            # XkbNumKbdGroups: there are no more groups in XKB
# Keys of the system layout-switch combination: per the grp:*_toggle option from setxkbmap.
GROUP_KEYS = {'alt': 'Alt_L', 'shift': 'Shift_L', 'ctrl': 'Control_L', 'caps': 'Caps_Lock',
              'win': 'Super_L', 'super': 'Super_L', 'space': 'space', 'menu': 'Menu'}
GROUP_KEYS_FALLBACK = ['Alt_L', 'Shift_L']   # option not recognized — like grp:alt_shift_toggle
XKB_LOCKED_MODS = 9       # XkbStateRec.locked_mods — verified against XKBlib
LOCK_MASK = 2             # LockMask from X.h: indicator that Caps is on


# Input via XTEST: the character is looked up in the XKB group layout and typed by a key press.
class XTestInput:

    def __init__(self, codes=()):
        self.x11 = ctypes.CDLL(ctypes.util.find_library('X11'))
        self.xtst = ctypes.CDLL(ctypes.util.find_library('Xtst'))
        self.x11.XOpenDisplay.restype = ctypes.c_void_p
        self.x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        self.x11.XStringToKeysym.restype = ctypes.c_ulong
        self.x11.XStringToKeysym.argtypes = [ctypes.c_char_p]
        self.x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        self.x11.KeySymToUcs4.argtypes = [ctypes.c_ulong]
        self.x11.XDisplayKeycodes.argtypes = [ctypes.c_void_p] + [ctypes.POINTER(ctypes.c_ubyte)] * 2
        self.x11.XkbGetState.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p]
        self.x11.XFlush.argtypes = [ctypes.c_void_p]
        self.x11.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.x11.XFree.argtypes = [ctypes.c_void_p]
        self.x11.XGetKeyboardMapping.restype = ctypes.POINTER(ctypes.c_ulong)
        self.x11.XGetKeyboardMapping.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_int,
                                                 ctypes.POINTER(ctypes.c_int)]
        self.x11.XChangeKeyboardMapping.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                                    ctypes.POINTER(ctypes.c_ulong), ctypes.c_int]
        self.xtst.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_int,
                                               ctypes.c_ulong]

        self.display = self.x11.XOpenDisplay(None)
        if not self.display:
            raise OSError('no connection to the X server')
        self.group = -1        # active XKB group
        self.codes = list(codes)   # XKB layout code per group, from system settings
        self.group_keys = list(GROUP_KEYS_FALLBACK)   # system layout-switch combination
        self.lang = 'en'       # language of the active group
        self.by_char = {}      # (character, level) → keycode of the active group
        self.shared = {}       # characters shared by groups (digits and the like)
        self.group_maps = {}   # group → its map
        self.held = []         # held modifiers
        self.hold_timer = None
        self.checked = 0       # when the server state was last read
        self.caps = False      # Caps per the server state, not our own flag
        self.stamp = 0         # event timestamp, ms
        self.last = 0          # when the last event was sent
        self.blank = 0         # spare keycode for characters outside the layout
        self.per = 1           # keysyms_per_keycode of the server
        self.active()
        self.repeat_delay, self.repeat_interval = self.auto_repeat()

    def auto_repeat(self):
        delay, interval = ctypes.c_uint(), ctypes.c_uint()
        self.x11.XkbGetAutoRepeatRate.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                                  ctypes.POINTER(ctypes.c_uint),
                                                  ctypes.POINTER(ctypes.c_uint)]
        if self.x11.XkbGetAutoRepeatRate(self.display, XKB_CORE_KBD, ctypes.byref(delay),
                                          ctypes.byref(interval)):
            return delay.value, interval.value
        return 660, 40

    def xkb_state(self):
        state = ctypes.create_string_buffer(128)
        self.x11.XkbGetState(self.display, XKB_CORE_KBD, state)
        return state.raw[0], bool(state.raw[XKB_LOCKED_MODS] & LOCK_MASK)

    def group_now(self):
        return self.xkb_state()[0]

    def poll(self):
        before = (self.group, self.lang, self.caps)
        self.active()
        self.caps = self.xkb_state()[1]
        return before != (self.group, self.lang, self.caps)

    def keymap_of(self, group):
        if group in self.group_maps:
            return self.group_maps[group]
        keymap = Gdk.Keymap.get_for_display(Gdk.Display.get_default())
        low, high = ctypes.c_ubyte(), ctypes.c_ubyte()
        self.x11.XDisplayKeycodes(self.display, ctypes.byref(low), ctypes.byref(high))
        shared, own = {}, {}
        for keycode in range(low.value, high.value + 1):
            found, keys, keyvals = keymap.get_entries_for_keycode(keycode)
            for key, keyval in zip(list(keys or []), list(keyvals or [])):
                char = chr(self.x11.KeySymToUcs4(keyval)) if keyval else ''
                if not char.isprintable():
                    continue
                shared.setdefault((char, key.level), keycode)
                if key.group == group:
                    own[(char, key.level)] = keycode
        self.shared = shared
        self.group_maps[group] = own
        return own

    # A spare keycode without a single keysym — for typing characters outside the layout.
    def scratch(self):
        if self.blank:
            return self.blank
        low, high = ctypes.c_ubyte(), ctypes.c_ubyte()
        self.x11.XDisplayKeycodes(self.display, ctypes.byref(low), ctypes.byref(high))
        count = high.value - low.value + 1
        per = ctypes.c_int()
        syms = self.x11.XGetKeyboardMapping(self.display, low.value, count, ctypes.byref(per))
        if not syms:
            return 0
        self.per = per.value or 1
        for index in range(count):
            if not any(syms[index * self.per:(index + 1) * self.per]):
                self.blank = low.value + index
                break
        self.x11.XFree(syms)
        return self.blank

    def lang_of(self, group):
        code = self.codes[group] if group < len(self.codes) else ''
        return LANG_CODES.get(code, 'en')

    def active(self):
        group = self.group_now() % XKB_GROUPS
        if group != self.group:
            self.group = group
            self.by_char = self.keymap_of(group)
        self.lang = self.lang_of(group)
        return group, self.lang

    # Layout switch by repeating the system combination (XkbLockGroup is powerless under a DE).
    def switch_group(self):
        codes = [code for code in (self.keycode(name) for name in self.group_keys) if code]
        if not codes:
            return False
        for code in codes:
            self.event(code, True)
        for code in reversed(codes):
            self.event(code, False)
        self.x11.XFlush(self.display)
        return True

    def event(self, keycode, press):
        now = GLib.get_monotonic_time() // 1000
        self.stamp = 1 if now - self.last > 20 or self.stamp >= 9 else self.stamp + 1
        self.last = now
        self.xtst.XTestFakeKeyEvent(self.display, keycode, press, self.stamp)

    def keycode(self, keysym_name):
        return self.x11.XKeysymToKeycode(self.display, self.keysym(keysym_name))

    def keysym(self, keysym_name):
        return self.x11.XStringToKeysym(keysym_name.encode())

    def tap(self, keycode):
        self.event(keycode, True)
        self.event(keycode, False)
        self.x11.XFlush(self.display)

    def tap_keysym(self, keysym_name):
        keycode = self.keycode(keysym_name)
        if keycode:
            self.tap(keycode)

    def keycode_of(self, symbol, level):
        return self.by_char.get((symbol, level)) or self.shared.get((symbol, level)) or 0

    def type_key(self, base, shown):
        alpha = base.isalpha()
        symbol = base if alpha else shown
        level = 0 if alpha else (1 if self.shift_held() else 0)
        keycode = self.keycode_of(symbol, level)
        if keycode:
            self.tap(keycode)

    # A character outside the layout: a temporary keysym on a spare code, tap, restore.
    # Even map indices are level 1 of each XKB group, so the character does not depend
    # on the active layout. The pauses let clients update the map and read the press
    # before the restore.
    def type_text(self, text):
        keycode = self.scratch()
        if not keycode:
            return
        for symbol in text:
            code = ord(symbol)
            keysym = code if code < 0x100 else 0x01000000 + code
            values = [0] * self.per
            for index in range(0, self.per, 2):
                values[index] = keysym
            self.x11.XChangeKeyboardMapping(self.display, keycode, self.per,
                                            (ctypes.c_ulong * self.per)(*values), 1)
            self.x11.XSync(self.display, False)
            GLib.usleep(FN_MAP_US)
            self.xtst.XTestFakeKeyEvent(self.display, keycode, True, 0)
            self.xtst.XTestFakeKeyEvent(self.display, keycode, False, 0)
            self.x11.XSync(self.display, False)
            GLib.usleep(FN_TAP_US)
        self.x11.XChangeKeyboardMapping(self.display, keycode, self.per,
                                        (ctypes.c_ulong * self.per)(), 1)
        self.x11.XSync(self.display, False)

    def shift_held(self):
        return any(keysym_name.startswith('Shift') for keysym_name in self.held)

    def press_modifier(self, keysym_name):
        if keysym_name not in self.held:
            self.held.append(keysym_name)
            self.event(self.keycode(keysym_name), True)
            self.x11.XFlush(self.display)
            self.hold()

    def release_modifier(self, keysym_name):
        if keysym_name in self.held:
            self.held.remove(keysym_name)
            self.event(self.keycode(keysym_name), False)
            self.x11.XFlush(self.display)
            if not self.held:
                self.hold_stop()

    def release_modifiers(self):
        for keysym_name in reversed(self.held):
            self.event(self.keycode(keysym_name), False)
        self.held.clear()
        self.hold_stop()
        self.x11.XFlush(self.display)

    def hold(self):
        if self.hold_timer is None:
            self.hold_timer = GLib.timeout_add(MOD_HOLD_MS, self.hold_timeout)

    def hold_timeout(self):
        self.hold_timer = None
        self.release_modifiers()
        return False

    def hold_stop(self):
        if self.hold_timer is not None:
            GLib.source_remove(self.hold_timer)
            self.hold_timer = None


# ─── Grid state ─────────────────────────────────────────────────────────────
lang = 'en'
modifier_pressed = {name: False for name in modifiers}
capslock = False
fn_layer = False
fn_emoji = False
fn_shift = False
fn_TUI = False
scale_index = SCALE_START
repeat_timer = None
repeat_key = None

buttons = []
button_state = None
normal_sizes = {}
css_provider = None

xinput = None
window = None
grid = None
status_icon = None
minimize_on_start = '--minimize' in sys.argv

base_width = 0
base_height = 0
window_width = 0
window_height = 0
x_position = 0
y_position = 0


def shift_pressed():
    return modifier_pressed['Shift'] or modifier_pressed['Shift.']


def fn_table():
    if fn_TUI:
        return FN_LAYERS['TUI']
    return FN_LAYERS[('emoji' if fn_emoji else 'fn') + ('_shift' if fn_shift else '')]


def resolve(key):
    layout = layouts[lang]
    if shift_pressed():
        if key in layout['shift']:
            return layout['shift'][key]
        if key.isalpha():
            return key.lower() if capslock else key.upper()
    elif capslock and key.isalpha():
        return key.upper()
    return key


def key_label(row, col):
    key = layouts[lang]['grid'][row][col]
    if fn_layer and key not in FN_KEEP:
        return fn_table()[row][col] or ''
    if fn_layer and key in ('Shift', 'Shift.'):
        return 'More'
    if fn_layer and key == 'Space':
        return 'typography ⇄ emoji'
    if fn_layer and key == 'Enter\n\n  ↲':
        return 'TUI'
    return key if key in special_keys else resolve(key)


def send_char(key):
    shown = resolve(key)
    if shown:
        xinput.type_key(key, shown)


def sync_state():
    global lang, capslock
    old_lang = lang
    if xinput.poll():
        lang, capslock = xinput.lang, xinput.caps
        update_buttons()
        if lang != old_lang:
            schedule_sizes()


def on_keys_changed(keymap):
    codes, options = system_layouts()
    xinput.codes = list(codes)
    xinput.group_keys = group_combo(options)
    xinput.group_maps.clear()
    xinput.group = -1
    xinput.checked = 0
    sync_state()


def on_sync_timer():
    now = GLib.get_monotonic_time()
    if now - xinput.checked >= GROUP_CHECK_US:
        xinput.checked = now
        sync_state()
    return True


def update_buttons():
    global button_state
    state = (lang, tuple(modifier_pressed.items()), capslock, fn_layer, fn_emoji, fn_shift,
             fn_TUI, scale_index)
    if state == button_state:
        return
    button_state = state

    for widget, row, col in buttons:
        key = layouts[lang]['grid'][row][col]
        widget.set_label(key_label(row, col))
        cols, rows = special_keys.get(key, (None, 1, 1))[1:]
        if fn_layer and cols == 1 and rows == 1 and (row, col) in normal_sizes:
            widget.set_size_request(*normal_sizes[(row, col)])
        else:
            widget.set_size_request(window_width // COLS, window_height // ROWS)
        style = widget.get_style_context()
        if fn_layer and key in ('Shift', 'Shift.', 'Space'):
            style.add_class('control')
        else:
            style.remove_class('control')
        if is_pressed(key):
            style.add_class('pressed')
        else:
            style.remove_class('pressed')


def remember_sizes():
    global normal_sizes
    if fn_layer or not window.get_visible():
        return False
    normal_sizes = {}
    for widget, row, col in buttons:
        alloc = widget.get_allocation()
        if alloc.width > 1 and alloc.height > 1:
            # Request slightly less than the allocation: otherwise button padding inflates the columns in Fn.
            normal_sizes[(row, col)] = (max(1, alloc.width - 1), alloc.height)
    return False


def schedule_sizes():
    GLib.timeout_add(200, remember_sizes)


def is_pressed(key):
    if key in modifiers:
        return fn_shift if fn_layer else modifier_pressed[key]
    if key == 'Caps':
        return capslock
    if key == 'Fn':
        return fn_layer
    if key == '🌐':
        return not fn_layer and lang == 'ru'
    if key == 'Space':
        return fn_layer and fn_emoji
    return False


def switch_lang():
    xinput.switch_group()
    sync_state()


def system_layouts():
    try:
        output = subprocess.run(['setxkbmap', '-query'], capture_output=True, text=True,
                                timeout=1).stdout
    except (OSError, subprocess.SubprocessError):
        return ['us', 'ru'], ''
    layouts = re.search(r'layout:\s*(\S+)', output)
    options = re.search(r'options:\s*(\S*)', output)
    return (layouts.group(1).split(',') if layouts else ['us', 'ru'],
            options.group(1).strip() if options else '')


def group_combo(options):
    for option in options.split(','):
        if option.startswith('grp:') and option.endswith('_toggle'):
            combo = [GROUP_KEYS[token] for token in option[4:-7].split('_') if token in GROUP_KEYS]
            if combo:
                return combo
    return list(GROUP_KEYS_FALLBACK)


def set_font(size_pt):
    global css_provider
    screen = Gdk.Screen.get_default()
    if css_provider is not None:
        Gtk.StyleContext.remove_provider_for_screen(screen, css_provider)
    family = f'font-family: {FONT_FAMILY};' if FONT_FAMILY else ''
    weight = 'font-weight: bold;' if PRESSED_BOLD else ''
    css_style = (f'button {{ {family}font-size: {size_pt}pt; }}'
                 f'button.pressed {{ {weight} }}button.control {{ font-weight: bold; }}')
    css_provider = Gtk.CssProvider()
    css_provider.load_from_data(css_style.encode('utf-8'))
    Gtk.StyleContext.add_provider_for_screen(
        screen,
        css_provider,
        Gtk.STYLE_PROVIDER_PRIORITY_USER
    )


def apply_scale():
    global window_width, window_height, normal_sizes
    scale = SCALES[scale_index]
    old_height = window_height
    old_width = window_width
    window_width = int(base_width * scale)
    window_height = int(base_height * scale)
    if old_width and normal_sizes:
        ratio = window_width / old_width
        normal_sizes = {key: (max(1, round(w * ratio)), max(1, round(h * ratio)))
                        for key, (w, h) in normal_sizes.items()}

    for widget, row, col in buttons:
        widget.set_size_request(window_width // COLS, window_height // ROWS)

    set_font(int(FONT_SIZE * scale))
    x, y = window.get_position()
    window.resize(window_width, window_height)
    window.move(x, y + old_height - window_height)
    status_icon.set_tooltip_text(f'os-osk x{scale}')
    update_buttons()
    if not fn_layer:
        schedule_sizes()


def cycle_scale():
    global scale_index
    scale_index = (scale_index + 1) % len(SCALES)
    apply_scale()


def enter_fn():
    global fn_layer, fn_emoji, fn_shift, fn_TUI
    fn_layer, fn_emoji, fn_shift, fn_TUI = True, False, False, False
    for name in modifier_pressed:
        modifier_pressed[name] = False
    xinput.release_modifiers()


def leave_fn():
    global fn_layer, fn_emoji, fn_shift, fn_TUI
    fn_layer, fn_emoji, fn_shift, fn_TUI = False, False, False, False


def handle_fn_click(row, col, key):
    global fn_emoji, fn_shift, fn_TUI
    if key in ('Shift', 'Shift.'):
        if fn_TUI:
            return
        fn_shift = not fn_shift
    elif key == 'Space':
        fn_TUI = False
        fn_emoji = not fn_emoji
        fn_shift = False
    elif key == 'Enter\n\n  ↲':
        fn_TUI = not fn_TUI
    elif key == '▼':
        stop_repeat()
        xinput.release_modifiers()
        window.hide()
        status_icon.set_visible(True)
        return
    elif key == '⠿':
        return
    elif key == '⤢':
        cycle_scale()
        return
    else:
        symbol = fn_table()[row][col]
        if symbol:
            xinput.type_text(FN_ALIASES.get(symbol, symbol))
        leave_fn()
    update_buttons()


def handle_button_click(row, col):
    sync_state()
    key = layouts[lang]['grid'][row][col]

    if key == 'Fn':
        if fn_layer:
            leave_fn()
        else:
            enter_fn()
        update_buttons()
        return
    if fn_layer:
        handle_fn_click(row, col, key)
        return

    if key == '🌐':
        switch_lang()
        return
    if key == '▼':
        stop_repeat()
        xinput.release_modifiers()
        window.hide()
        status_icon.set_visible(True)
        return
    if key == '⠿':
        return
    if key == '⤢':
        cycle_scale()
        return
    if key == 'Caps':
        xinput.tap_keysym('Caps_Lock')
        sync_state()
        return
    if key in modifiers:
        modifier_pressed[key] = not modifier_pressed[key]
        if modifier_pressed[key]:
            xinput.press_modifier(special_keys[key][0])
        else:
            xinput.release_modifier(special_keys[key][0])
        update_buttons()
        return

    if key in special_keys:
        xinput.tap_keysym(special_keys[key][0])
    else:
        send_char(key)

    for name in modifier_pressed:
        modifier_pressed[name] = False
    xinput.release_modifiers()
    leave_fn()
    update_buttons()


def on_key_press(row, col, event):
    global repeat_timer, repeat_key
    if fn_layer or event.button != 1 or repeat_timer is not None or not xinput.repeat_interval:
        return
    repeat_key = (row, col)
    repeat_timer = GLib.timeout_add(xinput.repeat_delay, repeat_tick)


def repeat_tick():
    global repeat_timer
    handle_button_click(*repeat_key)
    repeat_timer = GLib.timeout_add(xinput.repeat_interval, repeat_tick)
    return False


def stop_repeat():
    global repeat_timer, repeat_key
    if repeat_timer is not None:
        try:
            GLib.source_remove(repeat_timer)
        except GLib.Error:
            pass
        repeat_timer, repeat_key = None, None


def on_move_button_press(widget, event):
    if event.button == 1:
        window.begin_move_drag(event.button, event.x_root, event.y_root, event.time)


def create_buttons():
    del buttons[:]
    grid_of = layouts[lang]['grid']
    for row in range(ROWS):
        for col in range(COLS):
            key = grid_of[row][col]
            if not key:
                continue
            button = Gtk.Button(label=key)
            button.set_size_request(window_width // COLS, window_height // ROWS)
            button.set_hexpand(True)
            button.set_vexpand(True)
            cols, rows = special_keys.get(key, (None, 1, 1))[1:]
            grid.attach(button, col, row, cols, rows)
            button.connect('clicked', lambda widget, r=row, c=col: handle_button_click(r, c))
            if key == '⠿':
                button.connect('button-press-event', on_move_button_press)
            elif key not in special_keys or key in REPEAT_KEYS:
                button.connect('button-press-event',
                               lambda widget, event, r=row, c=col: on_key_press(r, c, event))
                button.connect('button-release-event', lambda widget, event: stop_repeat())
            buttons.append((button, row, col))


def on_status_icon_click(icon):
    if window.get_visible():
        window.hide()
    else:
        window.move(x_position, y_position)
        window.show()
        schedule_sizes()


def on_status_icon_popup(icon, button, time):
    Gtk.main_quit()


def main():
    global window, grid, status_icon, buttons, button_state, xinput, lang
    global base_width, base_height, window_width, window_height, x_position, y_position

    codes, options = system_layouts()
    try:
        xinput = XTestInput(codes)
    except OSError as error:
        sys.exit(f'os-osk: {error}')
    xinput.group_keys = group_combo(options)
    lang = xinput.lang
    GLib.timeout_add(SYNC_MS, on_sync_timer)

    window = Gtk.Window(title='os-osk')
    monitor = Gdk.Display.get_primary_monitor(window.get_display())
    screen_geometry = monitor.get_geometry()
    screen_width = screen_geometry.width
    screen_height = screen_geometry.height
    base_width = int(screen_width * WINDOW_WIDTH_RATIO)
    base_height = int(screen_height * WINDOW_HEIGHT_RATIO)
    x_position = (screen_width - base_width) // WINDOW_X_DIVISOR
    y_position = (screen_height - base_height) - WINDOW_BOTTOM_GAP
    window_width = base_width
    window_height = base_height
    window.move(x_position, y_position)
    window.set_skip_taskbar_hint(True)
    window.set_keep_above(True)
    window.set_decorated(False)
    window.set_accept_focus(False)
    window.set_position(Gtk.WindowPosition.NONE)
    window.connect('destroy', Gtk.main_quit)

    grid = Gtk.Grid()
    grid.set_row_spacing(KEY_SPACING)
    grid.set_column_spacing(KEY_SPACING)
    grid.set_margin_start(GRID_MARGIN)
    grid.set_margin_end(GRID_MARGIN)
    grid.set_margin_top(GRID_MARGIN)
    grid.set_margin_bottom(GRID_MARGIN)

    status_icon = Gtk.StatusIcon.new_from_icon_name("keyboard")
    status_icon.set_tooltip_text(f'os-osk x{SCALES[scale_index]}')
    status_icon.connect("activate", on_status_icon_click)
    status_icon.connect("popup-menu", on_status_icon_popup)
    status_icon.set_visible(True)

    set_font(int(FONT_SIZE * SCALES[scale_index]))

    buttons = []
    button_state = None
    create_buttons()
    update_buttons()

    window.add(grid)
    window.show_all()
    schedule_sizes()

    Gdk.Keymap.get_for_display(window.get_display()).connect('keys-changed', on_keys_changed)

    if minimize_on_start:
        window.hide()

    Gtk.main()


if __name__ == '__main__':
    main()
