#ifndef MOTIONMUSCLE_FRAME_H
#define MOTIONMUSCLE_FRAME_H

#include <stddef.h>
#include <stdint.h>

namespace motionmuscle {
constexpr uint32_t kPeriodUs = 500;
constexpr uint8_t kBlockSamples = 32;
constexpr size_t kHeaderBytes = 12;
constexpr size_t kRecordBytes = 4;
constexpr size_t kFrameBytes = kHeaderBytes + kRecordBytes * kBlockSamples;

inline void put16(uint8_t* destination, uint16_t value) {
  destination[0] = static_cast<uint8_t>(value);
  destination[1] = static_cast<uint8_t>(value >> 8);
}

inline void put32(uint8_t* destination, uint32_t value) {
  put16(destination, static_cast<uint16_t>(value));
  put16(destination + 2, static_cast<uint16_t>(value >> 16));
}

class Frame {
 public:
  explicit Frame(uint8_t node, uint8_t source) : bytes_{1, source, 0, node}, start_(0) {}
  uint8_t count() const { return bytes_[2]; }
  bool full() const { return count() == kBlockSamples; }
  void clear() { bytes_[2] = 0; }
  const uint8_t* data() const { return bytes_; }
  size_t size() const { return kHeaderBytes + kRecordBytes * count(); }

  void append(uint32_t index, uint32_t tick, uint16_t raw) {
    if (full()) {
      return;
    }
    if (count() == 0) {
      start_ = tick;
      put32(bytes_ + 4, index);
      put32(bytes_ + 8, tick);
    }
    uint8_t* record = bytes_ + size();
    put16(record, static_cast<uint16_t>(tick - start_));
    put16(record + 2, raw);
    ++bytes_[2];
  }

 private:
  uint8_t bytes_[kFrameBytes];
  uint32_t start_;
};
}  // namespace motionmuscle

#endif
