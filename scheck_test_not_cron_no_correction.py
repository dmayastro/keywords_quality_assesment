#!/usr/bin/env python3

"""scheck.py - "Sanity Check"

It is intended to run in telops/dataproc interactively, by DaM or Day SOS to check 
header keyword values are within spec.

TBD
----

"""
from __future__ import print_function
import warnings
warnings.filterwarnings("ignore")

import subprocess
import os
import requests
from requests.exceptions import ConnectionError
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
import time
from time import strptime
from datetime import datetime, timedelta
import json
from functools import partial
import json
import gzip
import requests
import pdb
import traceback


__version__ = "20230609"
__author__  = "dmay"

#dir_wiki = '/net/cpostonfs-nv1/dataflow/'
DATA_DIR = gemlib.dir_wiki()
GEMSITE  = gemlib.gemsite()
TODAY    = gemlib._get_utcdate()
datalab  = None
gemprgid_set = set()
exptimes = {} 
file_names = {}
json_files =[]
instrumes = {}

def my_exception(t, value, traceback):
    print('Exception captured globally. DATALAB:', datalab)
    print(exptimes[datalab])
    traceback.print_exception(t,value,traceback)

sys.excepthook = my_exception


#KEYWORDLIST = ["MASKID", "MASKNAME", "MASKTYPE"]

#If the user want a different order to show variables in the output
#def compare(data):
#    return data[0][0]

SERVERNAME='fits'
NORTHPREF = 'N'
SOUTHPREF = 'S'
ISODATEFORMAT='%Y%m%d'

# Pick the Gemini API authorization cookie from the environment
# If it's not there, we get an empty string. This won't get you
# access to the archive, but at least the script won't crash.
GEM_AUTH = os.environ.get('GEMINI_API_AUTH', '')
cookies = {
    'gemini_api_authorization': GEM_AUTH
}


#...................................................
class ServerAccess(object):
    """
    Class that abstracts queries to the archive server
    """
    def __init__(self, host, port = '80'):
        self.server = '{}:{}'.format(host, port)
    def uri(self, *extra):
        return '/'.join(['http://{}'.format(self.server)] + list(extra))
    def summary(self, *selection):
        return requests.get(self.uri('jsonfilenames/present', *selection)).json()
    def batch_change(self, file_list, actions, reject_new):
        arguments = {'request': [{'filename': fn, 'values': actions, 'reject_new':reject_new} for fn in file_list],
                     'batch': False}
        return requests.post(self.uri('update_headers'),
                             json=arguments,
                             cookies=cookies)
def gemsite():
    """Returns ``[N|S]`` letters for the Gemini sites. 
    First, check if the ``GEMINI_SITE`` variable is defined in the environment. 
    If not, it selects the site based on the machine timezone"""
    site = None
    if 'GEMINI_SITE' in os.environ:
        if os.environ['GEMINI_SITE'] == 'MK':
            site = 'N'
        elif os.environ['GEMINI_SITE'] == 'CP':
            site = 'S'
    else:
        gn_zones = ['HST']
        # HST = Hawaii Standard Time
        gs_zones = ['CLT', 'CLST', 'GFT', '-03', '-04']
        if time.tzname[0] in gn_zones:
            site = 'N'
        elif time.tzname[0] in gs_zones:
            site = 'S'
    if site is None:
        raise SystemExit('Unable to determine Gemini site!')
    return site
def get_file_list_by_obsid(server, args):
    """
    Contacts the server asking for a list of files matching the provided
    observation id, and returns a tuple that information.
    """
    return tuple(info['name'] for info in server.summary('obsid='+args.obsid))
def get_file_list_by_date_and_number(server, args):
    """
    Returns a tuple with a list of files generated based on the provided numbers,
    date, and prefix.
    """
    pref = args.prefix or DEFAULTPREF
    filelist = server.summary(args.date)
    filelist = [entry['name'] for entry in filelist]
    return tuple(f for f in ['{}{}S{:04d}.fits'.format(pref, args.date, n) for n in args.filenums] if f in filelist)
def get_file_list(server, args):
    if args.obsid:
        return get_file_list_by_obsid(server, args)
    else:
        return get_file_list_by_date_and_number(server, args)
doc_simplified ="""
Usage examples for SOS purposes:
 {GREEN}fixHead.py 20160116 15,20,25 RAWIQ:70 qa:usable{RESET}
 {GREEN}fixHead.py 20160115 10-20,31,35-40 RAWIQ:any RAWWV:80 RAWCC:50{RESET}
That last one can also be written:
 {GREEN}fixHead.py 20160115 10-20,31,35-40 cond:iqany,wv80,cc50{RESET}
Specials:
  'cond' accepts up to 4 values separated by commas, like "iq70,bgany"
  'qa' accepts the values that you expect for QA, like "pass", "check",
       etc. The server will translate this to the proper values in the
       headers.
  For RAWBG/RAWCC/RAWIQ/RAWWV you can specify anything that contains a
  number (eg. RAWIQ:70, RAWWV:80-per). As long as it is a valid number,
  it will be completed to something proper, like '80-percentile'
You can skip the date (the current one will be used):
 {GREEN}fixHead.py 1-200 SSA:"John Smith"{RESET}
Type "fixHead.py -h" for a more thorough help message.
"""
def colorize(text):
    colors = {
         'RED': '1',
         'GREEN': '2',
         'YELLOW': '3',
         'MAGENTA': '5',
         'CYAN': '6',
         'RESET': None,
    }
    for (tag, code) in list(colors.items()):
        if tag is 'RESET':
            color = '\x1b[0m'
        else:
            color = '\x1b[3{0};1m'.format(code)
        text = text.replace('{' + tag + '}', color)
    return text
def usage(with_error = True, full = True):
    if full:
        print(__doc__)
    else:
        print(colorize(doc_simplified))
    sys.exit(1 if with_error else 0)
def expand_numbers(nums):
    groups = nums.split(',')
    rng = []
    for group in groups:
        if group.isdigit():
            n = int(group)
            rng.extend(list(range(n, n+1)))
        else:
            # If there are not exactly two elements in the range, this will raise a
            # ValueError
            n1, n2 = group.split('-')
            rng.extend(list(range(int(n1), int(n2)+1)))
    return rng
def today_hawaii():
    return datetime.utcnow().strftime(ISODATEFORMAT)
def yesterday():
    return (datetime.today() - timedelta(days = 1)).strftime(ISODATEFORMAT)
# This script has a complex argument parsing that is easier to do manually
# instead of using argparse
def parse_args(raw_args):
    class SetLimitError(Exception):
        pass
    class Args(object):
        def __new__(typ, *args, **kw):
            obj = object.__new__(typ)
            obj.__dict__['_{}__set_once'.format(typ.__name__)] = {}
            return obj
        def __init__(self, **defaults):
            for (attr, value) in list(defaults.items()):
                setattr(self, attr, value)
                self.__set_once[attr] = False
        def __setattr__(self, attr, value):
            try:
                if self.__set_once[attr]:
                    raise SetLimitError(attr)
                self.__set_once[attr] = True
            except KeyError:
                pass
            super(Args, self).__setattr__(attr, value)
        def __str__(self):
            return "Args({})".format(', '.join('{}={!r}'.format(k, getattr(self, k)) for k in sorted(self.__set_once)))
    if not raw_args:
        usage(full=False)
    args = Args(yes=False, show_list=False, ext=None,
                date=None, filenums=None, obsid=None,
                prefix=None, pairs=[],
                today=today_hawaii)
    # Just a shallow copy of the arguments
    rargs = raw_args[:]
    try:
        # First look for the options
        while rargs and rargs[0].startswith('-'):
            rarg = rargs.pop(0)
            if rarg in ('-h', '--help'):
                usage(with_error = False)
            elif rarg in ('-l', '--list'):
                args.show_list = True
            elif rarg == '-y':
                args.yes = True
            elif rarg == '-N':
                args.prefix = NORTHPREF
            elif rarg == '-S':
                args.prefix = SOUTHPREF
            elif rarg.startswith('--ext='):
                _, _, args.ext = rarg.partition('=')
            else:
                usage()
        narg = rargs.pop(0)
        if narg == 'obsid':
            args.obsid = rargs.pop(0)
        else:
            try:
                strptime(narg, ISODATEFORMAT)
                args.date = narg
                nums = rargs.pop(0)
            except ValueError:
                args.date = args.today()
                nums = narg
            args.filenums = expand_numbers(nums)
        # Process the remaining arguments
        for pair in rargs:
            kw, _, value = pair.partition(':')
            if _ != ':' or not value:
                usage()
            args.pairs.append((kw, value))
                
    except (SetLimitError, IndexError, ValueError):
        usage()
    if (not args.obsid and not args.filenums) or (not args.pairs and not args.show_list):
        usage()
    return args


class NotInRangeError(ValueError):
    def __init__(self, msg, valid):
        super(NotInRangeError, self).__init__(msg)
        self.valid = valid
def validate_raw(inp, accepted, keyw):
    if inp.lower() == 'any':
        return 'Any'
    elif inp.upper().startswith('UNK'):
        return 'UNKNOWN'
    else:
        for number in accepted:
            if str(number) in inp:
                return '{}-percentile'.format(number)
    raise NotInRangeError("{key} does not accept '{value}' as an input".format(key=keyw, value=inp),
            valid=tuple('{}-percentile'.format(x) for x in accepted) + ('Any', 'UNKNOWN'))
def validate_keyword(inp, accepted, keyw, trans=str):
    transformed_value = trans(inp)
    if transformed_value not in accepted:
        raise NotInRangeError("{key} does not accept '{value}' as an input".format(key=keyw, value=inp),
                valid=accepted)
    return transformed_value
valid_sets = {
        'qa': ('undefined', 'pass', 'usable', 'fail', 'check'),
        'RAWGEMQA': ('UNKNOWN', 'USABLE', 'BAD', 'CHECK'),
        'RAWPIREQ': ('UNKNOWN', 'YES', 'NO', 'CHECK')
        }


def map_actions(pairs):
    actions = {}
    gen = []
    for keyword, value in pairs:
        keyword = keyword.lower()
        if keyword == 'qa':
            actions['qa_state'] = validate_keyword(value, valid_sets['qa'], 'qa', trans=str.lower)
        elif keyword == 'cond':
            if value.find(',') == -1: 
                actions['raw_site'] = value
            else:   
                actions['raw_site'] = value.split(',')
          
        elif keyword == 'release':
            actions['release'] = value
        else:
            keyword = keyword.upper()
            if keyword == 'RAWIQ':
                value = validate_raw(value, (20, 70, 85), keyword)
            elif keyword == 'RAWCC':
                value = validate_raw(value, (50, 70, 80), keyword)
            elif keyword in ('RAWBG', 'RAWWV'):
                value = validate_raw(value, (20, 50, 80), keyword)
            elif keyword in ('RAWGEMQA', 'RAWPIREQ'):
                value = validate_keyword(value, valid_sets[keyword], keyword, trans=str.upper)
            gen.append((keyword.upper(), value))
    if gen:
        actions['generic'] = gen
    return actions


def perform_changes(sa, file_list, args):
    try:
        ret = sa.batch_change(file_list, map_actions(args.pairs), not args.yes)
    except ConnectionError:
        print("Cannot connect to the archive server", file=sys.stderr)
        return 1
    except NotInRangeError as e:
        print(colorize('{RED}{}{RESET}').format(str(e)), file=sys.stderr)
        print('Valid inputs are:', file=sys.stderr)
        for vi in e.valid:
            print(colorize('   {GREEN}{}{RESET}').format(vi), file=sys.stderr)
        return 0
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 0
    if ret.status_code == 403:
        print("The access to the archive server has been forbidden for this script, or you do not have the auth cookie set in your environment.", file=sys.stderr)
        return 2
    for response in ret.json():
        if not response['result']:
            print('{}: {}'.format(response.get('id', 'UNKNOWN'), response['error']))
        else:
            print('{} modified successfully'.format(response['id']))
    return 0


def fixhead(arg):
    global DEFAULTPREF
    from pprint import pprint
    args = parse_args(arg)
    sa = ServerAccess(SERVERNAME)
    DEFAULTPREF = gemsite()
    try:
        file_list = get_file_list(sa, args)
        
    except ConnectionError:
        print("Cannot connect to the archive server", file=sys.stderr)
        #sys.exit(1)
    else:
        if args.show_list:
            print("The following files would be affected:")
            for fname in file_list:
               print("  " + fname)
        else:
            perform_changes(sa, file_list, args)

#...................................................

def search_sequences(dictionary,key='sequence'):

    sequences = [] 
    if key in dictionary:
        sequences.append(dictionary[key])

    for value in dictionary.values():
        if isinstance(value,dict):
            sequences.extend(search_sequences(value, key))

        elif isinstance(value,list):
            for item in value:
                if isinstance(item,dict):
                    sequences.extend(search_sequences(item,key))

    return sequences
#....................................................

def get_exptimes(progid, exptimes, instrume='DEFAULT', server='gs', path='.', overwrite=False):

    if progid in gemprgid_set:
        return

    file = f"{progid}.json.gz"
    server_url = {
        'sched': 'http://gnodbscheduler.hi.gemini.edu',
        'gs': 'http://gsodb.cl.gemini.edu',
        'gn': 'http://gnodb.hi.gemini.edu'
    }.get(server, '')

    if not server_url:
        raise ValueError("Servidor inválido. Use 'sched', 'gs' ou 'gn'.")

    filepath = os.path.join(path, file)

    # Lê o arquivo salvo se existir
    if not overwrite and os.path.exists(filepath):
        with gzip.open(filepath, 'rt', encoding='utf-8') as fin:
            data = json.load(fin)
    else:
        # Baixa o arquivo
        try:

            url = f"{server_url}:8442/programexport?id={progid}"
            response = requests.get(url)
            response.raise_for_status()
            data = response.json()
        except requests.exceptions.HTTPError as err:
            #error_out.append(['ERROR:', str(err)])
            # print(response.text) 
            return
           
 
        # Salva
        os.makedirs(path, exist_ok=True)
        with gzip.open(filepath, 'wt', encoding='utf-8') as fout:
            json.dump(data, fout)

            json_files.append(file)

    # Exptime extraction of all observations of a given program ID

    #basics = data['PROGRAM_BASIC']
    #for basic in basics:
    
    #   if 'OBSERVATION_BASIC' in basic:
    
    obslog = search_sequences(data,'obsLog')    

    for ol in obslog:
        for i in range(len(ol)):
            dl = ol[i]['label']
            fl = ol[i]['filename']
            file_names[dl] = fl

    sequences = search_sequences(data) # data['PROGRAM_BASIC'][basic].get('sequence',[]) 
        
    for i in range(len(sequences)):	
 
        for j in range(len(sequences[i])):

            try:

                datalabel = sequences[i][j]['observe:dataLabel']     
            
                _instrume = sequences[i][j]['instrument:instrument']

                instrumes[datalabel] = _instrume

                if _instrume == 'GHOST':
                    exptimes[datalabel] = [sequences[i][j]['observe:redExposureTime'], sequences[i][j]['observe:blueExposureTime']]

                else:
                    exptimes[datalabel] = sequences[i][j]['observe:exposureTime']

            except KeyError as e:
                pass

               
    gemprgid_set.add(progid)
#...........................................................................

def gmos_header_ccd(file_path):

    fits_file = fits.open(file_path, mode='update')
    imgname = file_path[file_path.rfind("/")+1 : file_path.rfind(".")]
    
    actions = []

    try:
        header = fits_file[0].header


        if 'GMOS' not in header['INSTRUME']:
            return

        detid = header['DETID']
        x = detid.split('-')
        if x[1] == '39':
            detid = detid.replace('-39','')
            header['DETID'] = detid
            actions.append(('DETID',detid))
           # fits_file.flush()

        
        if detid[-1] == 'k':
            header['DETID'] = detid + '-1'
            actions.append(('DETID',detid + '-1'))
           # fits_file.flush()
        
    except KeyError:
        pass        

    arguments_actions = []
    for ac in actions:
        print(ac[0],ac[1])
        arguments_actions += [ac[0] + ':' + ac[1]]
    arguments = [imgname[1:9], imgname[10:14]] + arguments_actions
    
    #if len(arguments) >= 3:
    #    fixhead(arguments)

    for hdu in range(1,12):
        try:

            header = fits_file[hdu].header

            ccdname = header['CCDNAME']
            x = ccdname.split('-')
            if x[1] == '39':
                ccdname = ccdname.replace('-39','')
                header['CCDNAME'] = ccdname
                actions.append(('CCDNAME',ccdname))
             #   fits_file.flush()

            ampname = header['AMPNAME']
            x = ampname.split('-')
            if x[1] == '39':
                ampname = ampname.replace('-39','')
                header['AMPNAME'] = ampname
                actions.append(('AMPNAME',ampname))
              #  fits_file.flush()

        except IndexError:
            pass
        except KeyError as ke:
            print(imgname, 'do not have hdu number' , hdu , 'Error:' , ke)

        arguments_actions = []
        for ac in actions:
            arguments_actions += [ac[0] + ':' + ac[1]]
        arguments = ['--ext=' + str(hdu), imgname[1:9], imgname[10:14]] + arguments_actions
        
       # if len(arguments) >= 3:
          #  fixhead(arguments)

    #fits_file.flush()
    #fits_file.close()


def getDSTvalue (now=None):
    
    #DST: daylight saving time for Chile
    #WT: winter time
    
    #print('NOW:',now)
    now = datetime.strptime(now,'%Y%m%d')
    year = now.year
    WT_start = datetime(year,4,6)
    WT_end = datetime(year,9,7)
    return 4 if WT_start <= now <= WT_end else 3

def progressBar(current,total,length=50):
    percent = current / total
    filled = int(length * percent)
    #bar = '\u2588' * filled + '-' * (length - filled)
    bar = 'X' * filled + '-' * (length - filled)
    sys.stdout.write(f'\r[{bar}] {percent:.1%}')
    sys.stdout.flush() 


ctype_out=[]
exptime_out_day=[]
exptime_out_night=[]
undefined_out = []
dark12=[]
error_out=[]
date_obs_out = []


def main(args):

    global ctype_out, error_out, dark12, exptime_out_day, exptime_out_night, datalab
   
    #print(DATA_DIR)
    #print(GEMSITE)

    verbose = False
    if len(args) > 1:
        print('Usage example for six days of checks: python3 scheck_test_not_cron*.py 20250305 20250310\n') 
    
    ini = int(args[1])
    fim = int(args[2])

    correct = True
    if len(args) == 4:
        if args[3] == 'check':
            correct = False

    listaarquivos = []

    print('Performing keywords checks between %d and %d...\n' % (ini, fim))
    print('CTYPE1, CTYPE2, (UTEND - UTSTART) match with EXPTIME, DATE-OBS,')
    print('GMOS DETID, CCDNAME, AMPNAME new names.\n')
    print('The output is organized as day_time and night_time data, to help to differ sci from calibs.')
    print('The period is defined by the 12 deg twilights.\n')

    print('Building list of FITS files...')
    for date in range(ini, fim+1):
        
        progressBar(date-ini+1,fim-ini+1) 
        datemask = DATA_DIR + GEMSITE + str(date) + 'S*.fits'

        listaarquivos+=glob.glob(datemask)
    listaarquivos.sort()
    print('\n')

    #print(listaarquivos)

    file_list = listaarquivos
    #file_list = [DATA_DIR + GEMSITE + '20250527S0020.fits']

    prev_datalab = None
    prev_exptime = None

    #The block below test if the file can be accessed in dataflow.
    if len(file_list) == 0:
        print("ERROR: Could not access any files.")

    print('Performing keyword checks across files...')
    for file_i in range(len(file_list)):
    
        progressBar(file_i,len(file_list))       
    
        actions = []
        file = file_list[file_i]
        gmos_header_ccd(file)
        
        imgname = file[file.rfind("/")+1 : file.rfind(".")]
        
        try:
            hdr0 = fits.getheader(file, 0)
            hdr1 = fits.getheader(file, 1)

        except:
            print("Unable to open %s" % imgname)
            error_out.append("\nUnable to open %s" % imgname)
            continue

       
        day_time, night_time = time_day_night(imgname[1:9])
        day_time = timedelta(hours=int(day_time[:2]),minutes=int(day_time[3:5]))
        night_time = timedelta(hours=int(night_time[:2]),minutes=int(night_time[3:5]))
        
        #print('GEMPRGID:',pystdlib.keyword(hdr1,'GEMPRGID'))
        #print('IMGNAME:',imgname)
   
        date = imgname[1:9]
        DST = getDSTvalue(date)
             

        try:

            instrume = pystdlib.keyword(hdr0, 'INSTRUME').strip()
        except Exception as e:
            print(e)    
            return

        if instrume == 'GHOST':
            exptime = pystdlib.keyword(hdr1, 'EXPTIME')
            red_exptime = pystdlib.keyword(hdr0, 'REDEXPT')
            blue_exptime = pystdlib.keyword(hdr0, 'BLUEEXPT')
            utstart = pystdlib.keyword(hdr1, 'UTSTART')
            utend = pystdlib.keyword(hdr1, 'UTEND')
            gemprgid = pystdlib.keyword(hdr0, 'GEMPRGID')
            #print(exptime)
            #print(gemprgid)
            #exit(0)
	    #print(imgname, instrume, exptime)

        else:   
            exptime = pystdlib.keyword(hdr0, 'EXPTIME')
            utstart = pystdlib.keyword(hdr0, 'UTSTART')
            utend = pystdlib.keyword(hdr0, 'UTEND')
            gemprgid = pystdlib.keyword(hdr0, 'GEMPRGID')
            red_exptime = None
            blue_exptime = None
            #print(imgname, instrume, exptime) 
      
        get_exptimes(gemprgid, exptimes, instrume)
        
        datalab = pystdlib.keyword(hdr0,'DATALAB')

        #print(file_names)

        try:

            if instrumes[datalab] != instrume:
                #error_out.append("\n" + imgname + ', ' + 'Divergence with INSTRUME keyword between header and json file')
                continue
 
            if file_names[datalab] != imgname:
                error_out.append("\n" + imgname + ', ' + 'DUPLICATE DATALAB, should be an unique label')
                continue

        except KeyError as ke:
            error_out.append("\n" + imgname + ', ' + 'DATALABEL does not exist in json')
            continue

        if utstart == '00:00:00.0' and utend == '00:00:00.0':
            error_out.append("\n" + imgname + ', ' + 'UTSTART and UTEND 00:00:00.0')
           
            continue


        tollerance = timedelta(seconds=13)

        obstype = pystdlib.keyword(hdr0, 'OBSTYPE')
        if obstype == "":
            obstype = "Empty entry for OBSTYPE"
        ctype1 = pystdlib.keyword(hdr1, 'CTYPE1')
        ctype2 = pystdlib.keyword(hdr1, 'CTYPE2')

        fits_file = fits.open(file)
        header1 = fits_file[1].header
        if ctype1.count("?") > 0:

            new_ctype1 = 'RA---TAN'
            if correct:
                ctype_out.append(instrume + " " + imgname + ' had the keyword CTYPE1 corrupted:' + ctype1 + 'Now it is ' + new_ctype1)
                header1['CTYPE1'] = new_ctype1
                actions.append(('CTYPE1','RA---TAN'))
            else:
                ctype_out.append(instrume + " " + imgname + ' has the keyword CTYPE1 corrupted:' + ctype1)


        elif ctype2.count("?") > 0:

            new_ctype2 = 'DEC--TAN'
            if correct:
                ctype_out.append(instrume + " " + imgname + ' had the keyword CTYPE2 corrupted:' + ctype2 + 'Now it is ' + new_ctype2)
                header1['CTYPE2'] = new_ctype2
                actions.append(('CTYPE2','DEC--TAN'))
            else:
                ctype_out.append(instrume + " " + imgname + ' has the keyword CTYPE2 corrupted:' + ctype2)
        
        if instrume == 'F2':

            readout_time = timedelta(seconds=20)

        elif instrume == "GMOS-S":
            
            readout_time = timedelta(seconds=0)

        elif instrume == "GHOST":
            
            readout_time = timedelta(seconds=10)

        elif instrume == "GSAOI":
            
            readout_time = timedelta(seconds=10)


        else:
          #  fits_file.close()
            continue
       


        ###Block that look for ERRORS:###
        error = None

        try:

            exptime = timedelta(seconds=float(exptime))
            utstart = datetime.strptime(utstart.split('.')[0], '%H:%M:%S')#.timestamp()
            utend = datetime.strptime(utend.split('.')[0], '%H:%M:%S')#.timestamp()


        except ValueError as ve:
           
            if utend == "Get Timed Out?":
                error =  "ERROR: keyword UTEND with 'Get Timed Out?'"
            else:
                keyword = ""
                if str(utstart).strip() == "null":
                    keyword += "utstart "
                if str(utend).strip() == "null":
                    keyword += "utend "
                if str(exptime).strip() == "null":
                    keyword += "exptime "
                error = keyword + "= null"
        
        if error == None:
            comments = hdr0["COMMENT"]
            for comment in comments:
                if "BAD" in comment:
                    error = "ERROR: keyword COMMENT BAD found between UTSTART and UTEND."
                    

        if error != None:
            error_out.append(" ".join([instrume, obstype, imgname + ' keyword EXPTIME = ' + str(exptime) + ' ' + error]))
           # fits_file.close()
            continue

        if exptime.total_seconds() < 0:
            error_out.append(" ".join([instrume, obstype, imgname + ' Error: keyword EXPTIME = ' + str(exptime)]))
           # fits_file.close()
            continue
        

        not_readout = ''
        utstart = timedelta(hours=utstart.hour, minutes=utstart.minute, seconds=utstart.second)
        utend = timedelta(hours=utend.hour, minutes=utend.minute, seconds=utend.second)
        if utstart == utend:
            diff_time = timedelta(0)
        else:
            diff_time = utend-utstart-readout_time if utstart<utend else abs(timedelta(hours=24) - utstart) + utend - readout_time
            if diff_time.total_seconds() < 0:
                old_diff_time = diff_time
                diff_time = utend-utstart if utstart<utend else abs(timedelta(hours=24) - utstart) + utend
                not_readout = imgname + ' warning: for (UTEND - UTSTART) to be positive the readout_time could not be considered'
                if not (old_diff_time -tollerance) <= exptime <= (old_diff_time +tollerance):
                    message_tolerance = " ".join(['\n' + instrume, not_readout])
                    if day_time < utstart < night_time:
                        exptime_out_day.append(message_tolerance)
                    else:
                        exptime_out_night.append(message_tolerance)
                
        message = "" 
        message2 = ""      
 
        if not (diff_time -tollerance) <= exptime <= (diff_time +tollerance):
            message = imgname + ' keyword EXPTIME = ' + str(exptime) + ' but UTEND - UTSTART - readout_time is ' + str(diff_time)
          
            diff_final = diff_time - exptime


            if diff_final < timedelta(seconds=0):
                signal = ""
            else:
                signal = "-"
            diff_final = abs(diff_final)
            if diff_time < exptime:
                message2 = 'Bigger than expected by ' + signal + str(diff_final)
            else:
                message2 = 'Smaller than expected by ' + signal + str(diff_final)                


            if instrume == "F2" and obstype == "DARK" and exptime == timedelta(seconds=12):
                dark12.append(" ".join([instrume, obstype, message, message2, not_readout]))
            else:
            
                if day_time + timedelta(minutes=10) < utstart-timedelta(hours=DST) < night_time:
                    exptime_out_day.append(" ".join(['\n' + instrume, obstype, message, message2, not_readout]))
                else:
                    exptime_out_night.append(" ".join(['\n' + instrume, obstype, message, message2, not_readout]))


          
        date = file[-18:-10]
        new_date = date[0:-4]+'-'+date[-4:-2]+'-'+date[-2:]
        
        
        if instrume == 'GHOST':
            indexes = [1]

            for index in indexes:
                try:
                
                    fits_file = fits.open(file)
                    ghost_header = fits_file[index].header
                    date_obs = pystdlib.keyword(ghost_header, 'DATE-OBS').replace('-','')
                    if date_obs == '':
                         
                         error_out.append(instrume + ', ' + imgname + ' do not have a value for DATE-OBS for hdu ' + str(index))

                    else:

                        tollerance = datetime.strptime(date_obs, "%Y%m%d")
                        date_object_sum = tollerance + timedelta(days=1)
                        date_string = date_object_sum.strftime("%Y%m%d")
                                
                        if date_obs != date and date_string != date:
                            obstype = pystdlib.keyword(ghost_header, 'OBSTYPE')
                            if correct:
                                date_obs_out.append(imgname + ' had the keyword DATE-OBS corrupted: ' + date_obs + '.' + ' It is now ' + date + ' - OBSTYPE: ' + obstype)
                                ghost_header['DATE-OBS'] = new_date
                                actions.append(('DATE-OBS',str(new_date)))
                            else:
                                date_obs_out.append(imgname + ' has the keyword DATE-OBS corrupted: ' + date_obs + '.' + ' It should be ' + date + ' - OBSTYPE: ' + obstype)

                except Exception as e:
                    print(e)
       
        else:
            date_obs = pystdlib.keyword(hdr0, 'DATE-OBS').replace('-','')
            try:
                
                fits_file = fits.open(file)
                header0 = fits_file[0].header
                date_obs = pystdlib.keyword(header0, 'DATE-OBS').replace('-','')
                if date_obs == '':
                     
                     error_out.append(instrume + ', ' + imgname + ' do not have a value for DATE-OBS')

                else:

                    tollerance = datetime.strptime(date_obs, "%Y%m%d")
                    date_object_sum = tollerance + timedelta(days=1)
                    date_string = date_object_sum.strftime("%Y%m%d")
                            
                    if date_obs != date and date_string != date:
                        obstype = pystdlib.keyword(ghost_header, 'OBSTYPE')
                        if correct:
                            date_obs_out.append(imgname + ' had the keyword DATE-OBS corrupted: ' + date_obs + '.' + ' It is now ' + date + ' - OBSTYPE: ' + obstype)
                            header0['DATE-OBS'] = new_date
                            actions.append(('DATE-OBS',str(new_date)))
                        else:
                            date_obs_out.append(imgname + ' has the keyword DATE-OBS corrupted: ' + date_obs + '.' + ' It should be ' + date + ' - OBSTYPE: ' + obstype)

            except Exception as e:
                print(e)
                

  
        datalab = pystdlib.keyword(hdr0, 'DATALAB')     
        #print(imgname)
        #print('GEMPRGID:',gemprgid)
        try:
            odb_exptime = exptimes[datalab]
       
        except:
            error_out.append(instrume + ' ' + gemprgid + ' No exposureTime found in file ' + imgname)
   
        else:

            if instrume == 'GHOST':
                odb_red_exptime = odb_exptime[0]
                odb_blue_exptime = odb_exptime[1]
               
                f_odb_red_exptime = timedelta(seconds=float(odb_red_exptime))
                f_odb_blue_exptime = timedelta(seconds=float(odb_blue_exptime))

                red_exptime = timedelta(seconds=float(red_exptime))
                blue_exptime = timedelta(seconds=float(blue_exptime))
                exptime = None
                f_odb_exptime = None 
 
            else:
                #print(instrume,imgname,datalab) 
                #print(odb_exptime)
                #print(file_names) 
                f_odb_exptime = timedelta(seconds=float(odb_exptime))    
                 
                f_odb_red_exptime = None
                f_odb_blue_exptime = None              

            divergence_exptime = False

            if instrume == 'GHOST':
                
                if (f_odb_red_exptime != red_exptime) or (f_odb_blue_exptime!=blue_exptime):
     
                    divergence_exptime = True
 
                    cur_message = [instrume,obstype,imgname,datalab,
                                   'WARNING! ODB redExposureTime = ' + str(odb_red_exptime), ' and header REDEXPT = ' + str(red_exptime),
                                   'ODB blueExposureTime = ' + str(odb_blue_exptime), ' and header BLUEEXPT = ' + str(blue_exptime)]

                    actions.append(('REDEXPT',str(odb_red_exptime)))
                    actions.append(('BLUEEXPT',str(odb_blue_exptime)))

            else:
 
                if f_odb_exptime != exptime:         

                    divergence_exptime = True

                    cur_message = [instrume,obstype,imgname,datalab,
                                   'WARNING! ODB exposureTime = ' + str(odb_exptime), ' and header EXPTIME = ' + str(exptime)]   
                     
                    actions.append(('EXPTIME',odb_exptime))                
   
            if divergence_exptime:              

                prev_message =['\nPREV_DATALAB:' + prev_datalab + '\nPREV_EXPTIME:' + str(prev_exptime) + '\n']

                next_message = ['\n']

                #print('PREV_DATALAB:',prev_datalab)
                #print('PREV_EXPTIME:',prev_exptime)
                #print(*_message,not_readout,message,message2)

                try:
            
                    next_file = file_list[file_i+1]
                    next_hdr0 = fits.getheader(next_file, 0)
                    #next_imgname = next_file[next_file.rfind("/")+1 : next_file.rfind(".")]
                    next_datalab = pystdlib.keyword(next_hdr0, 'DATALAB')
                    next_exptime = exptimes[next_datalab]
                    next_message = ['\nNEXT_DATALAB:' + str(next_datalab) + '\nNEXT_EXPTIME:' + str(next_exptime)]
                    #print('NEXT_DATALAB:',next_datalab)
                    #print('NEXT_EXPTIME:',next_exptime)        
                

                except Exception:
                    pass

                _message = " ".join(prev_message + cur_message + next_message)

                if day_time + timedelta(minutes=10) < utstart-timedelta(hours=DST) < night_time:
                    exptime_out_day.append(_message)

                else:
                    exptime_out_night.append(_message)


            #actions.append(('EXPTIME',odb_exptime))


            arguments_actions = []
            for ac in actions:
                arguments_actions += [ac[0] + ':' + ac[1]]
            arguments = ['--ext=0',imgname[1:9], imgname[10:14]] + arguments_actions
        
       
            # if len(arguments) >= 3:
            #     fixhead(arguments)

       
        try:
            prev_datalab = datalab
            prev_exptime = exptimes[prev_datalab]   
        except Exception:
            pass

    print('\n')

    ctype_out.sort()
    error_out.sort()
    dark12.sort() 
    exptime_out_day.sort()
    exptime_out_night.sort()

    ctype_out = [msg for msg in ctype_out if 'GSAOI' not in msg]
    error_out = [msg for msg in error_out if 'GSAOI' not in msg]
    dark12    = [msg for msg in dark12 if 'GSAOI' not in msg]
    exptime_out_day = [msg for msg in exptime_out_day if 'GSAOI' not in msg]
    exptime_out_night = [msg for msg in exptime_out_night if 'GSAOI' not in msg]

    exptime_out =  ["\nNight_time:\n"] + exptime_out_night + ["\nDay_time:\n"] + exptime_out_day
    print(*undefined_out, sep="\n")
    print('List for keyword CTYPE:')
    print(*ctype_out, sep="\n")
    print('------------------------------------------------------------')
    print('List for keyword EXPTIME:')
    print(*exptime_out, sep="\n")
    #print('DARK_OUT')
    print(*dark12, sep="\n")
    #print('ERROR_OUT')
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

    for _f in json_files:
        os.remove(_f)

#revisar qual o tempo de leitura, se é 8 seg mesmo.




if __name__ == "__main__":
    main(sys.argv)
   
