#ifndef AG_HARDWARE_IDENTITY_H
#define AG_HARDWARE_IDENTITY_H

#include "Main/BoardDef.h"
#include <Arduino.h>
#include <stdint.h>

class AgHardwareIdentity {
public:
  void begin(void);
  BoardType resolve(bool oledDetected, const String &model) const;

  bool isProvisioned(void) const;
  uint8_t getRawValue(void) const;
  const char *getValueName(void) const;

  /**
   * @brief Manufacturing is complete when the identity is valid and BLK3 is
   * write-protected (WR_DIS.USER_DATA).
   */
  bool isManufacturingComplete(void) const;

  /**
   * @brief Burn the BLK3 write-protection bit. Irreversible. Refused unless
   * the identity read from eFuse is valid.
   *
   * @return true if BLK3 is write-protected afterwards
   */
  bool lockManufacturing(void);

private:
  enum class Value {
    Unprovisioned,
    Indoor,
    Outdoor,
    Invalid,
  };

  Value _value = Value::Unprovisioned;
  uint8_t _rawValue = 0;
};

#endif /** AG_HARDWARE_IDENTITY_H */
