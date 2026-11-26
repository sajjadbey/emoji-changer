# Emoji Switcher (`emoji-changer.py`)

A terminal user interface (TUI) for switching and managing user-level emoji fonts on Linux via `fontconfig`, written in Python using only the standard library.

## Features

- **Built-in Emoji Font Catalog**: Download and configure popular color emoji fonts on demand, or automatically reuse matching distro-installed fonts when already present:
  - **Twemoji** — Flat Twitter-style artwork (`COLRv0`)
  - **Google Noto** — Google color emoji (`COLRv1`)
  - **OpenMoji** — Outlined colorful artwork (`COLRv0`)
- **Use Existing System/User Fonts**: Scan installed fonts with `fc-list` and select any installed family matching `emoji`, `twemoji`, `openmoji`, or `blobmoji`.
- **Normal & Strict Override Modes**:
  - **Normal mode**: Sets the chosen font as the strong-binding preference for the `emoji` family while keeping fallback fonts intact.
  - **Strict mode**: Also rejects `Noto Color Emoji` via `<selectfont><rejectfont>` and rewrites `Noto Color Emoji` pattern requests to the chosen font (recommended for KDE Plasma, where apps explicitly request `Noto Color Emoji`; presented first automatically when `XDG_CURRENT_DESKTOP` indicates KDE/Plasma).
- **Safe Atomic Updates & Automatic Rollback**: Writes configuration and font files atomically (`fsync` + `os.replace`), runs `fc-cache -f`, and verifies the active `fc-match` result—automatically rolling back changes if verification fails.
- **Legacy Rule Migration & Restore**: Detects earlier manual rules (`75-twemoji.conf`, `99-emoji.conf`, `99-disable-noto-emoji.conf`), offers to back them up before applying, and provides a one-step **Restore** option to revert to the previous state.
- **Zero Python Dependencies**: Uses only the Python standard library (`curses`, `urllib.request`, `xml.etree.ElementTree`, etc.).

## Requirements

- **OS**: Linux (must be run as a normal user, **not** with `sudo`/root)
- **Python**: Python 3.9+
- **System tools**: `fontconfig` CLI utilities in `PATH`:
  - `fc-list`
  - `fc-match`
  - `fc-cache`
  - `fc-scan`
- **Terminal**: Must be run inside an interactive terminal (TTY)

## Usage

### Run Without Cloning (`curl`)

Run directly in `bash` or `zsh` using process substitution (so `stdin` stays attached to your interactive terminal):

```bash
python3 <(curl -fsSL https://raw.githubusercontent.com/sajjadbey/emoji-changer/refs/heads/main/emoji-changer.py)
```

> **Note:** Do not pipe `curl ... | python3`—the script checks that both `stdin` and `stdout` are an interactive TTY and will exit if `stdin` is piped.

Or download the script first (works in any shell and lets you inspect it before running):

```bash
curl -fsSLO https://raw.githubusercontent.com/sajjadbey/emoji-changer/refs/heads/main/emoji-changer.py
python3 emoji-changer.py
```

### Run From a Local Clone

Make the script executable (if it is not already) and run it directly:

```bash
chmod +x emoji-changer.py
./emoji-changer.py
```

Or run with Python:

```bash
python3 emoji-changer.py
```

### Keyboard Controls

| Key | Action |
| --- | --- |
| `↑` / `k` | Move selection up |
| `↓` / `j` | Move selection down |
| `Enter` | Confirm / select |
| `Esc` / `q` | Go back / exit |

> **Note:** After applying or restoring a font configuration, restart running applications or log out and back in for the new emoji font to take effect. On KDE Plasma, restarting `plasma-plasmashell.service` can also apply the change.

## Files & Directories

All changes are scoped to the current user (respecting `XDG_CONFIG_HOME` and `XDG_DATA_HOME`):

- **Managed fontconfig rule**: `~/.config/fontconfig/conf.d/99-z-emoji-switcher.conf`
- **Downloaded fonts**: `~/.local/share/fonts/emoji-switcher/`
- **Legacy rule backups**: `~/.config/fontconfig/conf.d/.emoji-switcher-backups/`

Choosing **Restore previous configuration** removes `99-z-emoji-switcher.conf` and moves any backed-up legacy rules back to `conf.d` (failing safely without overwriting if a conflicting file already exists). Downloaded fonts in `~/.local/share/fonts/emoji-switcher/` are retained.

## Download Validation

When fetching a font from the built-in catalog, `emoji-changer.py`:
1. Enforces a 30-second network timeout and a 100 MiB size limit.
2. Verifies OpenType/TrueType header magic bytes (`\x00\x01\x00\x00`, `OTTO`, or `ttcf`).
3. Extracts the exact font family name using `fc-scan` before writing the file atomically.
