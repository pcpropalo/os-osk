## os-osk

os-osk is a small on-screen keyboard for X11 that types into any window,
including terminals. It follows your desktop's keyboard layout — switching
the language here switches the whole system, and vice versa — and its Fn
layer adds symbols a layout cannot type: emoji, math and arrow symbols,
typographic quotes, TUI box-drawing characters. English, Russian, German,
French and Spanish layouts are built in, and the keyboard can be minimized
to the tray. Part of a collection of small single-file Linux utilities:
download and run, no installation required.

> Status **Alpha** (v26.12). Interfaces and CLI flags may change.

#### Demo
![screenshot](demo/os-osk.png)

#### Run
```shell
cd /tmp
curl -O https://raw.githubusercontent.com/pcpropalo/os-osk/main/os-osk.py
chmod +x os-osk.py
./os-osk.py
```
Runs under X11; in a Wayland session it works through XWayland.

#### Dependencies

Not all of them are in your distribution's base set; install the missing
ones separately:

Required:

- `python` with PyGObject (GTK 3)
- `libX11` and `libXtst`
- `xorg-setxkbmap`

Optional:

- a system tray (notification area or AppIndicator) — for the tray icon.
  Without one the keyboard stays on screen; `--minimize` then hides it
  with no way to bring it back.

#### Usage / Options

```
os-osk.py [--minimize]
  --minimize    start hidden in the tray
```

#### Desktop integration

To launch from the menu, save the text below as
`~/.local/share/applications/os-osk.desktop` and replace
**`/absolute/path/to/...`** with the real full path — `~` and relative
paths are not expanded in `Exec`. If the entry does not appear, log out
and back in.

```ini
[Desktop Entry]
Type=Application
Name=os-osk
Comment=Type into any X11 window with an on-screen keyboard
Exec=/absolute/path/to/os-osk.py
Icon=input-keyboard
Terminal=false
Categories=Utility;Accessibility;
```

#### Configuration

Window and key geometry, font size, scale steps, modifier timing and the
built-in layouts are set in the settings block at the top of the script;
edit values in place. There is no config file; new layouts go alongside
the built-in ones.

#### License
MIT — see [LICENSE](LICENSE).
