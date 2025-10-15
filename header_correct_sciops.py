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

    if len(args) < 5:
        print('Required parameters:')
        print('YYYYMMDD   #first_file   #last_file   KEYWORD   corrected_value #HDU')
        return

    date = "S"+args[1]+"S"
    start_n = int(args[2])
    end_n = int(args[3])
    kword = args[4]
    value = args[5]
    hdu = args[6]

    datemask = DATA_DIR + GEMSITE + args[1] + 'S*.fits' 

    file_list = []
    listaarquivos=glob.glob(datemask)
    #print(listaarquivos)

    for i in range(start_n, end_n+1):
        number = "%04d"%i
        for arquivo in listaarquivos:
            if number in arquivo:
                file_list.append(arquivo)

    file_list.sort() 
    #print(file_list)
    #return

    if value.isnumeric():
        value = int(value)
    else:

        try:
            value = float(value)
        except ValueError:
            pass

    
    for file_path in file_list:

    
        fits_file = fits.open(file_path, mode='update')
        header = fits_file[hdu].header
        try:
            v = header[kword]
            header[kword] = value
            fits_file.flush()
            fits_file.close()
   
        except:
            print(kword, 'not found')
            fits_file.close()

main(sys.argv)