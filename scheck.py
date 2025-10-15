#!/usr/bin/env python3

"""scheck.py - "Sanity Check"

It is intended to run in telops/dataproc interactively, by DaM or Day SOS to check 
header keyword values are within spec.

TBD
----


ChangeLog
-----------
stonfs-nv1/dataflow/
- 20160301:    added check for GNIRS acq mirror
- 20170918:    disabled pre-imaging output (unless verbose = True)
- 20180316:    updated pyfits import for AstroConda
- 20181010:    case-insensitive checks for "invalid" keywords
- 20210920:    able to tell 180 degree flip for gmos slit, not mark as bad -tjr
- 20210930:    Also list program number along with file name -tjr
- 20221024: PM Applied template. Moved to py3
"""

import sys
import glob
import re
import datetime
import operator
import gempyops.gemlib   as gemlib
import gempyops.pystdlib as pystdlib
from astropy.io import fits
import argparse

__version__ = "20221024"
__author__  = "mhoenig/asmith/trudyk/pmartin"

DATA_DIR = gemlib.dir_wiki()
GEMSITE  = gemlib.gemsite()
TODAY    = gemlib._get_utcdate()


def main(date=TODAY):

    if not re.match('^[0-9]{8}$', date):
        print("usage: scheck.py <date>")
        sys.exit(1)

    print("Performing sanity check for %s...\n" % date)
    
    datemask = DATA_DIR + GEMSITE + date + 'S*.fits'
    verbose = False
    
    file_list = glob.glob(datemask)
    file_list.sort()  
    
    raws = 'RAWIQ', 'RAWCC', 'RAWWV', 'RAWBG'
    counter  = 0
    fliplist = []
    bafflist = []
    klist    = []
    reqlist  = []
    masklist = []
    wfslist  = []
    junks    = []
    prelist  = []
    lnrslist = []
    datadic  = {}

#.....................................................................................................
    #line added by daniel_may. For DATE-OBS in GHOST different HDUs
    for file in file_list:
        imgname = file[file.rfind("/")+1 : file.rfind(".")]
       
        hdrs = []
        indexes = [1,2,3,8]
        try:
            for i in indexes:
                hdrs.append(fits.getheader(file, i))

        except:
            print("Unable to open %s" % imgname)
            continue
        instrume = pystdlib.keyword(hdr1, 'INSTRUME').strip()
        if instrume == 'GHOST':
            for hdr in hdrs:
                date  = pystdlib.keyword(hdr, 'DATE-OBS' )
                obsid = pystdlib.keyword(hdr, 'OBSID')
                if obsid != '':
                    if date == '':
                        klist.append('%s: missing DATE-OBS keyword in HDU %d' % (extended_image_name,i)
#.....................................................................................................



    for file in file_list:
        imgname = file[file.rfind("/")+1 : file.rfind(".")]
        try:
            hdr = fits.getheader(file, 0)
        except:
            print("Unable to open %s" % imgname)
            continue
        
        data_label=pystdlib.keyword(hdr,'DATALAB')
        if data_label:
            extended_image_name=imgname+"("+data_label+")"
        else:
            extended_image_name=imgname+"(no data label)"
            
        if (verbose): print('%s' % imgname)
        # essential header keywords
        instrume = pystdlib.keyword(hdr, 'INSTRUME')
        gemprgid = pystdlib.keyword(hdr, 'GEMPRGID')
        obj      = pystdlib.keyword(hdr, 'OBJECT'  )
        obsclass = pystdlib.keyword(hdr, 'OBSCLASS')
        obstype  = pystdlib.keyword(hdr, 'OBSTYPE' )
    
        # NIFS flip mirror
        if instrume == 'NIFS':
            flip = pystdlib.keyword(hdr, 'FLIP')
            if flip.upper() == 'INVALID':
                fliplist.append('%s: NIFS FLIP keyword is %s' % (extended_image_name, flip))
    
        # baffles - GMOS...
        m2baffle = pystdlib.keyword(hdr, 'M2BAFFLE')
        if instrume == 'GMOS-N'  or instrume == 'GMOS-S':
            if obsclass == 'science' or obsclass == 'partnerCal' or obj == 'Twilight':
                if m2baffle != 'VISIBLE':
                    bafflist.append('%s (GMOS %s): M2BAFFLE is %s (should be VISIBLE)' % (extended_image_name, obsclass, m2baffle))
        # ...and GNIRS
        elif instrume == 'GNIRS':
            camera = pystdlib.keyword(hdr, 'CAMERA')
            if camera == 'ShortRed_G5539' or camera == 'LongRed_G5543':
                if m2baffle != 'RETRACTED' and re.search('GN-CAL|GN-ENG', gemprgid) == None and obstype != 'DARK':
                    if camera == 'ShortRed_G5539': camera = "short red"
                    if camera == 'LongRed_G5543': camera = "long red"
                    bafflist.append('%s (GNIRS %s camera): M2BAFFLE is %s (should be RETRACTED)' % (extended_image_name, camera, m2baffle))

        # missing date
        if instrume.strip() != 'GHOST': #line added by daniel_may
            date  = pystdlib.keyword(hdr, 'DATE-OBS' )
            obsid = pystdlib.keyword(hdr, 'OBSID')
            if obsid != '':
                if date == '':
                    klist.append('%s: missing DATE-OBS keyword' % extended_image_name)
    
        # missing observer names
        if obsclass != 'dayCal' and obsid != '' and re.match('^GN-CAL|^GN-ENG|^GN-GNIRS-Eng', obsid) == None:
            observer = pystdlib.keyword(hdr, 'OBSERVER').lstrip()
            ssa = pystdlib.keyword(hdr, 'SSA').lstrip()
            if observer == '' or observer == 'observer':
                klist.append('%s: missing OBSERVER keyword' % extended_image_name)
            if ssa == '' or ssa == 'ssa':
                klist.append('%s: missing SSA keyword' % extended_image_name)
    
        # inconsistent mask info
        if instrume == 'GMOS-N'  or instrume == 'GMOS-S':
            maskname = pystdlib.keyword(hdr, 'MASKNAME')
            masktyp = pystdlib.keyword(hdr, 'MASKTYP')
            if re.search('IFU', maskname) and masktyp != -1:
                masklist.append('%s: MASKNAME (%s) doesn\'t match MASKTYP (%s)' % (extended_image_name, maskname, masktyp))

        # GMOS OI parked for twilight flats?
        if instrume == 'GMOS-N'  or instrume == 'GMOS-S':
            if obj == 'Twilight':
                oiwfs_st = pystdlib.keyword(hdr, 'OIWFS_ST')
                if oiwfs_st != 'parked':
                    wfslist.append('OIWFS %s for twilight flat %s (should be parked)' % (oiwfs_st, extended_image_name))

        # misspelled header keywords
        datalab = pystdlib.keyword(hdr, 'DATALAB')
        wrongs = 0
        for raw in raws:
            rawval = pystdlib.keyword(hdr, raw)
            # now check for allowed values
            if raw == 'RAWIQ':
                permit = '20-percentile', '70-percentile', '85-percentile', 'Any', 'UNKNOWN'
            if raw == 'RAWCC':
                permit = '50-percentile', '70-percentile', '80-percentile', 'Any', 'UNKNOWN'
            if raw == 'RAWWV':
                permit = '20-percentile', '50-percentile', '80-percentile', 'Any', 'UNKNOWN'
            if raw == 'RAWBG':
                permit = '20-percentile', '50-percentile', '80-percentile', 'Any', 'UNKNOWN'
            if rawval not in permit:
                wrongs += 1
                if rawval == '' and datalab == '':
                    if imgname not in junks:
                        klist.append('%s: corrupt header?' % extended_image_name)
                        junks.append(imgname)
                else:
                    klist.append('%s: invalid %s = %s' % (extended_image_name, raw, rawval))

        # REQ conditions
        # airmass
        reqminam = pystdlib.keyword(hdr, 'REQMINAM')
        reqmaxam = pystdlib.keyword(hdr, 'REQMAXAM')
        # check the constraints are actually in the header
        if reqminam != '' or reqmaxam != '':
            amstart = pystdlib.keyword(hdr, 'AMSTART')
            amend   = pystdlib.keyword(hdr, 'AMEND')
            airmass = pystdlib.keyword(hdr, 'AIRMASS')
            minam = min(amstart, amend)
            maxam = max(amstart, amend)
            if minam < reqminam or maxam > reqmaxam:
                reqlist.append('%s: req. airmass %s - %s, actual airmass %s - %s (mean %s)' % (extended_image_name, reqminam, reqmaxam, amstart, amend, airmass))
        # hour angle
        reqminha = pystdlib.keyword(hdr, 'REQMINHA')
        reqmaxha = pystdlib.keyword(hdr, 'REQMAXHA')
        if reqminha != '' or reqmaxha != '':
            ha = pystdlib.keyword(hdr, 'HA')
            had = gemlib.sex_to_dec(ha)
            if had < reqminha or had > reqmaxha:
                reqlist.append('%s: req. hour angle %s - %s, actual hour angle %.3f' % (extended_image_name, reqminha, reqmaxha, had))

        # pre-imaging
        if instrume == 'GMOS-N'  or instrume == 'GMOS-S':
            preimage = pystdlib.keyword(hdr, 'PREIMAGE')
            if preimage == True: 
                prelist.append("%s: %s" % (extended_image_name, datalab))

        # check parallactic angle for specphots
        # list of GN & GS specphots as of 03/2012 (from gacq.cl)
        specphots = ('BD+28 4211', 'CD-32 9927', 'CD-34 241', 'EG131', 'EG21', 'EG274', 'EG274 - TYCHO2', 'Feige110', 'Feige34', 'Feige56',
         'Feige66', 'G158-100', 'G191B2B', 'GD108', 'H600', 'HZ44', 'Hiltner600', 'LTT 377', 'LTT1020', 'LTT1788', 'LTT2415', 'LTT2915',
         'LTT3218', 'LTT3864', 'LTT4364', 'LTT4816', 'LTT6248', 'LTT7379', 'LTT7987', 'LTT9239', 'LTT9491', 'VMa2', 'Wolf1346')
        maxdiff = 5
        if instrume == 'GMOS-N' or instrume == 'GMOS-S':
            if obj in specphots and obsclass not in ('acq', 'acqCal') and not re.search('IFU', maskname):
                ha = pystdlib.keyword(hdr, 'HA')
                had = gemlib.sex_to_dec(ha)
                dec = pystdlib.keyword(hdr, 'DEC')
                lat, long, elev = gemlib.location()
                parangle = gemlib.parangle(had, dec)
                pa = pystdlib.keyword(hdr, 'PA')
                diff = abs(pa - parangle)
                if diff > 180:
                    diff180 = diff - 180
                    if diff180 > maxdiff:
                        reqlist.append('%s: diff. between parallactic angle (%.1f) and PA (%s) = %.1f (%.1f)' % (extended_image_name, parangle, pa, diff, diff180))
                else:
                    if diff > maxdiff:
                        reqlist.append('%s: diff. between parallactic angle (%.1f) and PA (%s) = %.1f' % (extended_image_name, parangle, pa, diff))

        # LNRS = 0
        if instrume == 'GNIRS':
            lnrs = pystdlib.keyword(hdr, 'LNRS')
            if lnrs == 0: 
                klist.append('%s: LNRS = %s' % (extended_image_name, lnrs))

        # GNIRS acq mirror
        if instrume == 'GNIRS':
            acqmir = pystdlib.keyword(hdr, 'ACQMIR')
            if acqmir.upper() == 'INVALID':
                klist.append('%s: GNIRS ACQMIR keyword is %s' % (extended_image_name, acqmir))

        # add filename and data label to dictionary
        datadic[imgname] = datalab
    
        counter += 1
    
    # now find duplicate data labels
    # sort by data label:
    datadics = sorted( zip(datadic.keys(),datadic.values()) )
    #datadics = sorted(datadic.iteritems(), key=operator.itemgetter(1))
    dupes = []
    prev = ''
    for pair in datadics:
        curr = pair[1]
        if curr == prev and curr != '':
            dupes.append(curr)
        prev = curr
    dupes = set(dupes)
    
    # output results
    issues = False
    if len(fliplist) > 0:
        issues = True
        print('NIFS flip mirror check\n----------------------')
        for item in fliplist:
            print(item)
        print('')
    if len(bafflist) > 0:
        issues = True
        print('Baffle check\n------------')
        for item in bafflist:
            print(item)
        print('')
    if len(dupes) > 0:
        issues = True
        print('Data label check\n----------------')
        dupelist = []
        for dupe in dupes:
            dupelist = pystdlib.reverse_lookup(datadic, dupe)
            dupelist.sort()
            cnt = 1
            for dupeim in dupelist:
                if cnt < len(dupelist):
                    #print '%s,' % dupeim,
                    print(dupeim)
                else:
                    print(dupeim)
                cnt += 1
            print('dupe' )
        print('')
    if len(masklist) > 0:
        issues = True
        print('Mask keyword check\n------------------')
        for item in masklist:
            print(item)
        print('')
    if len(wfslist) > 0:
        issues = True
        print('WFS check\n---------')
        for item in wfslist:
            print(item)
        print('')
    if len(klist) > 0:
        issues = True
        print('Misc. keyword checks\n--------------------')
        for item in klist:
            print(item)
        print('')
    if len(reqlist) > 0:
        issues = True
        print('Observing conditions check\n--------------------------')
        for item in reqlist:
            print(item)
        print('')
    if len(prelist) > 0:
        if verbose:
            issues = True
            print('Pre-imaging\n-----------')
            for item in prelist:
                print(item)
            print('')
    if issues == False:
        print('No issues found (checked %d files).' % counter)
    else:
        print('Done (checked %d files).' % counter)

    
def create_parser():
    prog        = r"""scheck.py"""
    usage       = r"""scheck.py [date]
Date is input in YYYYMMDD format."""
    description = r"""Sanity Check"""
    epilog      = "Version: " + __version__
    
    parser = argparse.ArgumentParser(prog=prog, usage=usage, description=description, epilog=epilog)
    parser.add_argument('date',nargs='?', default=TODAY,
                        help="date in YYYYMMDD, default is today UTC")
    return parser


if __name__ == "__main__":
    parser = create_parser()
    args   = parser.parse_args()
    date = args.date

    main(date=date)
