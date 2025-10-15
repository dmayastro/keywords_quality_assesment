#!/usr/bin/env python3

"""scheck.py - "Sanity Check"

It is intended to run in telops/dataproc interactively, by DaM or Day SOS to check 
header keyword values are within spec.

TBD
----

"""
import warnings
warnings.filterwarnings("ignore")

import sys
import glob
import re
import datetime
import operator
import gempyops.gemlib   as gemlib
import gempyops.pystdlib as pystdlib
from astropy.io import fits
import argparse
from time_day_night_for_scheck_test import time_day_night

__version__ = "20230609"
__author__  = "dmay"

DATA_DIR = gemlib.dir_wiki()
GEMSITE  = gemlib.gemsite()
TODAY    = gemlib._get_utcdate()



#KEYWORDLIST = ["MASKID", "MASKNAME", "MASKTYPE"]

#If the user want a different order to show variables in the output
#def compare(data):
#    return data[0][0]

def main(date=TODAY):

    if not re.match('^[0-9]{8}$', date):
        print("usage: scheck.py <date>")
        sys.exit(1)

    print("Performing checks for CTYPE and EXPTIME for %s...\n" % date)
    
    datemask = DATA_DIR + GEMSITE + date + 'S*.fits'    

    #..............................................daniel block
    verbose = False

    """
    ini = int(args[1])
    fim = int(args[2])

    
    listaarquivos = []
    for date in range(ini, fim+1):
     #   listaarquivos.append(str(date))

    #..............................................

        datemask = DATA_DIR + GEMSITE + str(date) + 'S*.fits'
    """ 
    listaarquivos = []
    listaarquivos+=glob.glob(datemask)
    listaarquivos.sort()
    #print (listaarquivos)

    file_list = listaarquivos  

    ctype_out=[]
    exptime_out_day=[]
    exptime_out_night=[]
    undefined_out = []
    dark12=[]
    error_out=[]

    #The block below test if the file can be accessed in dataflow.
    if len(file_list) == 0:
        print("ERROR: Could not access any files.")


    for file in file_list:
        imgname = file[file.rfind("/")+1 : file.rfind(".")]
        try:
            hdr = fits.getheader(file, 0)
            hdr1 = fits.getheader(file, 1)

        except:
            print("Unable to open %s" % imgname)
            error_out.append(["Unable to open %s" % imgname])
            continue


        day_time, night_time = time_day_night(imgname[1:9])
        day_time = datetime.timedelta(hours=int(day_time[:2]),minutes=int(day_time[3:5]))
        night_time = datetime.timedelta(hours=int(night_time[:2]),minutes=int(night_time[3:5]))
        """
        ssa = pystdlib.keyword(hdr, 'SSA')
        if ssa !='Chavez':
            print ('-------')
            print (file)
            print ('SSA=' ,ssa)
            print (type(ssa))

        """
       
        #for keyword in KEYWORDLIST:
        #    data = str(pystdlib.keyword(hdr, keyword))
        #    if data.count("?") > 0:
        #        undefined_out.append("Keyword " + keyword + " in " + imgname + " is undefined")


        #if (UTEND - UTSTART - 8.) = EXPTIME +/- 1, PASS, else...
        exptime = pystdlib.keyword(hdr, 'EXPTIME')
        utstart = pystdlib.keyword(hdr, 'UTSTART')
        utend = pystdlib.keyword(hdr, 'UTEND')
        tollerance = datetime.timedelta(seconds=13)

        try:

            instrume = pystdlib.keyword(hdr, 'INSTRUME').split()[0]
        except:
            print(file)
            return

        obstype = pystdlib.keyword(hdr, 'OBSTYPE')
        if obstype == "":
            obstype = "Empty entry for OBSTYPE"
        ctype1 = pystdlib.keyword(hdr1, 'CTYPE1')
        ctype2 = pystdlib.keyword(hdr1, 'CTYPE2')


        if ctype1.count("?") > 0:
            ctype_out.append(instrume + " " + imgname + ' has the keyword CTYPE1 corrupted:' + ctype1)
            #continue
        elif ctype2.count("?") > 0:
            ctype_out.append(instrume + " " + imgname + ' has the keyword CTYPE2 corrupted:' + ctype2)
            #continue

        #if ctype1 != "RA---TAN":
        #    ctype_out.append(imgname + ' has the keyword CTYPE1 corrupted:' + ctype1)
        #    continue
        #elif ctype2 != "DEC--TAN":
        #    ctype_out.append(imgname + ' has the keyword CTYPE2 corrupted:' + ctype2)
        #    continue


        #if obstype != 'DARK' and obstype != 'FLAT':
        #    continue
        if instrume == 'F2':

            
            readout_time = datetime.timedelta(seconds=8)

        elif instrume == "GMOS-S":
            #continue
            readout_time = datetime.timedelta(seconds=0)
        else:
        	continue
        #print(exptime)


        error = None

        ###Block that look for ERRORS:###
        try:

            exptime = datetime.timedelta(seconds=int(exptime))
            utstart = datetime.datetime.strptime(utstart.split('.')[0], '%H:%M:%S')#.timestamp()
            utend = datetime.datetime.strptime(utend.split('.')[0], '%H:%M:%S')#.timestamp()
        except ValueError:
            if utend == "Get Timed Out?":
                error =  "ERROR: keyword UTEND with 'Get Timed Out?'"
            else:
                keyword = ""
                if utstart == "null":
                    keyword += "utstart "
                if utend == "null":
                    keyword += "utend "
                error = keyword + "= null"

        if error == None:
            comments = hdr["COMMENT"]
            for comment in comments:
                if "BAD" in comment:
                    error = "ERROR: keyword COMMENT BAD found between UTSTART and UTEND."
                    

        if error != None:
            error_out.append([instrume, obstype, imgname + ' keyword EXPTIME = ' + str(exptime) + ' ' + error])
            continue

        """
        #There is no keyword with this name, but the block can be used to detect strange keywords
        comment_bad = False
        kws = list(hdr.keys())
        for kw in kws:
            print(kw)
            if kw.find("COMMENT BAD") >= 0:
                error.append([instrume, obstype, imgname + ' keyword EXPTIME = ' + str(exptime) + ', ' + "ERROR: keyword COMMENT BAD found between UTSTART and UTEND."])
                comment_bad = True
                break
        if comment_bad:
            continue
        """

        utstart = datetime.timedelta(hours=utstart.hour, minutes=utstart.minute, seconds=utstart.second)
        utend = datetime.timedelta(hours=utend.hour, minutes=utend.minute, seconds=utend.second)
        if utstart == utend:
            diff_time = datetime.timedelta(0)
        else:
            diff_time = utend-utstart-readout_time if utstart<utend else abs(datetime.timedelta(hours=24) - utstart) + utend -readout_time
        
        """
        if diff_time == datetime.timedelta(seconds=1) and exptime != datetime.timedelta(seconds=1):
            error = "Time count ERROR: UTEND - UTSTART = 1 sec"
            error_out.append([instrume, obstype, imgname + ' keyword EXPTIME = ' + str(exptime) + ' ' + error])
            continue
        """
  

        if not (diff_time -tollerance) <= exptime <= (diff_time +tollerance):
            message = imgname + ' keyword EXPTIME = ' + str(exptime) + ' but the real difference is ' + str(diff_time)
            #exptime_out.append([obstype, s])
            #The line bellow displays the evaluation of line 126 because the readout time can be larger than 8 seconds:
            #exptime_out.append(str(diff_time -tollerance) + '<=' + str(exptime) + '<=' + str(diff_time +tollerance))
            diff_final = diff_time - exptime


            if diff_final < datetime.timedelta(seconds=0):
                signal = ""
            else:
                signal = "-"
            diff_final = abs(diff_final)
            if diff_time < exptime:
                message2 = 'Bigger than expected by ' + signal + str(diff_final)
            else:
                message2 = 'Smaller than expected by ' + signal + str(diff_final)                


            if instrume == "F2" and obstype == "DARK" and exptime == datetime.timedelta(seconds=12):
                dark12.append([instrume, obstype, message, message2])
            else:
            #    utstart = datetime.timedelta(hours=utstart.hour, minutes=utstart.minute, seconds=utstart.second)
                if day_time < utstart < night_time:
                    exptime_out_day.append([instrume, obstype, message, message2])
                else:
                    exptime_out_night.append([instrume, obstype, message, message2])


            #if exptime == datetime.timedelta(seconds=120):
            #    exptime_out.append(file + ' should have exposure time of 3s ' + str(diff_time))
            #else:
            #    exptime_out.append(file + ' should have exposure time of 120s ' + str(diff_time))
    
    #see line 31
    #exptime_out.sort(key=compare)
    ctype_out.sort()
    error_out.sort()
    dark12.sort()
    exptime_out_day.sort()
    exptime_out_night.sort()
    exptime_out = ["\nDay_time:\n"] + exptime_out_day + ["\nNight_time:\n"] + exptime_out_night
    print(*undefined_out, sep="\n")
    print(*ctype_out, sep="\n")
    print(*exptime_out, sep="\n")
    print(*dark12, sep="\n")
    print(*error_out, sep="\n")
"""
    print(time_day_night())

    file_name = "output_scheck_test_" + args[1] + "-" + args[2] + ".txt"    
    f = open(file_name, "w")
    for s in undefined_out:
        f.writelines(str(s) + "\n\n")
    for s in ctype_out:
        f.writelines(str(s) + "\n\n")
    for s in exptime_out:
        f.writelines(str(s) + "\n\n")
    for s in dark12:
        f.writelines(str(s) + "\n\n")
    for s in error_out:
        f.writelines(str(s) + "\n\n")
    f.close()
"""
#revisar qual o tempo de leitura, se é 8 seg mesmo.

def create_parser():
    prog        = r"""scheck_test.py"""
    usage       = r"""scheck_test.py [date]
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


