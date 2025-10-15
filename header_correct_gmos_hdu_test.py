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

DATA_DIR = gemlib.dir_wiki()
GEMSITE  = gemlib.gemsite()
TODAY    = gemlib._get_utcdate()

def main(args):

    

    if len(args) < 3:
        print('Required parameters:')
        print('YYYYMMDD_inicial YYYYMMDD_final')
        return

    date_ini = int(args[1])
    date_final = int(args[2])

    file_list = []
    for date in range(date_ini, date_final+1):

        datemask = DATA_DIR + GEMSITE + str(date) + 'S*.fits' 
        file_list+=glob.glob(datemask)

    file_list = ['/net/cpostonfs-nv1/dataflow/S20231217S0079.fits']
    
    for file_path in file_list:

    
        fits_file = fits.open(file_path, mode='update')

        try:
            header = fits_file[0].header


            if 'GMOS' not in header['INSTRUME']:
                continue


            detid = header['DETID']
            x = detid.split('-')
            print(detid)
            if x[1] == '39':
                detid = detid.replace('-39','')
                header['DETID'] = detid
                fits_file.flush()


            if detid[-1] == 'k':
                header['DETID'] = detid + '-1'
                fits_file.flush()

            print(detid)

            for hdu in range(1,4):
                header = fits_file[hdu].header


           
                ccdname = header['CCDNAME']
                x = ccdname.split('-')
                print(ccdname)
                if x[1] == '39':
                    ccdname = ccdname.replace('-39','')
                    header['CCDNAME'] = ccdname
                    fits_file.flush()
                print(ccdname)

                ampname = header['AMPNAME']
                x = ampname.split('-')
                print(ampname)
                if x[1] == '39':
                    ampname = ampname.replace('-39','')
                    header['AMPNAME'] = ampname
                    fits_file.flush()
                print(ampname)

            fits_file.flush()
            fits_file.close()

   
        except IndexError:
            print('HDU', hdu, 'not found')
            fits_file.close()

main(sys.argv)