"""Single-node MotionMuscle v1 wire format and loss-aware CSV conversion."""

from dataclasses import dataclass
import struct

RATE_HZ = 2000
STEP_US = 1_000_000 // RATE_HZ
ADC_MAX = 4095
MAX_SAMPLES = 32
MASK = (1 << 32) - 1
SERVICE_UUID = "e8af0001-7b94-4263-a55c-e54420852bfa"
STREAM_UUID = "e8af0002-7b94-4263-a55c-e54420852bfa"
FIELDS = ("sample_index", "timestamp_us", "node_id", "adc_code")
HEADER = struct.Struct("<BBBBII")
RECORD = struct.Struct("<HH")
SOURCES = {0: "device_synthetic", 1: "bench_adc", 2: "software_synthetic"}


@dataclass(frozen=True)
class Sample:
    sample_index: int
    timestamp_us: int
    node_id: int
    adc_code: int


def encode_block(node, source, first_index, timestamps, codes):
    if len(timestamps) != len(codes) or not 1 <= len(codes) <= MAX_SAMPLES:
        raise ValueError("Invalid block length")
    start = timestamps[0]
    records = b"".join(RECORD.pack(tick - start, code)
                       for tick, code in zip(timestamps, codes))
    return HEADER.pack(1, source, len(codes), node,
                       first_index & MASK, start & MASK) + records


class StreamDecoder:
    def __init__(self):
        self.source = None
        self.node = None
        self.last_index = None
        self.last_tick = None
        self.missing_samples = 0
        self.packets = 0

    @staticmethod
    def _unwrap(value, previous):
        if previous is None:
            return value
        delta = (value - (previous & MASK)) & MASK
        if not 0 < delta < 1 << 31:
            raise ValueError("Duplicate, reordered or reset block")
        return previous + delta

    def feed(self, packet):
        if len(packet) < HEADER.size:
            raise ValueError("Truncated header")
        version, source, count, node, index, tick = HEADER.unpack_from(packet)
        if (version != 1 or source not in SOURCES or node == 0 or
                not 1 <= count <= MAX_SAMPLES or len(packet) != HEADER.size + count * RECORD.size):
            raise ValueError("Invalid block header or payload length")
        if self.node is not None and (self.source, self.node) != (source, node):
            raise ValueError("Node or data source changed")
        first_index = self._unwrap(index, self.last_index)
        first_tick = self._unwrap(tick, self.last_tick)
        rows = []
        last_offset = -1
        for offset, code in RECORD.iter_unpack(packet[HEADER.size:]):
            if (not rows and offset != 0) or offset <= last_offset or code > ADC_MAX:
                raise ValueError("Invalid sample offset or ADC code")
            rows.append(Sample(first_index + len(rows), first_tick + offset, node, code))
            last_offset = offset
        if self.last_index is not None:
            self.missing_samples += first_index - self.last_index - 1
        self.last_index = rows[-1].sample_index
        self.last_tick = rows[-1].timestamp_us
        self.source, self.node = source, node
        self.packets += 1
        return rows
