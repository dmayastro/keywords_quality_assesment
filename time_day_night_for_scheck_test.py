#!/usr/bin/env python3
# -*- coding:utf-8 -*-

"""
Calculate almanac information for Gemini Observatories

Changelog
-----------
- 20160801: Stephens, initial version
- 20160812: fix moon calculation
- 201600822: print 6deg twilight to match the LTTS limit
- 20161022: create a Show function
- 20170902: pass the date and site to eavesdropping.Show()
- 20180318: pass the site to GetDate and guess at midnight in Chile
- 20180319: cleanup
- 20190530: output best dome azimuth at sunset
- 20191219: use log.py
- 20200724: more specifics about moving dome azimuth
- 20201029: cleanup
- 20210806: disabled the ``--templates`` option was disabled (see ToDo)

TBD
----
- Change label "CLT" to "CLTS" during daylight savings time.  Can I get this from pytz?
- Resume ``--templates`` option. After py3 migration, the option was disable due to cyclic import conflict with nightlogtemplates
"""

import argparse
import datetime
import dateutil.parser
import eavesdropping
import ephem
import logging
import math
import os
import pytz

__author__ = 'astephens,asmith,dfaes'
__version__ = '2023.01.31'  # astephens, add "extra" details (moon phase at midnight and midpoint of night)

""" 
def main(args):

    logging.basicConfig(format='%(asctime)s %(name)-12s %(levelname)-8s %(message)s',
                        level=getattr(logging, args.loglevel.upper()))

    Show(date=args.date, site=args.site, ut=args.ut, extras=args.extras)

    if args.eavesdrop:
        eavesdropping.Show(date=args.date, site=args.site)

    return
"""

def time_day_night(date=None, site=None, ut=False, extras=False):
    """Print an almanac summary."""

    logger = logging.getLogger('Show')
    if site is None:
        site = GetSite()
    today = GetDate(date, site)
    yesterday = today + datetime.timedelta(days=-1)
    observer = SetObserver(site)

    if ut:
        tz = 'UTC'
        timezone = pytz.timezone('UTC')
    elif 'Hawaii' in observer.name:
        timezone = pytz.timezone('US/Hawaii')
        tz = 'HST'
    elif 'Chile' in observer.name:
        timezone = pytz.timezone('America/Santiago')
        tz = 'CLT'

    sunrise,sunset,sunset_azimuth = Sun(date=date, site=site)
    #twi_m6, twi_e6 = Twilight(-6, date=date, site=site)  # Civil Twilight
    twi_m12, twi_e12 = Twilight(-12, date=date, site=site)  # Nautical Twilight
    #moonrise, moonset, illumrise, illumset = Moon(date=date, site=site)

    event = {}
    #event[sunset] = PrintTime(sunset.astimezone(timezone), extras=extras) + '  Sunset'
    #event[sunrise] = PrintTime(sunrise.astimezone(timezone), extras=extras) + '  Sunrise'
    #event[twi_m6] = PrintTime(twi_m6.astimezone(timezone), extras=extras) + '  Civil 6 deg twilight'
    #event[twi_e6] = PrintTime(twi_e6.astimezone(timezone), extras=extras) + '  Civil 6 deg twilight'
    event[twi_m12] = PrintTime(twi_m12.astimezone(timezone), extras=extras) + '  Nautical 12 deg twilight'
    event[twi_e12] = PrintTime(twi_e12.astimezone(timezone), extras=extras) + '  Nautical 12 deg twilight'
    #event[moonrise] = PrintTime(moonrise.astimezone(timezone), extras=extras) + '  Moonrise (%.0f%% illum)' % illumrise
    #event[moonset] = PrintTime(moonset.astimezone(timezone), extras=extras) + '  Moonset (%.0f%% illum)' % illumset
    """ 
    if extras:
        twi_m18, twi_e18 = Twilight(-18, date=date, site=site)  # Astronomical Twilight
        event[twi_m18] = PrintTime(twi_m18.astimezone(timezone), extras=extras) + '  Astronomical 18 deg twilight'
        event[twi_e18] = PrintTime(twi_e18.astimezone(timezone), extras=extras) + '  Astronomical 18 deg twilight'
        midnight = today.replace(tzinfo=pytz.UTC)
        midpoint = twi_e12 + (twi_m12 - twi_e12) / 2.0
        # midpoint = sunset + (sunrise - sunset) / 2.0
        event[midnight] = PrintTime(midnight.astimezone(timezone), extras=extras) + '  Midnight (%.2f%% illum)' % MoonIllumination(midnight)
        event[midpoint] = PrintTime(midpoint.astimezone(timezone), extras=extras) + '  Middle of night (%.2f%% illum)' % MoonIllumination(midpoint)
    logger.debug('event = %s', event)
    """
    return event[twi_m12], event[twi_e12]

    """ 
    print('\nAlmanac for', observer.name)
    if ut:
        print(today.strftime('%Y-%b-%d') + ' UT = ' + today.strftime('%Y%m%d'))
    else:
        print(yesterday.strftime('%a %Y-%b-%d'), '->', today.strftime('%a %Y-%b-%d') + '\n')
    print(' ' + tz + '   Event')
    print('----------------------------------')
    for t in sorted(event):
        if sunset - datetime.timedelta(hours=1) < t < sunrise + datetime.timedelta(hours=1):
            print(event[t])

    print('\nTo block Sun while vent gates are open before sunset:\nSet dome azimuth to %.0f deg\n' % (sunset_azimuth - 180))
    return
    """

def PrintTime(time, extras=False):
    """Print the rounded time.
    Args:
        datetime object
    Returns:
        formatted string
    """
    logger = logging.getLogger('PrintTime')
    logger.debug('Time = %s', time)
    if extras:
        if time.microsecond/1.0e6 > 0.5:
            time += datetime.timedelta(seconds=1)
        formatted_time = time.strftime('%H:%M:%S')
    else:
        seconds = time.second + time.microsecond/1.0e6
        if seconds > 30.0:
            time += datetime.timedelta(seconds=60-seconds)
        formatted_time = time.strftime('%H:%M')
    logger.debug('-> %s', formatted_time)
    return formatted_time


def GetSite():
    """Get the local site code base on the GEMINI_SITE environment variable.
    Returns:
        string sitecode = {None, MK, CP}.
    """
    logger = logging.getLogger('GetSite')

    try:
        sitecode = os.environ['GEMINI_SITE']
        logger.debug('GEMINI_SITE = %s', sitecode)
    except:
        logger.error('Cannot get GEMINI_SITE environment variable')
        raise SystemExit

    return sitecode


def SetObserver(site):
    """Set PyEphem site parameters and return a PyEphem Observer object.
    Args:
        string site = {None, MK, CP}.  If None, attempt to read GEMINI_SITE environment variable.
    Returns:
        A PyEphem Observer object
    """
    logger = logging.getLogger('SetObserver')
    logger.debug('site = %s', site)

    observer = ephem.Observer()

    if site is None:
        site = GetSite()
    
    if site.upper() in ('MK', 'GN', 'NORTH') :
        observer.name = 'Mauna Kea, Hawaii'
        observer.lat = '19:49:25.7016'
        observer.long = '-155:28:08.616'
        observer.elevation = 4215 # meters

    elif site.upper() in ('CP', 'GS', 'SOUTH'):
        observer.name = 'Cerro Pachon, Chile'
        observer.lat = '-30:14:26.700'
        observer.long = '-70:44:12.096'
        observer.elevation = 2722 # meters

    else:
        logger.error('Unknown site: %s', site)
        raise SystemExit

    observer.pressure = 0 # Disable PyEphem computation of atmospheric refraction near the horizon

    logger.debug('Observer Name = %s', observer.name)
    logger.debug('Observer Latitude = %s', observer.lat)
    logger.debug('Observer Longitude = %s', observer.long)
    logger.debug('Observer Elevation = %s', observer.elevation)

    return observer


def GetDate(date, site):
    """Return the UT date of local midnight.
    Args:
        string date
        string site (MK, CP)
    Returns:
        datetime object
    """
    logger = logging.getLogger('GetDate')
    if date is None:
        date = datetime.datetime.utcnow()
    else:
        date = dateutil.parser.parse(date)
    logger.debug('Date = %s UT', date)
    # Set the UT time to midnight and then calculate previous set and future rise:
    if site.upper() in ('MK', 'GN', 'NORTH') :
        date = date.replace(hour=10, minute=0, second=0, microsecond=0)
    elif site.upper() in ('CP', 'GS', 'SOUTH'):
        date = date.replace(hour=4, minute=0, second=0, microsecond=0)
    else:
        logger.error('Unknown site: %s', site)
        raise SystemExit
    logger.debug('Date -> %s UT', date)
    return date


def GetHorizon(elevation):
    """ Return the corrected horizon for rising and setting objects (not twilights).
    Args:
        float elevation (meters)
    Returns:
        float horizon (radians)
    """
    logger = logging.getLogger('GetHorizon')
    logger.debug('Elevation = %s meters', elevation)
    horizon = 0
    # Geometric correction from p. 24 of the Skycalc manual:  sqrt(2 * elevation / Re) (radians)
    horizon -= math.sqrt(2. * elevation / ephem.earth_radius)
    logger.debug('Skycalc corrected horizon = %s degrees', horizon * 180./math.pi)
    # The Navy assumes that an object at the horizon is refracted by 34 arcminutes
    horizon -= 34. / 60. / 180. * math.pi
    logger.debug('Horizon corrected for refraction = %s degrees', horizon * 180./math.pi)
    # QPT adjusts the horizon by -0.83 degrees without comment.
    # This appears to be approximately the Navy-estimated refraction + the radius of the sun
    #horizon -= 0.83 / 180. * math.pi
    #logger.debug('QPT corrected horizon = %s degrees', horizon * 180./math.pi)
    return horizon


def Sun(date=None, site=None):
    """Calculate sunrise and sunset times.
    Args:
        string date, which defaults to UT today.
        string site {CP,MK}, which defaults to the local site.
    Returns:
        datetime sunrise
        datetime sunset
        float azimuth of sun at sunset
    """
    logger = logging.getLogger('sun')
    if site is None:
        site = GetSite()
    observer = SetObserver(site)
    observer.date = GetDate(date,site) # midnight on $date
    logger.debug('Site Date = %s', observer.date)
    observer.horizon = GetHorizon(observer.elevation)
    logger.debug('Site horizon = %s', observer.horizon)
    sunset = observer.previous_setting(ephem.Sun(), use_center=False).datetime().replace(tzinfo=pytz.UTC)
    sunrise = observer.next_rising(ephem.Sun(), use_center=False).datetime().replace(tzinfo=pytz.UTC)

    observer.date = sunset
    sunset_azimuth = math.degrees(ephem.Sun(observer).az)
    
    logger.debug('Sunset  = %s UT', sunset)
    logger.debug('Sunrise = %s UT', sunrise)
    logger.debug('Sunset Azimuth = %s deg', sunset_azimuth)
    return sunrise, sunset, sunset_azimuth


def Moon(date=None, site=None):
    """Return moonrise and moonset times and the illuminated fraction at each time.
    Args:
        string date which defaults to UT today.
        string site {CP,MK}, which defaults to the local site.
    Returns:
        datetime moon rise
        datetime moon set
        float moon illumination when rising
        float moon illumination when setting
    """
    logger = logging.getLogger('moon')
    if site is None:
        site = GetSite()
    observer = SetObserver(site)
    observer.horizon = GetHorizon(observer.elevation)
    logger.debug('Site horizon = %s', observer.horizon)
    # Calculate moon events as the next rise and set after noon (midnight - 12h) on $date:
    observer.date = GetDate(date,site) - datetime.timedelta(hours=12)
    logger.debug('Site Date -> %s', observer.date)
    moon = ephem.Moon()
    moonrise = observer.next_rising(moon, use_center=False).datetime().replace(tzinfo=pytz.UTC)
    moonset  = observer.next_setting(moon,use_center=False).datetime().replace(tzinfo=pytz.UTC)
    logger.debug('Moonrise = %s UT', moonrise)
    logger.debug('Moonset  = %s UT', moonset)
    moon.compute(moonrise)
    i1 = moon.phase
    moon.compute(moonset)
    i2 = moon.phase
    logger.debug('Moon Illumination = %s - %s %%', i1, i2)
    return moonrise, moonset, i1, i2


def MoonIllumination(time):
    moon = ephem.Moon()
    moon.compute(time)
    return moon.phase


def Twilight(elevation, date=None, site=None):
    """Return twilight times corresponding to the supplied solar elevation.
    Args:
        float solar elevation, normally one of:
            -6  = Civil twilight
            -12 = Nautical twilight
            -18 = Astronomical twilight
        string date, e.g. 2017-Jan-01 or None which will be translated to UTC now.
        string site = {None, MK, CP}.  If None, attempt to read GEMINI_SITE environment variable.

    Returns:
        datetime morning twilight (sun rising)
        datetime evening twilight (sun setting)
    """
    logger = logging.getLogger('Twilight')
    if site is None:
        site = GetSite()
    observer = SetObserver(site)
    observer.date = GetDate(date,site) # midnight on $date
    logger.debug('Site Date = %s', observer.date)
    observer.horizon = str(elevation)
    logger.debug('Site horizon = %s', observer.horizon)
    # Twilight definitions specify the position of the center of the Sun, so use_center = True:
    rising  = observer.next_rising(ephem.Sun(), use_center=True).datetime().replace(tzinfo=pytz.UTC)
    setting = observer.previous_setting(ephem.Sun(), use_center=True).datetime().replace(tzinfo=pytz.UTC)
    logger.debug('Morning %s deg twilight = %s', elevation, rising)
    logger.debug('Evening %s deg twilight = %s', elevation, setting)
    return rising, setting


def create_parser():
    """create_parser() DOCUMENTATION here"""
    parser = argparse.ArgumentParser(
        description='Almanac - print rise, set, and twilight times',
        epilog='Version: ' + __version__)

    parser.add_argument('date', nargs='?', default=None, help='UT date [today] (any reasonable format)')
    parser.add_argument('-e', '--eavesdrop', action='store_true', help='Show eavesdropping candidates')
    parser.add_argument('--extras', action='store_true', help='Show extra precision & events')
    parser.add_argument('--loglevel', type=str, default='info', choices=['debug', 'info', 'warning', 'error'])
    parser.add_argument('-s', '--site', action='store', default=None, help='Manually set the Gemini site (MK,CP)')
    parser.add_argument('-u', '--ut', action='store_true', help='Show times in UTC')
    return parser

"""
if __name__ == '__main__':
    parser = create_parser()
    args = parser.parse_args()
    main(args)
"""
