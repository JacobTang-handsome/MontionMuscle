"""Offline amplitude and quality features in ADC codes, with explicit time gaps."""

from bisect import bisect_left
from collections import deque
from dataclasses import dataclass
from math import cos, pi, sin, sqrt
from statistics import median

from .protocol import ADC_MAX, RATE_HZ, STEP_US

JITTER_LIMIT_US = 100
WINDOW = RATE_HZ // 20                      # 50 ms
WARMUP = int(RATE_HZ * 0.15)
QUALITY_COVERAGE = 0.9


class Biquad:
    def __init__(self, kind, cutoff, q=1 / sqrt(2)):
        w = 2 * pi * cutoff / RATE_HZ
        c = cos(w)
        alpha = sin(w) / (2 * q)
        if kind == "high":
            b = ((1 + c) / 2, -(1 + c), (1 + c) / 2)
        elif kind == "low":
            b = ((1 - c) / 2, 1 - c, (1 - c) / 2)
        elif kind == "notch":
            b = (1, -2 * c, 1)
        else:
            raise ValueError("Unknown filter type")
        self.b0, self.b1, self.b2 = (coefficient / (1 + alpha) for coefficient in b)
        self.a1, self.a2 = -2 * c / (1 + alpha), (1 - alpha) / (1 + alpha)
        self.z1 = self.z2 = 0

    def step(self, value):
        result = value * self.b0 + self.z1
        self.z1 = value * self.b1 - result * self.a1 + self.z2
        self.z2 = value * self.b2 - result * self.a2
        return result


class RollingEnergy:
    def __init__(self):
        self.values = deque()
        self.total = 0.0

    def step(self, value):
        square = value * value
        self.values.append(square)
        self.total += square
        if len(self.values) > WINDOW:
            self.total -= self.values.popleft()
        return sqrt(max(0, self.total) / len(self.values))


@dataclass
class Processed:
    times: list
    filtered: list
    rms: list
    flags: list
    quality: dict


def process(samples, notch_hz=None):
    if notch_hz not in (None, 50, 60):
        raise ValueError("Notch must be 50 or 60 Hz")
    origin = samples[0].timestamp_us
    flat = set()
    run = 0
    for i in range(1, len(samples) + 1):
        if (i == len(samples) or samples[i].adc_code != samples[run].adc_code or
                samples[i].sample_index != samples[i - 1].sample_index + 1):
            if i - run >= RATE_HZ // 50:
                flat.update(range(run, i))
            run = i

    filtered, rms, times, flags = [], [], [], []
    dropped = irregular = rail = artifact = 0
    clean_run = 0
    for i, sample in enumerate(samples):
        index_gap = samples[i].sample_index - samples[i - 1].sample_index if i else 1
        tick_delta = sample.timestamp_us - samples[i - 1].timestamp_us if i else STEP_US
        timing_bad = abs(tick_delta - STEP_US * index_gap) > JITTER_LIMIT_US
        dropped += index_gap - 1
        irregular += timing_bad
        clipped = sample.adc_code <= 2 or sample.adc_code >= ADC_MAX - 2
        rail += clipped
        if clipped or i in flat:
            times.append((sample.timestamp_us - origin) / 1e6)
            filtered.append(None)
            rms.append(None)
            flags.append("rail" if clipped else "flatline")
            clean_run = 0
            continue
        if not clean_run or index_gap != 1 or timing_bad:
            chain = [Biquad("high", 20), Biquad("low", 400)]
            if notch_hz:
                chain.append(Biquad("notch", notch_hz, q=30))
            slow_chain = [Biquad("high", 4), Biquad("low", 15), Biquad("low", 15)]
            energy, slow_energy = RollingEnergy(), RollingEnergy()
            bias = sample.adc_code
            clean_run = 0
        centered = sample.adc_code - bias
        value = centered
        for section in chain:
            value = section.step(value)
        magnitude = energy.step(value)
        slow = centered
        for section in slow_chain:
            slow = section.step(slow)
        slow = slow_energy.step(slow)
        clean_run += 1
        reason = "valid"
        if clean_run <= WARMUP:
            reason = "warmup"
        elif slow > 6 and slow > 1.5 * magnitude:
            reason = "possible_motion"
            artifact += 1
        times.append((sample.timestamp_us - origin) / 1e6)
        filtered.append(value if reason == "valid" else None)
        rms.append(magnitude if reason == "valid" else None)
        flags.append(reason)

    quality = {
        "recorded_samples": len(samples), "missing_samples_within_capture": dropped,
        "timing_irregular_intervals": irregular, "rail_samples": rail,
        "flatline_samples": len(flat), "possible_motion_samples": artifact,
        "valid_rms_samples": flags.count("valid")
    }
    return Processed(times, filtered, rms, flags, quality)


def _fft(values):
    bins = [complex(value) for value in values]
    size = len(bins)
    target = 0
    for source in range(1, size):
        mask = size >> 1
        while target & mask:
            target ^= mask
            mask >>= 1
        target ^= mask
        if target > source:
            bins[source], bins[target] = bins[target], bins[source]
    span = 2
    while span <= size:
        base = complex(cos(-2 * pi / span), sin(-2 * pi / span))
        for start in range(0, size, span):
            factor = 1
            for i in range(start, start + span // 2):
                opposite = i + span // 2
                product = factor * bins[opposite]
                bins[opposite] = bins[i] - product
                bins[i] += product
                factor *= base
        span *= 2
    return bins


def median_frequency(values):
    """Welch median over 20–400 Hz using contiguous valid 512 ms windows."""
    size = 1024
    window = [0.5 - 0.5 * cos(2 * pi * i / (size - 1)) for i in range(size)]
    low_bin = (20 * size + RATE_HZ - 1) // RATE_HZ
    high_bin = 400 * size // RATE_HZ
    power = [0.0] * (high_bin - low_bin + 1)
    windows = 0
    for start in range(0, len(values) - size + 1, size // 2):
        segment = values[start:start + size]
        if any(value is None for value in segment):
            continue
        mean = sum(segment) / size
        spectrum = _fft([(value - mean) * weight for value, weight in zip(segment, window)])
        for j, component in enumerate(spectrum[low_bin:high_bin + 1]):
            power[j] += component.real**2 + component.imag**2
        windows += 1
    total = sum(power)
    if windows < 2 or total <= 0:
        return None
    cumulative = 0
    for j, component in enumerate(power):
        cumulative += component
        if cumulative >= total / 2:
            return (j + low_bin) * RATE_HZ / size
    return None


def summarize(data, events, spectrum=False):
    result = []
    duration = data.times[-1] + 1 / RATE_HZ
    for event in events:
        if event.end_s > duration + 1e-9:
            raise ValueError(f"Event extends past the recording: {event.label}")
        start = bisect_left(data.times, event.start_s)
        end = bisect_left(data.times, event.end_s)
        valid = [value for value in data.rms[start:end] if value is not None]
        coverage = min(1, len(valid) / max(1, round((event.end_s - event.start_s) * RATE_HZ)))
        row = {"start_s": event.start_s, "end_s": event.end_s, "kind": event.kind,
               "label": event.label, "valid_fraction": coverage, "median_rms_adc": None,
               "percent_reference": None, "median_frequency_hz": None}
        if coverage >= QUALITY_COVERAGE and valid:
            row["median_rms_adc"] = median(valid)
            if spectrum and event.kind == "hold" and event.end_s - event.start_s >= 2:
                # Trim the onset and release; leave only steady hold data.
                lo = bisect_left(data.times, event.start_s + 0.25)
                hi = bisect_left(data.times, event.end_s - 0.25)
                row["median_frequency_hz"] = median_frequency(data.filtered[lo:hi])
        result.append(row)
    reference = next((row for row in result if row["kind"] == "reference"), None)
    if reference and reference["median_rms_adc"]:
        rest = next((row for row in result if row["kind"] == "rest"
                     and row["end_s"] <= reference["start_s"] and row["median_rms_adc"] is not None), None)
        value = reference["median_rms_adc"]
        if rest and value >= max(1, 3 * rest["median_rms_adc"]):
            for row in result:
                if row["median_rms_adc"] is not None:
                    row["percent_reference"] = 100 * row["median_rms_adc"] / value
    return result
