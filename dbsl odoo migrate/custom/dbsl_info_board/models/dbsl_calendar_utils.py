# -*- coding: utf-8 -*-
"""
Pure Python Hijri (Islamic) and Bangla (Bengali) calendar conversions.
No external packages required.
"""
import math


# ============================================================
# HIJRI CALENDAR CONVERSION
# ============================================================
# Based on the Kuwaiti algorithm for Gregorian to Hijri conversion

HIJRI_MONTHS = [
    'Muharram', 'Safar', 'Rabi al-Awwal', 'Rabi al-Thani',
    'Jumada al-Ula', 'Jumada al-Thani', 'Rajab', 'Shaban',
    'Ramadan', 'Shawwal', 'Dhul Qadah', 'Dhul Hijjah'
]


def gregorian_to_hijri(year, month, day):
    """
    Convert Gregorian date to Hijri (Islamic) date.
    Uses the Kuwaiti algorithm.
    Returns dict: {year, month, day, month_name}
    """
    if month < 3:
        year -= 1
        month += 12

    a = math.floor(year / 100)
    b = 2 - a + math.floor(a / 4)
    jd = math.floor(365.25 * (year + 4716)) + math.floor(30.6001 * (month + 1)) + day + b - 1524.5

    # Julian day to Hijri
    l = math.floor(jd) - 1948440 + 10632
    n = math.floor((l - 1) / 10631)
    l = l - 10631 * n + 354
    j = (math.floor((10985 - l) / 5316)) * (math.floor((50 * l) / 17719)) + (math.floor(l / 5670)) * (math.floor((43 * l) / 15238))
    l = l - (math.floor((30 - j) / 15)) * (math.floor((17719 * j) / 50)) - (math.floor(j / 16)) * (math.floor((15238 * j) / 43)) + 29
    h_month = math.floor((24 * l) / 709)
    h_day = l - math.floor((709 * h_month) / 24)
    h_year = 30 * n + j - 30

    return {
        'year': h_year,
        'month': h_month,
        'day': h_day,
        'month_name': HIJRI_MONTHS[h_month - 1] if 1 <= h_month <= 12 else '',
    }


# ============================================================
# BANGLA CALENDAR CONVERSION
# ============================================================
# Bangla (Bengali/Bangladeshi) calendar - revised version used in Bangladesh
# The Bangla calendar starts on Poila Boishakh (April 14 in non-leap years, April 14 in leap years)

BANGLA_MONTHS = [
    'Boishakh', 'Jyoishtho', 'Asharh', 'Shrabon',
    'Bhadro', 'Ashwin', 'Kartik', 'Ogrohayon',
    'Poush', 'Magh', 'Falgun', 'Choitro'
]

# Days in each Bangla month (revised calendar used in Bangladesh)
# First 5 months: 31 days, next 5 months: 30 days, last month: 30 days (or 31 in leap year)
# Revised version: Boishakh-Bhadro = 31 days, Ashwin-Falgun = 30 days, Choitro = 30 (31 in leap)
BANGLA_MONTH_DAYS = [31, 31, 31, 31, 31, 30, 30, 30, 30, 30, 30, 30]


def _is_bangla_leap_year(bangla_year):
    """Check if a Bangla year is a leap year.
    Bangla leap year corresponds to the Gregorian leap year of (bangla_year + 593) or (bangla_year + 594).
    In Bangladesh revised calendar, the leap day is added to Choitro (last month).
    """
    greg_year = bangla_year + 593
    # Check if the corresponding Gregorian year is a leap year
    return (greg_year % 4 == 0 and greg_year % 100 != 0) or (greg_year % 400 == 0)


def gregorian_to_bangla(year, month, day):
    """
    Convert Gregorian date to Bangla (Bengali) date.
    Bangladesh revised calendar: Bangla new year starts on April 14.
    Returns dict: {year, month, day, month_name}
    """
    # Bangla new year starts on April 14 of the Gregorian calendar
    # Bangla year = Gregorian year - 593 (for dates from April 14 onwards)
    # Bangla year = Gregorian year - 594 (for dates before April 14)

    # Day of year (1-indexed)
    month_days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    if (year % 4 == 0 and year % 100 != 0) or (year % 400 == 0):
        month_days[1] = 29

    day_of_year = sum(month_days[:month - 1]) + day

    # April 14 is the start of Bangla new year
    # Day of year for April 14
    apr14_doy = sum(month_days[:3]) + 14  # Jan(31) + Feb(28/29) + Mar(31) + 14

    if day_of_year >= apr14_doy:
        # We are in the Bangla year = Gregorian year - 593
        bangla_year = year - 593
        days_into_bangla_year = day_of_year - apr14_doy
    else:
        # We are in the Bangla year = Gregorian year - 594
        bangla_year = year - 594
        # Days from last year's April 14 to Dec 31 + days in this year
        prev_month_days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
        if ((year - 1) % 4 == 0 and (year - 1) % 100 != 0) or ((year - 1) % 400 == 0):
            prev_month_days[1] = 29
        prev_apr14_doy = sum(prev_month_days[:3]) + 14
        days_in_prev_year = sum(prev_month_days) - prev_apr14_doy
        days_into_bangla_year = days_in_prev_year + day_of_year

    # Determine Bangla month and day
    b_month_days = list(BANGLA_MONTH_DAYS)
    if _is_bangla_leap_year(bangla_year):
        b_month_days[11] = 31  # Choitro gets extra day

    bangla_month = 0
    remaining_days = days_into_bangla_year
    for i, md in enumerate(b_month_days):
        if remaining_days < md:
            bangla_month = i
            break
        remaining_days -= md
    else:
        bangla_month = 11
        remaining_days = 0

    bangla_day = remaining_days + 1

    return {
        'year': bangla_year,
        'month': bangla_month + 1,
        'day': bangla_day,
        'month_name': BANGLA_MONTHS[bangla_month],
    }
