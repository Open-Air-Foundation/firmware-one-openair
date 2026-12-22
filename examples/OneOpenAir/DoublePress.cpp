#include "DoublePress.h"

bool DoublePress::update(bool pressed, uint32_t now) {
  // Debounce: accept a level only when two samples in a row agree
  const bool settled = pressed == lastSample;
  lastSample = pressed;
  if (!settled || pressed == stable) {
    return false;
  }
  stable = pressed;

  if (pressed) {
    if (firstPressDone && (uint32_t)(now - releasedAt) > MAX_GAP_MS) {
      firstPressDone = false;
    }
    pressedAt = now;
    return false;
  }

  if ((uint32_t)(now - pressedAt) > MAX_PRESS_MS) {
    firstPressDone = false;
    return false;
  }

  if (firstPressDone) {
    firstPressDone = false;
    return true;
  }

  firstPressDone = true;
  releasedAt = now;
  return false;
}
