#pragma once
#include <M5Unified.h>
#include <sys/time.h>
#include <time.h>

using TFT_eSprite = M5Canvas;
using TFT_eSPI    = LovyanGFX;

typedef m5::rtc_time_t RTC_TimeTypeDef;
typedef m5::rtc_date_t RTC_DateTypeDef;

// StickS3 red LED (active-low). Main declares its own LED_PIN const.
#ifndef BUDDY_DEFAULT_LED_PIN
#define BUDDY_DEFAULT_LED_PIN 19
#endif

namespace compat {
inline void setScreenBrightness0_100(uint8_t v) {
  if (v > 100) v = 100;
  M5.Display.setBrightness((uint16_t)v * 255 / 100);
}
inline void screenPower(bool on) {
  if (on) M5.Display.wakeup();
  else    M5.Display.sleep();
}
inline float batVoltageV() { return M5.Power.getBatteryVoltage() / 1000.0f; }
inline int   batCurrentMA() { return M5.Power.getBatteryCurrent(); }
inline float vbusVoltageV() {
  int mv = M5.Power.getVBUSVoltage();
  return mv > 0 ? mv / 1000.0f : 0.0f;
}
inline int chipTempC() { return (int)temperatureRead(); }
inline void getAccel(float* ax, float* ay, float* az) {
  M5.Imu.getAccel(ax, ay, az);
}
inline void beep(uint16_t freq, uint16_t durMs) {
  M5.Speaker.tone(freq, durMs);
}
inline void powerOff() { M5.Power.powerOff(); }

// Wall-clock time. StickS3 has no RTC chip, so M5.Rtc reads fail and leave
// the structs at their -1 defaults; the clock face then drew "42949" for the
// time and the landscape face indexed its weekday table out of range, which
// crashed the device. Keep the time in the ESP32 system clock instead. The
// bridge's time sync sets it (stored as local time, so gmtime_r gives local
// fields) and it is lost on reboot, which the firmware already treats as
// "not valid until synced". A real RTC, where a board has one, stays in step.
inline void setClock(time_t localEpoch, const RTC_TimeTypeDef& tm, const RTC_DateTypeDef& dt) {
  struct timeval tv = { localEpoch, 0 };
  settimeofday(&tv, nullptr);
  if (M5.Rtc.isEnabled()) { M5.Rtc.setTime(&tm); M5.Rtc.setDate(&dt); }
}
inline void readClock(RTC_TimeTypeDef* tm, RTC_DateTypeDef* dt) {
  time_t now = time(nullptr);
  struct tm lt;
  gmtime_r(&now, &lt);
  tm->hours = lt.tm_hour; tm->minutes = lt.tm_min; tm->seconds = lt.tm_sec;
  dt->year = lt.tm_year + 1900; dt->month = lt.tm_mon + 1;
  dt->date = lt.tm_mday;        dt->weekDay = lt.tm_wday;
}
}
