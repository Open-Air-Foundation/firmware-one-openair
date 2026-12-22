#ifndef _AG_SATELLITES_H_
#define _AG_SATELLITES_H_

#ifdef ESP32

#include <Arduino.h>
#include <NimBLEDevice.h>
#include <mutex>
#include "AgConfigure.h"
#include "AgValue.h"

class AgSatellites {
public:
  struct SatelliteData {
    float temp = -1000.0f;
    float rhum = -1.0f;
    int rssi = -1000;
    uint8_t useCount = 0;
    // Negative values mark objects absent from this advertisement.
    int32_t illuminanceCentiLux = -1;
    int32_t voltageMillivolts = -1;
    int16_t battery = -1;
    int8_t motion = -1;
    int16_t button = -1;
  };

  struct Satellite {
    String id;
    SatelliteData data;
  };

private:
  Satellite _satellites[MAX_SATELLITES];
  std::mutex _satellitesMutex;
  Measurements &_measurements;
  Configuration &_config;
  NimBLEScan *_pScan;
  bool _initialized;

  // NimBLE scan callback class
  class ScanCallbacks : public NimBLEScanCallbacks {
  private:
    AgSatellites *_parent;

  public:
    ScanCallbacks(AgSatellites *parent) : _parent(parent) {}

    void onResult(const NimBLEAdvertisedDevice *advertisedDevice) override {
      if (_parent) {
        _parent->processAdvertisedDevice(advertisedDevice);
      }
    }
  };

  ScanCallbacks *_scanCallbacks;

  // Helper methods
  bool isSatelliteInList(String macAddress);
  void processAdvertisedDevice(const NimBLEAdvertisedDevice *device);
  bool decodeBTHome(const uint8_t *payload, size_t size, SatelliteData &data);

public:
  AgSatellites(Measurements &measurement, Configuration &config);
  ~AgSatellites();

  bool run();
  bool takeReading(int index, Satellite &reading);
  Satellite *getSatellites();
};

#endif
#endif // _AG_SATELLITES_H_
