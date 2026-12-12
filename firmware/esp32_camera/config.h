#pragma once
#if __has_include("secrets.h")
#include "secrets.h"
#else
#define WIFI_SSID ""
#define WIFI_PASSWORD ""
#define MQTT_HOST ""
#define MQTT_USER ""
#define MQTT_PASS ""
#endif
constexpr int MQTT_PORT=1883;
// AI-Thinker ESP32-CAM with OV2640 and PSRAM. SD card unused.
constexpr int CAM_PWDN=32,CAM_RESET=-1,CAM_XCLK=0,CAM_SDA=26,CAM_SCL=27;
constexpr int CAM_D0=5,CAM_D1=18,CAM_D2=19,CAM_D3=21,CAM_D4=36,CAM_D5=39,CAM_D6=34,CAM_D7=35;
constexpr int CAM_VSYNC=25,CAM_HREF=23,CAM_PCLK=22;

