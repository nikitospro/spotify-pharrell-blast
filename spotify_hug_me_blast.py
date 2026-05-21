#!/usr/bin/env python3
"""Boost the default audio output while selected Pharrell Williams songs play."""

from __future__ import annotations

import argparse
import re
import signal
import subprocess
import sys
import time
from dataclasses import dataclass


TARGET_TITLES = {
    "hug me",
    "fun, fun, fun",
}
TARGET_ARTIST_FRAGMENT = "pharrell"
FIELD_SEPARATOR = "\x1f"
BOOST_VOLUME_PERCENT = 100
BOOST_VOLUME_LEVEL = 1.0
DEFAULT_AUDIO_SINK = "@DEFAULT_AUDIO_SINK@"


@dataclass(frozen=True)
class SpotifyMetadata:
    status: str
    artist: str
    title: str


@dataclass(frozen=True)
class OutputVolume:
    level: float
    muted: bool


class CommandError(RuntimeError):
    pass


class HugMeBlaster:
    def __init__(self, poll_seconds: float, dry_run: bool) -> None:
        self.poll_seconds = poll_seconds
        self.dry_run = dry_run
        self.saved_output_volume: OutputVolume | None = None
        self.restore_pending = False
        self.stop_requested = False

    def request_stop(self, _signum: int, _frame: object) -> None:
        self.stop_requested = True

    def run(self) -> int:
        self._log(
            "Watching Spotify for target Pharrell Williams songs. Press Ctrl+C to stop."
        )
        if self.dry_run:
            self._log("Dry-run mode is active; no volume changes will be made.")

        while not self.stop_requested:
            try:
                metadata = get_spotify_metadata()
                target_is_playing = is_target_track(metadata)

                if target_is_playing:
                    self._ensure_boosted()
                else:
                    self._restore_if_needed()
            except CommandError as exc:
                self._log(f"Waiting for Spotify/default output: {exc}")
                self._restore_if_needed()

            time.sleep(self.poll_seconds)

        self._restore_until_done()
        self._log("Stopped.")
        return 0

    def _ensure_boosted(self) -> None:
        output_volume = get_default_output_volume()

        if self.saved_output_volume is None:
            self.saved_output_volume = output_volume
            self._log(
                "Saved default output volume: "
                f"{format_volume(output_volume.level)}"
                f"{' muted' if output_volume.muted else ''}."
            )

        if output_volume.muted:
            self._set_default_output_mute(False)
            self._log("Unmuted default output.")

        if abs(output_volume.level - BOOST_VOLUME_LEVEL) > 0.005:
            self._set_default_output_volume(BOOST_VOLUME_LEVEL)
            self._log(f"Boosted default output to {BOOST_VOLUME_PERCENT}%.")

        self.restore_pending = True

    def _restore_if_needed(self) -> None:
        if not self.restore_pending or self.saved_output_volume is None:
            return

        try:
            self._set_default_output_volume(self.saved_output_volume.level)
            self._set_default_output_mute(self.saved_output_volume.muted)
        except CommandError as exc:
            self._log(f"Cannot restore default output volume yet: {exc}")
            return

        self._log(
            "Restored default output volume to "
            f"{format_volume(self.saved_output_volume.level)}"
            f"{' muted' if self.saved_output_volume.muted else ''}."
        )
        self.saved_output_volume = None
        self.restore_pending = False

    def _restore_until_done(self) -> None:
        if not self.restore_pending:
            return

        deadline = time.monotonic() + max(2.0, self.poll_seconds * 2)
        while self.restore_pending and time.monotonic() < deadline:
            self._restore_if_needed()
            if self.restore_pending:
                time.sleep(min(self.poll_seconds, 0.5))

        if self.restore_pending:
            self._log("Could not restore yet because the default output is unavailable.")

    def _set_default_output_volume(self, level: float) -> None:
        command = ["wpctl", "set-volume", DEFAULT_AUDIO_SINK, f"{level:.4f}"]
        if self.dry_run:
            self._log("Would run: " + " ".join(command))
            return

        run_command(command)

    def _set_default_output_mute(self, muted: bool) -> None:
        command = ["wpctl", "set-mute", DEFAULT_AUDIO_SINK, "1" if muted else "0"]
        if self.dry_run:
            self._log("Would run: " + " ".join(command))
            return

        run_command(command)

    def _log(self, message: str) -> None:
        print(message, flush=True)


def run_command(command: list[str]) -> str:
    try:
        completed = subprocess.run(
            command,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except FileNotFoundError as exc:
        raise CommandError(f"{command[0]!r} is not installed or is not on PATH") from exc

    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).strip()
        if not detail:
            detail = f"exit code {completed.returncode}"
        raise CommandError(detail)

    return completed.stdout


def get_spotify_metadata() -> SpotifyMetadata:
    output = run_command(
        [
            "playerctl",
            "-p",
            "spotify",
            "metadata",
            "--format",
            f"{{{{status}}}}{FIELD_SEPARATOR}{{{{artist}}}}{FIELD_SEPARATOR}{{{{title}}}}",
        ]
    ).strip()

    parts = output.split(FIELD_SEPARATOR)
    if len(parts) != 3:
        raise CommandError("unexpected playerctl metadata output")

    status, artist, title = parts
    return SpotifyMetadata(status=status, artist=artist, title=title)


def is_target_track(metadata: SpotifyMetadata) -> bool:
    return (
        normalize(metadata.status) == "playing"
        and normalize(metadata.title) in TARGET_TITLES
        and TARGET_ARTIST_FRAGMENT in normalize(metadata.artist)
    )


def normalize(value: str) -> str:
    normalized = value.casefold().strip()
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized


def get_default_output_volume() -> OutputVolume:
    output = run_command(["wpctl", "get-volume", DEFAULT_AUDIO_SINK]).strip()
    match = re.search(r"Volume:\s*([0-9]+(?:\.[0-9]+)?)", output)
    if match is None:
        raise CommandError(f"could not parse default output volume from: {output}")
    return OutputVolume(
        level=float(match.group(1)),
        muted="[MUTED]" in output,
    )


def format_volume(level: float) -> str:
    return f"{round(level * 100)}%"


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Boost the default audio output to 100% while selected "
            "Pharrell Williams songs are playing in Spotify."
        )
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print intended volume changes without running wpctl commands",
    )
    parser.add_argument(
        "--poll-seconds",
        type=float,
        default=1.0,
        help="seconds between Spotify checks, default: 1.0",
    )
    args = parser.parse_args(argv)

    if args.poll_seconds <= 0:
        parser.error("--poll-seconds must be greater than 0")

    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    blaster = HugMeBlaster(
        poll_seconds=args.poll_seconds,
        dry_run=args.dry_run,
    )
    signal.signal(signal.SIGINT, blaster.request_stop)
    signal.signal(signal.SIGTERM, blaster.request_stop)
    return blaster.run()


if __name__ == "__main__":
    raise SystemExit(main())
