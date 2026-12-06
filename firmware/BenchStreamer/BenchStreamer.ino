// Bench only. Default: synthetic signal. BENCH_ANALOG=1 enables A0 for an off-body source.
#include <bluefruit.h>
#include "Frame.h"

#ifndef BENCH_ANALOG
#define BENCH_ANALOG 0
#endif
static_assert(BENCH_ANALOG == 0 || BENCH_ANALOG == 1, "Select synthetic or bench ADC");

using motionmuscle::Frame;
using motionmuscle::kFrameBytes;
using motionmuscle::kPeriodUs;

BLEService service("e8af0001-7b94-4263-a55c-e54420852bfa");
BLECharacteristic stream("e8af0002-7b94-4263-a55c-e54420852bfa");

Frame frame(1, BENCH_ANALOG);
uint32_t nextTick = 0;
uint32_t sampleIndex = 0;
bool streaming = false;
uint16_t activeConnection = BLE_CONN_HANDLE_INVALID;

uint16_t readSample(uint32_t index) {
#if BENCH_ANALOG
  (void)index;
  return static_cast<uint16_t>(analogRead(A0));
#else
  const uint32_t phase = index % 16;
  const int triangle = (phase < 8 ? static_cast<int>(phase)
                                  : 16 - static_cast<int>(phase)) - 4;
  const int scale = (index / 2000) % 2 == 0 ? 10 : 36;
  return static_cast<uint16_t>(2048 + scale * triangle);
#endif
}

void onConnect(uint16_t handle) {
  BLEConnection* connection = Bluefruit.Connection(handle);
  if (connection) {
    connection->requestDataLengthUpdate();
    connection->requestMtuExchange(247);
  }
}

void setup() {
#if BENCH_ANALOG
  analogReadResolution(12);
#endif
  Bluefruit.configPrphBandwidth(BANDWIDTH_MAX);
  Bluefruit.begin();
  Bluefruit.setName("MotionMuscle Bench");
  Bluefruit.Periph.setConnectCallback(onConnect);
  Bluefruit.Periph.setConnInterval(6, 12);  // 7.5–15 ms requested; central decides
  service.begin();
  stream.setProperties(CHR_PROPS_NOTIFY);
  stream.setPermission(SECMODE_OPEN, SECMODE_NO_ACCESS);
  stream.setMaxLen(kFrameBytes);
  stream.begin();
  Bluefruit.Advertising.addFlags(BLE_GAP_ADV_FLAGS_LE_ONLY_GENERAL_DISC_MODE);
  Bluefruit.Advertising.addService(service);
  Bluefruit.ScanResponse.addName();
  Bluefruit.Advertising.restartOnDisconnect(true);
  Bluefruit.Advertising.start(0);
}

void loop() {
  const uint16_t handle = Bluefruit.connHandle();
  BLEConnection* connection = Bluefruit.Connection(handle);
  // Bluefruit can fragment long notifications; require one complete frame per ATT payload.
  if (!connection || !connection->connected() || connection->getMtu() < kFrameBytes + 3 ||
      !stream.notifyEnabled(handle)) {
    streaming = false;
    frame.clear();
    delay(1);
    return;
  }

  uint32_t now = micros();
  if (!streaming || handle != activeConnection) {
    activeConnection = handle;
    nextTick = now;
    sampleIndex = 0;
    frame.clear();
    streaming = true;
  }
  const int32_t late = static_cast<int32_t>(now - nextTick);
  if (late < 0) {
    return;
  }
  if (static_cast<uint32_t>(late) >= kPeriodUs) {
    const uint32_t missed = static_cast<uint32_t>(late) / kPeriodUs;
    nextTick += missed * kPeriodUs;
    sampleIndex += missed;
    frame.clear();
  }
  frame.append(sampleIndex, now, readSample(sampleIndex));
  ++sampleIndex;
  nextTick += kPeriodUs;

  if (frame.full()) {
    // Skips and failed sends leave index gaps in the receiver's next good block.
    stream.notify(handle, frame.data(), frame.size());
    frame.clear();
  }
}
