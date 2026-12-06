"""CSV session I/O and deterministic synthetic scenarios."""

import csv
from dataclasses import dataclass
from math import pi, sin
import json
from pathlib import Path
import random

from .protocol import ADC_MAX, FIELDS, MAX_SAMPLES, RATE_HZ, STEP_US, Sample, StreamDecoder, encode_block


@dataclass(frozen=True)
class Event:
    start_s: float
    end_s: float
    kind: str
    label: str


def read_samples(path):
    rows = []
    with Path(path).open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != list(FIELDS):
            raise ValueError("Unexpected recording CSV columns")
        for line, row in enumerate(reader, start=2):
            try:
                sample = Sample(*(int(row[field]) for field in FIELDS))
            except (ValueError, TypeError) as error:
                raise ValueError(f"Invalid sample in CSV line {line}") from error
            if (sample.sample_index < 0 or sample.timestamp_us < 0 or
                    not 0 <= sample.adc_code <= ADC_MAX or not 1 <= sample.node_id <= 255):
                raise ValueError(f"Sample outside protocol limits in CSV line {line}")
            if rows and (sample.sample_index <= rows[-1].sample_index or
                         sample.timestamp_us <= rows[-1].timestamp_us or sample.node_id != rows[-1].node_id):
                raise ValueError(f"Non-monotonic or mixed-node CSV at line {line}")
            rows.append(sample)
    if not rows:
        raise ValueError("Empty recording")
    return rows


def read_events(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != ["start_s", "end_s", "kind", "label"]:
            raise ValueError("Unexpected event CSV columns")
        events = [Event(float(row["start_s"]), float(row["end_s"]), row["kind"], row["label"])
                  for row in reader]
    kinds = {"rest", "reference", "rep", "set", "hold"}
    for event in events:
        if (not 0 <= event.start_s < event.end_s < float("inf") or
                event.kind not in kinds or not event.label):
            raise ValueError("Invalid event bounds, kind or label")
    if sum(event.kind == "reference" for event in events) > 1:
        raise ValueError("At most one reference event per session")
    return events


def demo_events(scenario):
    events = [Event(1, 3, "rest", "静息"), Event(4, 7, "reference", "同次参考动作")]
    if scenario == "curl":
        for group, start in enumerate((9, 24), 1):
            events.append(Event(start, start + 10, "set", f"第 {group} 组"))
            for rep in range(5):
                t = start + 2 * rep
                events.append(Event(t + 0.15, t + 1.6, "rep", f"第 {group} 组第 {rep + 1} 次"))
    elif scenario == "grip":
        for number in range(6):
            t = 9 + 8 * number
            events += [Event(t, t + 4, "hold", f"抓握 {number + 1}"),
                       Event(t + 4, t + 8, "rest", f"休息 {number + 1}")]
    else:
        raise ValueError("Unknown scenario")
    return events


def demo_blocks(scenario, faults=False):
    events = [event for event in demo_events(scenario) if event.kind in {"reference", "rep", "hold"}]
    rng = random.Random(42)
    duration = 59 if scenario == "grip" else 36
    for start in range(0, duration * RATE_HZ, MAX_SAMPLES):
        if faults and 13 * RATE_HZ <= start < 13 * RATE_HZ + 160:
            continue
        codes, times = [], []
        for index in range(start, min(start + MAX_SAMPLES, duration * RATE_HZ)):
            t = index / RATE_HZ
            event = next((item for item in events if item.start_s <= t < item.end_s), None)
            amplitude = 3
            carrier = 120
            if event:
                amplitude = 95 if event.kind == "reference" else 135
                if event.kind == "rep":
                    fraction = (t - event.start_s) / (event.end_s - event.start_s)
                    amplitude *= 0.3 + 0.7 * sin(pi * fraction)
                if event.kind == "hold":
                    carrier = 125 - 6 * int(event.label[-1])
            raw = 2048 + amplitude * (0.75 * sin(2 * pi * carrier * t)
                                     + 0.25 * sin(2 * pi * (carrier + 47) * t))
            raw += 4 * sin(2 * pi * 50 * t) + rng.gauss(0, 2)
            if faults and 16 <= t < 16.2:
                raw = ADC_MAX
            if faults and 21 <= t < 21.5:
                raw += 220 * sin(2 * pi * 7 * t)
            codes.append(round(raw))
            times.append(index * STEP_US)
        yield encode_block(1, 2, start, times, codes)


def write_demo(scenario, directory, faults=False):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "raw.csv"
    event_path = directory / "events.csv"
    metadata = path.with_suffix(".capture.json")
    if any(item.exists() for item in (path, event_path, metadata)):
        raise FileExistsError("Simulation output exists; choose a new directory")
    with path.open("x", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(FIELDS)
        decoder = StreamDecoder()
        for block in demo_blocks(scenario, faults):
            writer.writerows((row.sample_index, row.timestamp_us, row.node_id, row.adc_code)
                             for row in decoder.feed(block))
    with event_path.open("x", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("start_s", "end_s", "kind", "label"))
        writer.writerows((event.start_s, event.end_s, event.kind, event.label)
                         for event in demo_events(scenario))
    with metadata.open("x", encoding="utf-8") as file:
        json.dump({"source": "software_synthetic", "scenario": scenario,
                   "faults_injected": faults, "nominal_rate_hz": RATE_HZ}, file, indent=2)
    return path, event_path
