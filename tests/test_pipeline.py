import csv
import io
import json
import math
import os
from pathlib import Path
import subprocess
from statistics import median
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from motionmuscle.capture import Recorder, capture
from motionmuscle.dsp import median_frequency, process, summarize
from motionmuscle.live import LiveWaveform
from motionmuscle.protocol import RATE_HZ, STEP_US, Sample, StreamDecoder, encode_block
from motionmuscle.sessions import demo_events, read_events, read_samples, write_demo


class ProtocolTest(unittest.TestCase):
    def test_rollover_and_loss(self):
        decoder = StreamDecoder()
        start = (1 << 32) - 200
        first = encode_block(1, 0, (1 << 32) - 2, [start, start + 500], [0, 4095])
        self.assertEqual(decoder.feed(first)[1].timestamp_us, start + 500)
        block = encode_block(1, 0, (1 << 32) + 3, [start + 2500], [6])
        self.assertEqual(decoder.feed(block)[0].sample_index, (1 << 32) + 3)
        self.assertEqual(decoder.missing_samples, 3)
        with self.assertRaises(ValueError):
            decoder.feed(block)
        self.assertEqual(decoder.packets, 2)

    def test_capture_quarantines_bad_packets(self):
        file = io.StringIO()
        recorder = Recorder(file)
        for packet in (b"invalid", encode_block(1, 1, 10, [50, 550], [120, 123]),
                       encode_block(2, 1, 12, [1050], [125]),
                       encode_block(1, 1, 14, [2050], [130])):
            recorder.write(packet)
        self.assertEqual(recorder.invalid, 2)
        self.assertEqual(recorder.decoder.missing_samples, 2)
        self.assertEqual(recorder.samples, 3)
        self.assertEqual(list(csv.DictReader(io.StringIO(file.getvalue())))[-1]["adc_code"], "130")

    @unittest.skipUnless(os.environ.get("MM_FRAME_FIXTURE"), "Set MM_FRAME_FIXTURE to the compiled C++ fixture")
    def test_cpp_fixture_matches_python(self):
        encoded = subprocess.check_output(os.environ["MM_FRAME_FIXTURE"])
        expected = encode_block(1, 0, 41, [0xffffff00, 0x1000000f4], [1792, 2304])
        self.assertEqual(encoded, expected)
        self.assertEqual(StreamDecoder().feed(encoded)[1].timestamp_us, 0x1000000f4)


class CaptureTest(unittest.IsolatedAsyncioTestCase):
    async def test_capture_pipeline_with_simulated_ble_client(self):
        class Scanner:
            @staticmethod
            async def find_device_by_filter(match, timeout):
                device = object()
                from motionmuscle.protocol import SERVICE_UUID
                ad = SimpleNamespace(service_uuids=[SERVICE_UUID])
                return device if match(device, ad) else None

        class Client:
            is_connected = True

            def __init__(self, device, disconnected_callback):
                self.disconnect = disconnected_callback

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                self.disconnect(self)

            async def start_notify(self, characteristic, callback):
                callback(characteristic, encode_block(1, 0, 0, [0, 500], [1900, 2200]))

            async def stop_notify(self, characteristic):
                pass

        waveform = LiveWaveform()
        bleak = SimpleNamespace(BleakClient=Client, BleakScanner=Scanner)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.csv"
            with patch.dict("sys.modules", {"bleak": bleak}):
                info = await capture(path, 0.01, waveform=waveform)
            self.assertEqual([row.adc_code for row in read_samples(path)], [1900, 2200])
            manifest = json.loads(path.with_suffix(".capture.json").read_text())
            self.assertEqual(manifest["stop_reason"], "duration_elapsed")
        self.assertEqual(info["source"], "device_synthetic")
        self.assertEqual(json.loads(waveform.response())["samples"], [[0, 1900], [500, 2200]])


class SignalTest(unittest.TestCase):
    def test_synthetic_faults_and_quality_gated_event(self):
        with tempfile.TemporaryDirectory() as directory:
            raw, events = write_demo("curl", Path(directory), faults=True)
            result = process(read_samples(raw), notch_hz=50)
            rows = summarize(result, read_events(events))
        self.assertGreaterEqual(result.quality["missing_samples_within_capture"], 128)
        self.assertEqual(result.quality["rail_samples"], 400)
        self.assertGreater(result.quality["possible_motion_samples"], 0)
        self.assertTrue(any(row["kind"] == "rep" and row["median_rms_adc"] is None for row in rows))
        self.assertEqual(rows[1]["percent_reference"], 100)
        self.assertGreater(rows[2]["median_rms_adc"], rows[0]["median_rms_adc"] * 5)

    def test_grip_frequency_recovers_order_and_range(self):
        with tempfile.TemporaryDirectory() as directory:
            raw, _ = write_demo("grip", Path(directory))
            rows = summarize(process(read_samples(raw)), demo_events("grip"), spectrum=True)
        holds = [row["median_frequency_hz"] for row in rows if row["kind"] == "hold"]
        self.assertEqual(len(holds), 6)
        self.assertTrue(all(a > b for a, b in zip(holds, holds[1:])))
        self.assertLess(abs(holds[0] - 119), 3)
        self.assertLess(abs(holds[-1] - 89), 3)

    def test_notch_at_requested_mains_frequency(self):
        rows = [Sample(i, i * STEP_US, 1,
                       round(2048 + 100 * math.sin(2 * math.pi * 50 * i / RATE_HZ)))
                for i in range(2 * RATE_HZ)]
        plain = median(v for v in process(rows).rms[-1000:] if v is not None)
        notched = median(v for v in process(rows, 50).rms[-1000:] if v is not None)
        self.assertGreater(plain, 60)
        self.assertLess(notched, plain / 10)
        self.assertIsNone(median_frequency([None] * 2048))

    def test_jitter_and_missing_interval_reset_filter(self):
        rows = [Sample(i, i * STEP_US + (170 if i == 400 else 0), 1, 2000 + i % 10)
                for i in range(1000) if i != 800]
        data = process(rows)
        self.assertEqual(data.quality["timing_irregular_intervals"], 2)
        self.assertEqual(data.quality["missing_samples_within_capture"], 1)
        self.assertEqual(data.flags[400], "warmup")
        self.assertEqual(data.flags[800], "warmup")


if __name__ == "__main__":
    unittest.main()
