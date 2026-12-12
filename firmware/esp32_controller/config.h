#pragma once
#include <Arduino.h>
#if __has_include("secrets.h")
#include "secrets.h"
#else
#define WIFI_SSID ""
#define WIFI_PASSWORD ""
#define MQTT_HOST "192.168.1.2"
#define MQTT_USER ""
#define MQTT_PASS ""
#endif
constexpr uint16_t MQTT_PORT = 1883;
constexpr int PIN_VALVE=23, PIN_MOTOR=18, PIN_ESTOP=19, PIN_PRESENCE=32;
constexpr int PIN_TRIG=13, PIN_ECHO=35, PIN_FLOW=33, PIN_PRESSURE=34;
constexpr int INDEX_PINS[3]={25,26,27};
constexpr float ADC_ZERO_MV=300, ADC_SPAN_MV=2400, PRESSURE_SPAN_KPA=600;
constexpr float MIN_PRESSURE_KPA=37, MIN_DISTANCE_CM=25, FULL_CM=30, EMPTY_CM=62;
constexpr uint32_t ULTRASONIC_MS=200, TELEMETRY_MS=200, LEASE_MS=1300;
constexpr uint32_t MAX_FILL_MS=120000, MAX_MOVE_MS=8000, NO_FLOW_MS=1900;

