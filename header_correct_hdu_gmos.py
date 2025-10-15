from astropy.io import fits
import sys
import glob
import re
import datetime
import operator
import gempyops.gemlib   as gemlib
import gempyops.pystdlib as pystdlib
from astropy.io import fits
import argparse
from datetime import datetime

DATA_DIR = gemlib.dir_wiki()
GEMSITE  = gemlib.gemsite()
TODAY    = gemlib._get_utcdate()

def main(args):

    if len(args) < 1:
        print('Required parameters:')
        print('YYYYMMDD_inicial YYYYMMDD_final')
        return

    try:
        datetime.strptime(args[1], '%Y%m%d')
        if len(args) == 3:
            datetime.strptime(args[2], '%Y%m%d')

    except ValueError:
        print('Invalid date format. Enter YYYYMMDD_initial YYYYMMDD_final')
        return

    date_ini = int(args[1])
    if len(args) == 3:
        date_final = int(args[2])
    else:
        date_final = date_ini


    file_list = [] 
    for date in range(date_ini, date_final+1):

        datemask = DATA_DIR + GEMSITE + str(date) + 'S*.fits' 
        file_list+=glob.glob(datemask)
    
    for file_path in file_list:

    
        fits_file = fits.open(file_path, mode='update')

        try:
            header = fits_file[0].header
            if not 'GMOS-S' in header['INSTRUME']:
               continue

            detid = header['DETID']
             
            x = detid.split('-')
            if x[1] == '39':
                
                detid = detid.replace('-39','')
                header.set('DETID', detid)

            if detid[-1] == 'k':
                header['DETID'] = detid + '-1'



            fits_file.flush()
            for hdu in range(1,5):
                header = fits_file[hdu].header


           
                ccdname = header['CCDNAME']
                x = ccdname.split('-')
                if x[1] == '39':
                    ccdname = ccdname.replace('-39','')
                    header['CCDNAME'] = ccdname

             
                ampname = header['AMPNAME']
                x = ampname.split('-')
                if x[1] == '39':
                    ampname = ampname.replace('-39','')
                    header['AMPNAME'] = ampname

             
            fits_file.flush()
            fits_file.close()

        except IndexError as ie:
            pass
        except Exception as e:
            print(e)
            print(file_path)
            fits_file.close()

    print('Yey! You changed all the wrong keywords')

main(sys.argv)
