import requests
import os
import json
import gzip
import sys
import re
from datetime import datetime, timedelta
import traceback
import time
from astropy.io import fits

def coleta_redblueexpt(filename):
    # Construct the URL. We'll use the jsonsummary service
    url = "https://archive.gemini.edu/jsonsummary/"

    # List the OBJECT files taken with GMOS-N on 2010-12-31
    url += "canonical/" + filename

    # Open the URL and fetch and decode the JSON
    r = requests.get(url)
    files = r.json()

    observations = {}
    progids = set()
    for f in files:

        observation = {'exposure_time':f['exposure_time'],
                       'ut_datetime': f['ut_datetime'],
                       'local_time': f['local_time'],
                       'observation_id':f['observation_id'],
                       'name': f['name'],
                       'filename': f['filename'],
                       'observation_class': f['observation_class'],
                       'instrument': f['instrument']}
        observations[f['data_label']] = observation
        progids.add(f['program_id'])

    found_redexp = False
    found_blueexp = False

    url = "https://archive.gemini.edu/fullheader/"
    for key, obs in observations.items():
        if obs['instrument'] == 'GHOST':
            _url = url + obs['filename'] 
            f = requests.get(_url).text
            f = f.split('\n')
       
            for line in f:
                if 'REDEXPT' in line and not found_redexp:
                    red_exptime = float(re.search(r'\d+', line).group())
                    found_redexp = True

                if 'BLUEEXPT' in line and not found_blueexp: 
                    blue_exptime = float(re.search(r'\d+', line).group())
                    found_blueexp = True

            obs['redexpt'] = red_exptime
            obs['blueexpt'] = blue_exptime
            time.sleep(150/1000)

    return observations, progids


def main(args):
    obs, progids = coleta_redblueexpt(args[1])
    print(obs)

if __name__ == '__main__':
    main(sys.argv)
        


