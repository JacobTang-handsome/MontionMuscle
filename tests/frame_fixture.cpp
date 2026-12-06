#include "../firmware/BenchStreamer/Frame.h"

#include <cstdio>

int main() {
  motionmuscle::Frame frame(1, 0);
  frame.append(41, 0xffffff00, 1792);
  frame.append(42, 0x000000f4, 2304);
  return std::fwrite(frame.data(), 1, frame.size(), stdout) == frame.size() ? 0 : 1;
}
