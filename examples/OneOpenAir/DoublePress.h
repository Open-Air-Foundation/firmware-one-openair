#ifndef _DOUBLE_PRESS_H_
#define _DOUBLE_PRESS_H_

#include <cstdint>

/**
 * @brief Detect two quick presses of a button from periodic samples
 */
class DoublePress {
public:
  /**
   * @brief Feed one button sample. Call at a fixed interval of 10 to 50 ms.
   *
   * @param pressed Raw button level
   * @param now Current time in ms
   * @return true once, when the second quick press is released
   */
  bool update(bool pressed, uint32_t now);

private:
  static constexpr uint32_t MAX_PRESS_MS = 1000; // Longer is not a quick press
  static constexpr uint32_t MAX_GAP_MS = 1000;   // Release to next press

  bool lastSample = false;
  bool stable = false;
  bool firstPressDone = false;
  uint32_t pressedAt = 0;
  uint32_t releasedAt = 0;
};

#endif /** _DOUBLE_PRESS_H_ */
