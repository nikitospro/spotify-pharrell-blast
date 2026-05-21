# Spotify Pharrell Blast

Tiny Linux desktop script that watches Spotify and turns the default audio output
up to 100% when selected Pharrell Williams songs start playing.

It currently triggers on:

- `Hug Me`
- `Fun, Fun, Fun`

When the song changes, Spotify pauses, or the script exits, it restores the
volume and mute state it found before the boost.

## How It Works

The script uses normal Linux desktop plumbing:

- `playerctl` reads Spotify's MPRIS metadata over the user D-Bus session.
- `wpctl` controls the default PipeWire/WirePlumber audio sink.
- Python runs the polling loop and restores your previous volume on exit.

It does not use the Spotify Web API, a browser extension, or your Spotify
account credentials.

## Requirements

- Linux desktop session with a working user D-Bus session
- Python 3.10 or newer
- Spotify desktop app exposing MPRIS metadata as `spotify`
- `playerctl`
- PipeWire + WirePlumber
- `wpctl`

On CachyOS or Arch-based systems:

```bash
sudo pacman -S playerctl wireplumber pipewire
```

On Fedora:

```bash
sudo dnf install playerctl wireplumber pipewire
```

On Debian or Ubuntu-based systems:

```bash
sudo apt install playerctl wireplumber pipewire
```

Package names can vary a little by distro/version, but the important commands
are:

```bash
playerctl --version
wpctl --version
```

## Will It Work On Other Linux Systems?

Yes, if that system has the same desktop interfaces:

- Spotify appears in `playerctl -l` as `spotify`
- `playerctl -p spotify metadata` returns title/artist/status
- `wpctl get-volume @DEFAULT_AUDIO_SINK@` can read the current output volume
- `wpctl set-volume @DEFAULT_AUDIO_SINK@ 1.0` can control the active headphones,
  speakers, or default output

It should work well on modern KDE, GNOME, and other desktop environments using
PipeWire/WirePlumber.

It probably will not work as-is on:

- PulseAudio-only systems without `wpctl`
- ALSA-only setups
- headless/server sessions without a user D-Bus desktop session
- Spotify builds that do not expose MPRIS metadata
- sandboxed Spotify installs where MPRIS access is blocked

If `playerctl -l` shows a different Spotify player name, the script would need a
small edit to the `playerctl -p spotify` command.

## Usage

Run it manually:

```bash
python3 spotify_hug_me_blast.py
```

Dry-run mode shows what it would do without changing volume:

```bash
python3 spotify_hug_me_blast.py --dry-run
```

Poll faster or slower:

```bash
python3 spotify_hug_me_blast.py --poll-seconds 0.5
```

Stop with `Ctrl+C`. The script will try to restore your previous default output
volume and mute state before exiting.

## Quick Checks

Check that Spotify is visible:

```bash
playerctl -l
```

Check Spotify metadata:

```bash
playerctl -p spotify metadata --format '{{status}} - {{artist}} - {{title}}'
```

Check your current default output volume:

```bash
wpctl get-volume @DEFAULT_AUDIO_SINK@
```

Run a syntax check:

```bash
python3 -m py_compile spotify_hug_me_blast.py
```

## Safety Notes

This script intentionally raises your default output to 100%. That can be loud.
Start with `--dry-run`, keep your hand near the volume keys, and use common
sense with headphones.

The script restores the saved volume when the target song stops matching, but it
cannot protect against every external volume change made by other apps while it
is running.

## Customizing Songs

Edit `TARGET_TITLES` in `spotify_hug_me_blast.py`:

```python
TARGET_TITLES = {
    "hug me",
    "fun, fun, fun",
}
```

Titles are matched case-insensitively after whitespace normalization. The artist
field must contain `pharrell`.
