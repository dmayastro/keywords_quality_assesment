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

#dir_wiki = '/net/cpostonfs-nv1/dataflow/'
DATA_DIR = gemlib.dir_wiki()
GEMSITE  = gemlib.gemsite()
TODAY    = gemlib._get_utcdate()


#KEYWORDLIST = ["MASKID", "MASKNAME", "MASKTYPE"]

#If the user want a different order to show variables in the output
#def compare(data):
#    return data[0][0]

def main(args):

    #..............................................daniel block
    verbose = False

    
    ini = int(args[1])
    fim = int(args[2])

    correct = True
    if len(args) == 4:
        if args[3] == 'check':
            correct = False

    listaarquivos = []

    for date in range(ini, fim+1):
     #   listaarquivos.append(str(date))

    #..............................................

        datemask = DATA_DIR + GEMSITE + str(date) + 'S*.fits'

        listaarquivos+=glob.glob(datemask)
    listaarquivos.sort()
    #print (listaarquivos)

    file_list = listaarquivos
    file_list = [DATA_DIR + GEMSITE + '20240828S0018.fits']

    ctype_out=[]
    exptime_out_day=[]
    exptime_out_night=[]
    undefined_out = []
    dark12=[]
    error_out=[]
    date_obs_out = []

    #The block below test if the file can be accessed in dataflow.
    if len(file_list) == 0:
        print("ERROR: Could not access any files.")

    for file in file_list:
        
        imgname = file[file.rfind("/")+1 : file.rfind(".")]
        try:
            hdr0 = fits.getheader(file, 0)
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

        try:

            instrume = pystdlib.keyword(hdr0, 'INSTRUME').strip()
        except:
            print(file)
            return

        if instrume == 'GHOST':
            exptime = pystdlib.keyword(hdr1, 'EXPTIME')
            utstart = pystdlib.keyword(hdr1, 'UTSTART')
            utend = pystdlib.keyword(hdr1, 'UTEND')

        else:   

            #if (UTEND - UTSTART - 8.) = EXPTIME +/- 1, PASS, else...
            exptime = pystdlib.keyword(hdr0, 'EXPTIME')
            utstart = pystdlib.keyword(hdr0, 'UTSTART')
            utend = pystdlib.keyword(hdr0, 'UTEND')

        tollerance = datetime.timedelta(seconds=13)

        #kws = hdr.keys()
        #print(list(kws))

        obstype = pystdlib.keyword(hdr0, 'OBSTYPE')
        if obstype == "":
            obstype = "Empty entry for OBSTYPE"
        ctype1 = pystdlib.keyword(hdr1, 'CTYPE1')
        ctype2 = pystdlib.keyword(hdr1, 'CTYPE2')


        fits_file = fits.open(file, mode='update')
        header1 = fits_file[1].header
        if ctype1.count("?") > 0:

            new_ctype1 = 'RA---TAN'
            if correct:
                ctype_out.append(instrume + " " + imgname + ' had the keyword CTYPE1 corrupted:' + ctype1 + 'Now it is ' + new_ctype1)
                header1['CTYPE1'] = new_ctype1
            else:
                ctype_out.append(instrume + " " + imgname + ' has the keyword CTYPE1 corrupted:' + ctype1)


        elif ctype2.count("?") > 0:

            new_ctype2 = 'DEC--TAN'
            if correct:
                ctype_out.append(instrume + " " + imgname + ' had the keyword CTYPE2 corrupted:' + ctype2 + 'Now it is ' + new_ctype2)
                header1['CTYPE2'] = new_ctype2
            else:
                ctype_out.append(instrume + " " + imgname + ' has the keyword CTYPE2 corrupted:' + ctype2)

        

        #if ctype1 != "RA---TAN":
        #    ctype_out.append(imgname + ' has the keyword CTYPE1 corrupted:' + ctype1)
        #    continue
        #elif ctype2 != "DEC--TAN":
        #    ctype_out.append(imgname + ' has the keyword CTYPE2 corrupted:' + ctype2)
        #    continue


        #if obstype != 'DARK' and obstype != 'FLAT':
        #    continue
        if instrume == 'F2':

            
            readout_time = datetime.timedelta(seconds=20)

        elif instrume == "GMOS-S":
            #continue
            readout_time = datetime.timedelta(seconds=0)

        elif instrume == "GHOST":
            #continue
            readout_time = datetime.timedelta(seconds=10)

        #elif instrume == "GSAOI":
            
        #    readout_time = datetime.timedelta(seconds=10)


        else:
        	continue
        #print(exptime)


        ###Block that look for ERRORS:###
        error = None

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
            comments = hdr0["COMMENT"]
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


        #diff_time = (utend - utstart -readout_time)
        utstart = datetime.timedelta(hours=utstart.hour, minutes=utstart.minute, seconds=utstart.second)
        utend = datetime.timedelta(hours=utend.hour, minutes=utend.minute, seconds=utend.second)
        if utstart == utend:
            diff_time = datetime.timedelta(0)
        else:
            diff_time = utend-utstart-readout_time if utstart<utend else abs(datetime.timedelta(hours=24) - utstart) + utend - readout_time
        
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

        date_obs = pystdlib.keyword(hdr0, 'DATE-OBS').replace('-','')
        date = file[-18:-10]
        new_date = date[0:-4]+'-'+date[-4:-2]+'-'+date[-2:]
        header0 = fits_file[0].header
    
        tollerance = datetime.datetime.strptime(date_obs, "%Y%m%d")
        date_object_sum = tollerance + datetime.timedelta(days=1)
        date_string = date_object_sum.strftime("%Y%m%d")
                
        if date_obs != date and date_string != date:
            obstype = pystdlib.keyword(hdr0, 'OBSTYPE')
            if correct:
                date_obs_out.append(imgname + ' had the keyword DATE-OBS corrupted: ' + date_obs + '.' + ' It is now ' + date + ' - OBSTYPE: ' + obstype)
                header0['DATE-OBS'] = new_date
                
            else:
                date_obs_out.append(imgname + ' has the keyword DATE-OBS corrupted: ' + date_obs + '.' + ' It should be ' + date + ' - OBSTYPE: ' + obstype)


        fits_file.flush()
        fits_file.close()

    ctype_out.sort()
    error_out.sort()
    dark12.sort()
    exptime_out_day.sort()
    exptime_out_night.sort()
    exptime_out = ["\nDay_time:\n"] + exptime_out_day + ["\nNight_time:\n"] + exptime_out_night
    print(*undefined_out, sep="\n")
    print('List for keyword CTYPE:')
    print(*ctype_out, sep="\n")
    print('------------------------------------------------------------')
    print('List for keyword EXPTIME:')
    print(*exptime_out, sep="\n")
    print(*dark12, sep="\n")
    print(*error_out, sep="\n")
    print('------------------------------------------------------------')
    print('List for keyword DATE-OBS:')
    print(*date_obs_out, sep="\n")

    print(time_day_night())

    file_name = "output_scheck_test_" + args[1] + "-" + args[2] + ".txt"  
    #file_name = "output_scheck_test_" + str(ini) + "-" + str(fim) + ".txt"  
    f = open(file_name, "w")
    for s in undefined_out:
        f.writelines(str(s) + "\n\n")
    f.writelines('List for keyword CTYPE:' + "\n")
    for s in ctype_out:
        f.writelines(str(s) + "\n\n")
    f.writelines('------------------------------------------------------------')
    f.writelines('List for keyword EXPTIME:' + "\n")
    for s in exptime_out:
        f.writelines(str(s) + "\n\n")
    for s in dark12:
        f.writelines(str(s) + "\n\n")
    for s in error_out:
        f.writelines(str(s) + "\n\n")
    f.writelines('------------------------------------------------------------')
    f.writelines('List for keyword DATE-OBS:' + "\n")
    for s in date_obs_out:
        f.writelines(str(s) + "\n\n")
    f.writelines(time_day_night())
    f.close()

#revisar qual o tempo de leitura, se é 8 seg mesmo.




if __name__ == "__main__":
    main(sys.argv)


