"""DeskMate: a desk wellness companion that uses your webcam.

  python -m deskmate              start the live dashboard
  python -m deskmate --dry-run    same, but only log actions (no locking, no key presses)
  python -m deskmate stats        show the last 7 days
  python -m deskmate config       create/show the config file

Everything runs on your computer; no video is stored or sent anywhere.
"""

import argparse
import sys
import time

from rich.console import Console

from . import config as config_mod
from .core import Event, Stats


def run(args, cfg):
    from rich.live import Live

    from .hub import Hub
    from .platforms import get_platform
    from .tui import KeyReader, render
    from .vision import Vision

    console = Console()
    platform = get_platform(dry_run=args.dry_run)
    hub = Hub(cfg, platform)
    # Platform messages go to the dashboard's "Recent" list (printing would break the live screen).
    platform.log = lambda message: hub.events.appendleft(Event("deskmate", message, "info"))

    with console.status("Starting camera and loading models…"):
        vision = Vision(camera_index=cfg["camera"]["index"], log=console.print)
        try:
            vision.open()
        except RuntimeError as exc:
            console.print(f"[red]{exc}[/red]")
            return 1

    if args.exercise:
        hub.toggle_exercise(args.exercise)

    import cv2

    from .overlay import draw as draw_overlay
    show_preview = args.preview
    window = "DeskMate preview"

    target = 1.0 / max(1, cfg["camera"]["fps"])
    fps, camera_ok = 0.0, True
    try:
        with KeyReader() as keys, Live(render(hub, platform_name=platform.name), console=console,
                                       refresh_per_second=4, screen=True) as live:
            while True:
                start = time.monotonic()
                vision.pose_every = 1 if hub.needs_full_body_rate else 3
                obs, frame = vision.read()
                camera_ok = obs.camera_ok
                hub.update(obs)

                key = keys.get()
                if key == "q":
                    break
                elif key == "p":
                    hub.toggle_pause()
                elif key == "c":
                    hub.calibrate_posture()
                elif key == "x":
                    hub.toggle_exercise()
                elif key == "v":
                    show_preview = not show_preview
                    if not show_preview:
                        cv2.destroyWindow(window)
                        cv2.waitKey(1)

                if hub.bell:
                    hub.bell = False
                    console.bell()
                live.update(render(hub, fps, camera_ok, platform.name))

                if show_preview and frame is not None:
                    cv2.imshow(window, draw_overlay(frame, obs, hub))
                    cv2.waitKey(1)

                elapsed = time.monotonic() - start
                if elapsed < target:
                    time.sleep(target - elapsed)
                fps = 0.8 * fps + 0.2 * (1.0 / max(time.monotonic() - start, 1e-3))
    except KeyboardInterrupt:
        pass
    finally:
        hub.close()
        vision.close()
        cv2.destroyAllWindows()
    console.print("Stats saved. See them any time with: [bold]python -m deskmate stats[/bold]")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="deskmate", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", nargs="?", default="run", choices=["run", "stats", "config"])
    ap.add_argument("--dry-run", action="store_true", help="log actions instead of doing them")
    ap.add_argument("--preview", action="store_true", help="show the camera preview with tracking and posture guides (toggle with V)")
    ap.add_argument("--camera", type=int, help="camera index (default from config, usually 0)")
    ap.add_argument("--only", help="comma-separated features to run, e.g. posture,breaks,focus")
    ap.add_argument("--exercise", nargs="?", const="stretch",
                    help="start with an exercise: stretch (default), arm_raises, shoulder_shrugs, neck_tilts, squats")
    ap.add_argument("--config", default=str(config_mod.CONFIG_FILE), help="config file path")
    args = ap.parse_args(argv)

    cfg = config_mod.load(args.config)
    if args.camera is not None:
        cfg["camera"]["index"] = args.camera
    if args.only:
        wanted = {name.strip() for name in args.only.split(",")}
        unknown = wanted - set(cfg["features"])
        if unknown:
            ap.error(f"unknown feature(s): {', '.join(sorted(unknown))}. "
                     f"Choose from: {', '.join(cfg['features'])}")
        cfg["features"] = {name: name in wanted for name in cfg["features"]}

    console = Console()
    if args.command == "stats":
        from .tui import stats_table
        console.print(stats_table(Stats().history(7)))
        return 0
    if args.command == "config":
        path = config_mod.write_defaults(args.config)
        console.print(f"Config file: [bold]{path}[/bold]\nEdit it to change thresholds or switch features off.")
        return 0
    return run(args, cfg)


if __name__ == "__main__":
    sys.exit(main())
