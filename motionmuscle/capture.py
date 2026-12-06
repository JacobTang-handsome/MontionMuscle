"""Optional BLE receiver. Device time and sample indices remain authoritative."""

import asyncio
import csv
import json
from pathlib import Path

from .protocol import FIELDS, RATE_HZ, SERVICE_UUID, SOURCES, STREAM_UUID, StreamDecoder


class Recorder:
    def __init__(self, file, waveform=None):
        self.decoder = StreamDecoder()
        self.writer = csv.writer(file)
        self.writer.writerow(FIELDS)
        self.waveform = waveform
        self.invalid = 0
        self.samples = 0

    def write(self, packet):
        try:
            rows = self.decoder.feed(bytes(packet))
        except ValueError:
            self.invalid += 1
            return
        self.writer.writerows((row.sample_index, row.timestamp_us, row.node_id, row.adc_code)
                             for row in rows)
        self.samples += len(rows)
        if self.waveform is not None:
            self.waveform.extend(rows, SOURCES[self.decoder.source])


async def capture(output, seconds, address=None, waveform=None):
    try:
        from bleak import BleakClient, BleakScanner
    except ImportError as error:
        raise RuntimeError("Install the optional BLE dependency with python -m pip install bleak") from error

    output = Path(output)
    metadata = output.with_suffix(".capture.json")
    if output.exists() or metadata.exists():
        raise FileExistsError("Choose a new capture output path")
    if address:
        device = await BleakScanner.find_device_by_address(address, timeout=10)
    else:
        device = await BleakScanner.find_device_by_filter(
            lambda _, advertisement: SERVICE_UUID in advertisement.service_uuids, timeout=10)
    if device is None:
        raise RuntimeError("No MotionMuscle advertising device found")
    disconnected = asyncio.Event()
    loop = asyncio.get_running_loop()
    with output.open("x", newline="", encoding="utf-8") as file:
        recorder = Recorder(file, waveform)
        stop_reason = "receiver_error"
        try:
            async with BleakClient(device, disconnected_callback=lambda _:
                                   loop.call_soon_threadsafe(disconnected.set)) as client:
                await client.start_notify(STREAM_UUID, lambda _, packet: recorder.write(packet))
                deadline = loop.time() + seconds
                while loop.time() < deadline:
                    try:
                        await asyncio.wait_for(disconnected.wait(), timeout=max(0, min(1, deadline - loop.time())))
                    except asyncio.TimeoutError:
                        file.flush()
                        continue
                    stop_reason = "disconnected"
                    break
                else:
                    stop_reason = "duration_elapsed"
                if client.is_connected:
                    await client.stop_notify(STREAM_UUID)
        finally:
            info = {"source": SOURCES.get(recorder.decoder.source), "node_id": recorder.decoder.node,
                    "nominal_rate_hz": RATE_HZ, "samples": recorder.samples,
                    "valid_packets": recorder.decoder.packets, "invalid_packets": recorder.invalid,
                    "missing_samples_within_capture": recorder.decoder.missing_samples,
                    "requested_duration_s": seconds, "stop_reason": stop_reason}
            with metadata.open("x", encoding="utf-8") as manifest:
                json.dump(info, manifest, indent=2)
        if disconnected.is_set() and stop_reason == "disconnected":
            raise RuntimeError("BLE disconnected; partial CSV and metadata preserved")
        if not recorder.samples:
            raise RuntimeError("No valid blocks received; check board mode, characteristic and ATT MTU")
    return info
