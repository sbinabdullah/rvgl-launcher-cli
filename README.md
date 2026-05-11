# RVGL Launcher CLI

CLI launcher and package manager for [RVGL](https://rvgl.org) (Re-Volt GL) — no GUI dependencies required.

## Requirements

- Python 3.8+
- [7-Zip](https://www.7-zip.org/) (`p7zip-full` on Debian/Ubuntu)
- Runtime libraries for RVGL:
  ```bash
  sudo apt install libsdl2-2.0-0 libsdl2-image-2.0-0 libopenal1 libenet7 libunistring2 \
      libjpeg8 libpng16-16 libtiff5 libwebp6 libvorbisfile3 libflac8 libmpg123-0 libfluidsynth1
  ```

## Install

```bash
# Create and activate a virtual environment
uv venv
uv sync
# Or with pip:
# python3 -m venv .venv && source .venv/bin/activate && pip install -e .

# Install 7-Zip
sudo apt install p7zip-full
```

## Usage

```bash
# Run directly
./rvgl_launcher_cli.py --help

# Or via the entry point (after pip install -e .)
rvgl-launcher-cli --help
```

### Commands

| Command | Description |
|---|---|
| `status` | Show installation and recipe status |
| `install [recipe]` | Install game with a recipe (original, online, basic) |
| `launch [recipe]` | Launch the game |
| `join <ip>` | Join a multiplayer lobby |
| `list-recipes` | List available recipes |
| `list-packages` | List available packages |
| `list-events` | List upcoming online events |
| `list-repos` | List configured repositories |
| `add-repo <url>` | Add a custom repository |
| `remove-repo <url>` | Remove a custom repository |
| `update` | Check for launcher updates |
| `update-packs [recipe]` | Update installed packages |
| `install-local <path>` | Install local .zip/.7z content |
| `show-config` / `set-config` | View/set configuration |

### Quick Start

```bash
# Install the game (original recipe with soundtrack)
./rvgl_launcher_cli.py install original

# Launch the game
./rvgl_launcher_cli.py launch

# Join a multiplayer session
./rvgl_launcher_cli.py join 1.2.3.4

# Install the online recipe (community content)
./rvgl_launcher_cli.py install online
```

## Project Structure

```
├── rvgl_launcher_cli.py    # CLI entry point
├── rv_launcher/            # Launcher engine (config, packages, recipes, events, etc.)
├── appdirs.py              # Cross-platform data/config directory resolution
├── repos/packages.json     # Bundled package metadata cache
└── pyproject.toml          # Project metadata and dependencies
```
