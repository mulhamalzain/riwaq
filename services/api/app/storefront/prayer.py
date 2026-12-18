"""Offline deterministic Umm al-Qura prayer-time calculator for Saudi cities (M13.6, PRD 13.7).

Zero external HTTP calls: computes Fajr (18.5 deg), Dhuhr, Asr (Shafi'i), Maghrib, and Isha
(+90 min after Maghrib) in `Asia/Riyadh` (UTC+3).
"""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

RIYADH = ZoneInfo("Asia/Riyadh")

SAUDI_CITIES: dict[str, tuple[str, float, float]] = {
    "riyadh": ("الرياض", 24.7136, 46.6753),
    "makkah": ("مكة المكرمة", 21.3891, 39.8579),
    "madinah": ("المدينة المنورة", 24.5247, 39.5692),
    "jeddah": ("جدة", 21.4858, 39.1925),
    "dammam": ("الدمام", 26.4207, 50.0888),
    "khobar": ("الخبر", 26.2172, 50.1971),
    "abha": ("أبها", 18.2164, 42.5053),
    "tabuk": ("تبوك", 28.3835, 36.5662),
    "qassim": ("القصيم", 26.3260, 43.9750),
    "hail": ("حائل", 27.5114, 41.7208),
}


def _julian_day(d: date) -> float:
    y, m, day = d.year, d.month, d.day
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + (a // 4)
    return int(365.25 * (y + 4716)) + int(30.6001 * (m + 1)) + day + b - 1524.5


def _sun_decl_and_eot(jd: float) -> tuple[float, float]:
    d = jd - 2451545.0
    g = math.radians((357.529 + 0.98560028 * d) % 360.0)
    q = (280.459 + 0.98564736 * d) % 360.0
    l_deg = (q + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g)) % 360.0
    l_rad = math.radians(l_deg)
    e_rad = math.radians(23.439 - 0.00000036 * d)
    decl = math.asin(math.sin(e_rad) * math.sin(l_rad))
    ra_deg = math.degrees(math.atan2(math.cos(e_rad) * math.sin(l_rad), math.cos(l_rad))) / 15.0
    ra_deg = ra_deg % 24.0
    eot = (q / 15.0) - ra_deg
    if eot > 12:
        eot -= 24
    elif eot < -12:
        eot += 24
    return decl, eot


def _hour_angle(lat_rad: float, decl: float, angle_deg: float) -> float:
    num = -math.sin(math.radians(angle_deg)) - math.sin(lat_rad) * math.sin(decl)
    den = math.cos(lat_rad) * math.cos(decl)
    val = max(-1.0, min(1.0, num / den))
    return math.degrees(math.acos(val)) / 15.0


def _to_time(hours: float) -> time:
    total_mins = round(hours * 60) % (24 * 60)
    return time(total_mins // 60, total_mins % 60)


def prayer_times_riyadh(city: str, day: date) -> dict[str, time]:
    _, lat, lon = SAUDI_CITIES.get(city, SAUDI_CITIES["riyadh"])
    jd = _julian_day(day)
    decl, eot = _sun_decl_and_eot(jd)
    lat_rad = math.radians(lat)
    dhuhr_h = 12.0 + 3.0 - (lon / 15.0) - eot

    fajr_ha = _hour_angle(lat_rad, decl, 18.5)
    sunset_ha = _hour_angle(lat_rad, decl, 0.833)
    asr_alt = math.degrees(math.atan(1.0 / (1.0 + math.tan(abs(lat_rad - decl)))))
    asr_ha = _hour_angle(lat_rad, decl, -asr_alt)

    maghrib = _to_time(dhuhr_h + sunset_ha)
    isha_dt = datetime.combine(day, maghrib, tzinfo=RIYADH) + timedelta(minutes=90)
    return {
        "الفجر": _to_time(dhuhr_h - fajr_ha),
        "الظهر": _to_time(dhuhr_h),
        "العصر": _to_time(dhuhr_h + asr_ha),
        "المغرب": maghrib,
        "العشاء": isha_dt.time(),
    }


def active_prayer_pause(
    city: str, pause_minutes: int, now_utc: datetime | None = None
) -> tuple[bool, str | None, str | None]:
    """Return `(paused, prayer_name_ar, reopens_hhmm)` if `now_utc` is inside a prayer window."""
    local = (now_utc or datetime.now(UTC)).astimezone(RIYADH)
    times = prayer_times_riyadh(city, local.date())
    for label, ptime in times.items():
        start = datetime.combine(local.date(), ptime, tzinfo=RIYADH)
        end = start + timedelta(minutes=pause_minutes)
        if start <= local < end:
            return True, label, end.strftime("%H:%M")
    return False, None, None
