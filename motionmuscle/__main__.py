import argparse
import asyncio
import csv
from contextlib import nullcontext
import json
from pathlib import Path

from .capture import capture
from .dsp import process, summarize
from .live import LiveWaveform, serve_live
from .report import write_html
from .sessions import read_events, read_samples, write_demo


def main():
    parser = argparse.ArgumentParser(prog="motionmuscle")
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("simulate", help="Generate deterministic test data")
    demo.add_argument("scenario", choices=("curl", "grip"))
    demo.add_argument("directory", type=Path)
    demo.add_argument("--faults", action="store_true")
    wireless = commands.add_parser("capture", help="Capture a bench node over BLE")
    wireless.add_argument("csv", type=Path)
    wireless.add_argument("--seconds", type=float, default=30)
    wireless.add_argument("--address", help="Select an advertising BLE address or macOS UUID")
    wireless.add_argument("--live", type=int, metavar="PORT", help="Serve a loopback waveform preview")
    analysis = commands.add_parser("analyze", help="Export quality, event metrics and optionally HTML")
    analysis.add_argument("csv", type=Path)
    analysis.add_argument("directory", type=Path)
    analysis.add_argument("--events", type=Path)
    analysis.add_argument("--source", choices=("software_synthetic", "device_synthetic", "bench_adc", "unlabeled"))
    analysis.add_argument("--notch", type=int, choices=(50, 60))
    analysis.add_argument("--spectrum", action="store_true", help="Exploratory frequencies for steady grip holds")
    analysis.add_argument("--html", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "simulate":
            for path in write_demo(args.scenario, args.directory, args.faults):
                print(path)
            return
        if args.command == "capture":
            if not 0 < args.seconds <= 3600:
                raise ValueError("Capture duration must be between 0 and 3600 seconds")
            if args.live is not None and not 0 <= args.live <= 65535:
                raise ValueError("Preview port must be 0–65535")
            waveform = LiveWaveform() if args.live is not None else None
            preview = serve_live(waveform, args.live) if waveform is not None else nullcontext()
            with preview:
                print(json.dumps(asyncio.run(capture(args.csv, args.seconds, args.address, waveform)), indent=2))
            return

        events = read_events(args.events) if args.events else []
        source = args.source
        metadata = args.csv.with_suffix(".capture.json")
        if source is None and metadata.is_file():
            source = json.loads(metadata.read_text(encoding="utf-8")).get("source")
        samples = read_samples(args.csv)
        data = process(samples, args.notch)
        rows = summarize(data, events, args.spectrum)
        args.directory.mkdir(parents=True, exist_ok=True)
        names = ["summary.json", "windows.csv", "events.csv"]
        if args.html:
            names.append("session.html")
        if any((args.directory / name).exists() for name in names):
            raise FileExistsError("Analysis output exists; choose a new output directory")
        with (args.directory / "summary.json").open("x", encoding="utf-8") as out:
            json.dump({"source": source or "unlabeled", "notch_hz": args.notch,
                       "quality": data.quality, "events": rows}, out, ensure_ascii=False, indent=2)
        with (args.directory / "windows.csv").open("x", newline="", encoding="utf-8") as out:
            writer = csv.writer(out)
            writer.writerow(("time_s", "rms_adc", "quality"))
            writer.writerows((round(t, 6), v, q) for t, v, q in zip(data.times, data.rms, data.flags))
        with (args.directory / "events.csv").open("x", newline="", encoding="utf-8") as out:
            keys = ("start_s", "end_s", "kind", "label", "valid_fraction", "median_rms_adc",
                    "percent_reference", "median_frequency_hz")
            writer = csv.DictWriter(out, fieldnames=keys)
            writer.writeheader()
            writer.writerows(rows)
        if args.html:
            write_html(args.directory / "session.html", source or "unlabeled", data, samples, rows)
        print(json.dumps(data.quality, indent=2))
    except (ValueError, OSError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
