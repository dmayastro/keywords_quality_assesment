import requests
import os
import json
import gzip
import sys
import re
from datetime import datetime, timedelta
import traceback
import time
import threading
import gempyops.gemlib as gemlib
import gempyops.pystdlib as pystdlib
from astropy.io import fits
from time_day_night_for_scheck_test import time_day_night

DATA_DIR = gemlib.dir_wiki()
GEMSITE = gemlib.gemsite()
site = 'gs'

# Sessão persistente para reutilizar conexões
session = requests.Session()
session_lock = threading.Lock()


def progressBar(current, total, length=50):
    percent = current / total
    filled = int(length * percent)
    bar = '█' * filled + '-' * (length - filled)
    sys.stdout.write(f'\r[{bar}] {percent:.1%}')
    sys.stdout.flush()


def find_observation_basic(data):
    observations = []
    if isinstance(data, dict):
        for key, value in data.items():
            if key.startswith('OBSERVATION_BASIC'):
                observations.append(value)
            else:
                observations.extend(find_observation_basic(value))
    elif isinstance(data, list):
        for item in data:
            observations.extend(find_observation_basic(item))
    return observations


def get_exptimes(progid, data_output, instrume='DEFAULT', server='gs', path='.', overwrite=False):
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

    if not overwrite and os.path.exists(filepath):
        with gzip.open(filepath, 'rt', encoding='utf-8') as fin:
            data = json.load(fin)
    else:
        try:
            url = f"{server_url}:8442/programexport?id={progid}"
            start_time = time.time()
            # with session_lock:
            response = requests.get(url)
            # print(f"[get_exptimes] {progid} - Tempo de resposta: {time.time() - start_time:.2f}s")
            time.sleep(0.2)
            response.raise_for_status()
            data = response.json()
        except requests.exceptions.HTTPError:
            return

        os.makedirs(path, exist_ok=True)
        with gzip.open(filepath, 'wt', encoding='utf-8') as fout:
            json.dump(data, fout)
            json_files.append(file)

    observations_basic = find_observation_basic(data)

    for obs_data in observations_basic:
        title = obs_data.get('title', '')
        obs_logs = obs_data.get('obsLog', [])
        sequences = obs_data.get('sequence', [])
        seq_info = {}
        for seq in sequences:
            if isinstance(seq, dict):
                data_label = seq.get('observe:dataLabel')
                if data_label:
                    seq_info[data_label] = {
                        'instrument': seq.get('instrument:instrument', ''),
                        'exposureTime': seq.get('observe:exposureTime', ''),
                        'redExposureTime': seq.get('observe:redExposureTime', ''),
                        'blueExposureTime': seq.get('observe:blueExposureTime', ''),
                        'observationId': seq.get('ocs:observationId', '')
                    }

        for log_entry in obs_logs:
            if isinstance(log_entry, dict):
                data_label = log_entry.get('label')
                file_name = log_entry.get('filename')
                if data_label in seq_info:
                    data_output[data_label] = {
                        'instrument': seq_info[data_label]['instrument'].strip(),
                        'exposureTime': seq_info[data_label]['exposureTime'],
                        'redExposureTime': seq_info[data_label]['redExposureTime'],
                        'blueExposureTime': seq_info[data_label]['blueExposureTime'],
                        'observationId': seq_info[data_label]['observationId'],
                        'title': title,
                        'filename': file_name
                    }

    gemprgid_set.add(progid)


def get_exposuretime_from_archive(info):
    url = "https://archive.gemini.edu/jsonsummary/canonical/" + info
    start_time = time.time()
    with session_lock:
        r = session.get(url)
    # print(f"[get_exposuretime] {info} - Tempo de resposta: {time.time() - start_time:.2f}s")
    time.sleep(0.2)
    files = r.json()

    observations = {}
    progids = set()
    for f in files:

        if f['program_id'] != None and f['program_id'][0:2] == site.upper():
            observation = {'exposure_time': f['exposure_time'],
                           'ut_datetime': f['ut_datetime'],
                           'local_time': f['local_time'],
                           'observation_id': f['observation_id'],
                           'name': f['name'],
                           'filename': f['filename'],
                           'observation_class': f['observation_class'],
                           'instrument': f['instrument']}

            observations[f['data_label']] = observation
            progids.add(f['program_id'])

    url = "https://archive.gemini.edu/fullheader/"
    for key, obs in observations.items():
        if obs['instrument'] == 'GHOST':
            _url = url + obs['filename']
            start_time = time.time()
            with session_lock:
                f = session.get(_url).text
            # print(f"[fullheader] {obs['filename']} - Tempo: {time.time() - start_time:.2f}s")
            # time.sleep(0.2)

            f = f.split('\n')
            obs['redexpt'] = None
            obs['blueexpt'] = None

            for line in f:
                if 'REDEXPT' in line and obs['redexpt'] is None:
                    obs['redexpt'] = float(re.search(r'\d+', line).group())
                if 'BLUEEXPT' in line and obs['blueexpt'] is None:
                    obs['blueexpt'] = float(re.search(r'\d+', line).group())
                if obs['redexpt'] is not None and obs['blueexpt'] is not None:
                    break

    return observations, progids


def expand_date_range(datestring):
    start_str, end_str = datestring.split('-')
    start_date = datetime.strptime(start_str, "%Y%m%d")
    end_date = datetime.strptime(end_str, "%Y%m%d")
    date_list = []
    while start_date <= end_date:
        date_list.append(start_date.strftime("%Y%m%d"))
        start_date += timedelta(days=1)
    return date_list




def get_exptime_and_utstartend_from_dataflow(data_json, data_archive):

    filename = data_json['filename']
    flow_file_path = DATA_DIR + filename + ".fits"

    hdr = None
    try:
        if data_json['instrument'] == 'GHOST':
            hdr = fits.getheader(flow_file_path, 1)
        else:
            hdr = fits.getheader(flow_file_path, 0)

    except:
        #print("Unable to open %s" % data_json['filename'])
        outputmain = "\nUnable to open %s" % flow_file_path
        return outputmain, True

    if data_json['instrument'] == 'GHOST':
        return time_diff_for_ghost(data_json, hdr)
    else:
        return time_diff_for_not_ghost(data_json, hdr)


def time_diff_for_ghost(data_json, hdr):

    filename = data_json['filename']

    flow_file_path = DATA_DIR + filename + ".fits"



    redexpt = pystdlib.keyword(hdr, 'REDEXPT')
    blueexpt = pystdlib.keyword(hdr, 'BLUEEXPT')
    utstart = pystdlib.keyword(hdr, 'UTSTART')
    utend = pystdlib.keyword(hdr, 'UTEND')

    day_time, night_time = time_day_night(filename[1:9])
    day_time = timedelta(hours=int(day_time[:2]), minutes=int(day_time[3:5]))
    night_time = timedelta(hours=int(night_time[:2]), minutes=int(night_time[3:5]))

    error = None
    try:
        redexpt = timedelta(seconds=float(redexpt))
        blueexpt = timedelta(seconds=float(blueexpt))
        utstart = datetime.strptime(utstart.split('.')[0], '%H:%M:%S')  # .timestamp()
        utend = datetime.strptime(utend.split('.')[0], '%H:%M:%S')  # .timestamp()

    except ValueError as ve:

        if utend == "Get Timed Out?":
            error = "ERROR: keyword UTEND with 'Get Timed Out?'"
        else:
            keyword = ""
            if str(utstart).strip() == "null":
                keyword += "utstart "
            if str(utend).strip() == "null":
                keyword += "utend "
            if str(redexpt).strip() == "null":
                keyword += "redexpt "
            if str(blueexpt).strip() == "null":
                keyword += "blueexpt "
            error = keyword + "= null"

    if error != None:
        outputmain = "\n" + flow_file_path + " " + error
        return outputmain, True

    if redexpt.total_seconds() < 0:
        outputmain = "\n" + flow_file_path + ' Error: keyword EXPTIME = ' + str(redexpt)
        return outputmain, True

    if blueexpt.total_seconds() < 0:
        outputmain = "\n" + flow_file_path + ' Error: keyword EXPTIME = ' + str(blueexpt)
        return outputmain, True

    not_readout = ''
    utstart = timedelta(hours=utstart.hour, minutes=utstart.minute, seconds=utstart.second)
    utend = timedelta(hours=utend.hour, minutes=utend.minute, seconds=utend.second)


    readout_time = timedelta(seconds=0)
    tollerance = timedelta(seconds=13)

    if utstart == utend:
        diff_time = timedelta(0)
    else:
        diff_time = utend - utstart - readout_time if utstart < utend else abs(
            timedelta(hours=24) - utstart) + utend - readout_time
        if diff_time.total_seconds() < 0:
            old_diff_time = diff_time
            diff_time = utend - utstart if utstart < utend else abs(timedelta(hours=24) - utstart) + utend
            not_readout = filename + ' warning: for (UTEND - UTSTART) to be positive the readout_time could not be considered'

            if not (old_diff_time - tollerance) <= exptime <= (old_diff_time + tollerance):
                message_tolerance = " ".join(['\n' + data_json["instrument"], not_readout])
                outputmain = '\n' + message_tolerance

                return outputmain, True


    message = ""
    message2 = ""

    if not (diff_time - tollerance) <= redexpt <= (diff_time + tollerance):

        message = "%s keyword REDEXPT = %s but UTEND = %s - UTSTART = %s  - readout time = %s is %s" %  \
                  (filename, str(redexpt), str(utend), str(utstart), str(readout_time), str(diff_time))

        diff_final = diff_time - redexpt

        signal = "" if diff_final < timedelta(seconds=0) else "-"

        diff_final = abs(diff_final)

        if diff_time < redexpt:
            message2 = ' Bigger than expected by ' + signal + str(diff_final)
        else:
            message2 = ' Smaller than expected by ' + signal + str(diff_final)

        outputmain = '\n' + message + message2 + not_readout
        return outputmain, True


    if not (diff_time - tollerance) <= blueexpt <= (diff_time + tollerance):

        message = "%s keyword BLUEEXPT = %s but UTEND = %s - UTSTART = %s  - readout time = %s is %s" %  \
                  (filename, str(blueexpt), str(utend), str(utstart), str(readout_time), str(diff_time))

        diff_final = diff_time - blueexpt

        signal = "" if diff_final < timedelta(seconds=0) else "-"

        diff_final = abs(diff_final)
        if diff_time < exptime:
            message2 = ' Bigger than expected by ' + signal + str(diff_final)
        else:
            message2 = ' Smaller than expected by ' + signal + str(diff_final)

        outputmain = '\n' + message + message2 + not_readout
        return outputmain, True


    return '', False


def time_diff_for_not_ghost(data_json, hdr):
    filename = data_json['filename']
    flow_file_path = DATA_DIR + filename + ".fits"




    exptime = pystdlib.keyword(hdr, 'EXPTIME')
    utstart = pystdlib.keyword(hdr, 'UTSTART')
    utend = pystdlib.keyword(hdr, 'UTEND')


    day_time, night_time = time_day_night(filename[1:9])
    day_time = timedelta(hours=int(day_time[:2]), minutes=int(day_time[3:5]))
    night_time = timedelta(hours=int(night_time[:2]), minutes=int(night_time[3:5]))

    error = None
    try:
        exptime = timedelta(seconds=float(exptime))
        utstart = datetime.strptime(utstart.split('.')[0], '%H:%M:%S')  # .timestamp()
        utend = datetime.strptime(utend.split('.')[0], '%H:%M:%S')  # .timestamp()

    except ValueError as ve:

        if utend == "Get Timed Out?":
            error = "ERROR: keyword UTEND with 'Get Timed Out?'"
        else:
            keyword = ""
            if str(utstart).strip() == "null":
                keyword += "utstart "
            if str(utend).strip() == "null":
                keyword += "utend "
            if str(exptime).strip() == "null":
                keyword += "exptime "
            error = keyword + "= null"

    if exptime.total_seconds() < 0:
        outputmain = "\n" + flow_file_path + ' Error: keyword EXPTIME = ' + str(exptime)
        outputplot = True  # f"{data_json['instrument']},{data_archive['ut_datetime']},{data_archive['observation_class']},{data_json['blueExposureTime']},{next_data_json['blueexpt']}\n"
        # fits_file.close()
        return outputmain, True

    if error != None:
        outputmain = "\n" + flow_file_path + " " + error
        outputplot = True  # f"{data_json['instrument']},{data_archive['ut_datetime']},{data_archive['observation_class']},{data_json['blueExposureTime']},{next_data_json['blueexpt']}\n"
        return outputmain, True

    not_readout = ''
    utstart = timedelta(hours=utstart.hour, minutes=utstart.minute, seconds=utstart.second)
    utend = timedelta(hours=utend.hour, minutes=utend.minute, seconds=utend.second)
    if data_json['instrument'] == 'GHOST':
        readout_time = timedelta(seconds=0)
    else:
        readout_time = timedelta(seconds=12)
    tollerance = timedelta(seconds=13)

    if utstart == utend:
        diff_time = timedelta(0)
    else:
        diff_time = utend - utstart - readout_time if utstart < utend else abs(
            timedelta(hours=24) - utstart) + utend - readout_time
        if diff_time.total_seconds() < 0:
            old_diff_time = diff_time
            diff_time = utend - utstart if utstart < utend else abs(timedelta(hours=24) - utstart) + utend
            not_readout = filename + ' warning: for (UTEND - UTSTART) to be positive the readout_time could not be considered'
            if not (old_diff_time - tollerance) <= exptime <= (old_diff_time + tollerance):
                message_tolerance = " ".join(['\n' + data_json["instrument"], not_readout])
                outputmain = '\n' + message_tolerance
                outputplot = True  # f"{data_json['instrument']},{data_archive['ut_datetime']},{data_archive['observation_class']},{data_json['blueExposureTime']},{next_data_json['blueexpt']}\n"
                return outputmain, True
                # if day_time < utstart < night_time:
                # else:
                #    exptime_out_night.append(message_tolerance)

    message = ""
    message2 = ""

    if not (diff_time - tollerance) <= exptime <= (diff_time + tollerance):
        # message = filename + ' keyword EXPTIME = ' + str(exptime) + ' but UTEND - UTSTART - readout_time is ' + str(
        #    diff_time)
        message = filename + ' keyword EXPTIME = ' + str(exptime) + ' but UTEND = ' + str(
            utend) + ' - ' + 'UTSTART = ' + str(utstart) + ' - readout time = ' + str(readout_time) + ' is ' + str(
            diff_time)

        diff_final = diff_time - exptime

        if diff_final < timedelta(seconds=0):
            signal = ""
        else:
            signal = "-"
        diff_final = abs(diff_final)
        if diff_time < exptime:
            message2 = ' Bigger than expected by ' + signal + str(diff_final)
        else:
            message2 = ' Smaller than expected by ' + signal + str(diff_final)

        outputmain = '\n' + message + message2 + not_readout
        outputplot = True  # f"{data_json['instrument']},{data_archive['ut_datetime']},{data_archive['observation_class']},{data_json['blueExposureTime']},{next_data_json['blueexpt']}\n"
        return outputmain, True

        # if instrume == "F2" and obstype == "DARK" and exptime == timedelta(seconds=12):
        #    dark12.append(" ".join([instrume, obstype, message, message2, not_readout]))
        # else:
        #    if day_time + timedelta(minutes=10) < utstart - timedelta(hours=DST) < night_time:
        #        exptime_out_day.append(" ".join(['\n' + instrume, obstype, message, message2, not_readout]))
        #    else:
        #        exptime_out_night.append(" ".join(['\n' + instrume, obstype, message, message2, not_readout]))

    return '', False






# Variáveis globais

gemprgid_set = set()
data_from_json = {}
json_files = []
file_names = {}
instrumes = {}


def main(args):

    output_main = ''
    output_plot = ''  

    output_plot_filename = 'output_plot_' + args[1] + site + '.csv'
    output_main_filename = 'output_main_' + args[1] + site + '.txt'
    output_counts_filename = 'output_counts_' + args[1] + site + '.txt'
    data_from_archive = {}
    progids = set()

    if '-' not in args[1]:
        data_from_archive, progids = get_exposuretime_from_archive(args[1])
    else:
        expanded_date = expand_date_range(args[1])
        i = 0
        print('\nFetching the archive...')
        for date in expanded_date:
            progressBar(i, len(expanded_date) - 1)
            partial_exptimes, partial_progids = get_exposuretime_from_archive(date)
            data_from_archive.update(partial_exptimes)
            progids.update(partial_progids)
            i += 1

    i = 0
    print('\nFetching the ODB...')
    for progid in progids:
        progressBar(i, len(progids) - 1)
        get_exptimes(progid, data_from_json, server=site)
        i += 1

    archive = list(data_from_archive.items())
    missing_data_labels = []
    observations = []

    for data_label, _ in archive:
        try:
            observations.append((data_label, data_from_json[data_label]))
        except:
            missing_data_labels.append(data_label)



    print('\nComparing the archive and ODB exposure times...')
    for i in range(len(observations) - 1):
        progressBar(i, len(observations) - 2)
        try:
            data_label = observations[i][0]
            next_data_label = observations[i + 1][0]
            data_json = observations[i][1]
            next_data_json = observations[i + 1][1]
            data_archive = data_from_archive[data_label]

            outputmain, diff_time = get_exptime_and_utstartend_from_dataflow(data_json, data_archive)
                        

            if not 'Unable to open' in outputmain and diff_time:
            #if diff_time:
                #print(outputmain)

                if data_json['instrument'] != 'GSAOI' and data_json['instrument'] != 'GHOST' and 'Baseline' not in \
                        data_json['title'] and \
                        abs(float(data_json['exposureTime']) - float(data_archive['exposure_time'])) > 0.5:

                    if next_data_json['observationId'] == data_archive['observation_id'] and \
                            abs(float(next_data_json['exposureTime']) - data_archive['exposure_time']) < 0.5:
                        output_main += f"\n{data_json['instrument']} {data_archive['observation_class']} {data_label} {data_archive['name']}: "
                        output_main += f"ODB exptime is: {data_json['exposureTime']} but header exptime is {data_archive['exposure_time']}" + '\n' +  outputmain
                        output_plot += f"{data_json['instrument']},{data_archive['ut_datetime']},{data_archive['observation_class']},{data_json['exposureTime']},{next_data_json['exposureTime']}\n"

                if data_json['instrument'] == 'GHOST' and (
                        abs(float(data_json['redExposureTime']) - data_archive['redexpt']) > 0.5 or \
                        abs(float(data_json['blueExposureTime']) - data_archive['blueexpt']) > 0.5):
                    if next_data_json['observationId'] == data_archive['observation_id']:
                        if abs(float(next_data_json['redExposureTime']) - data_archive['redexpt']) < 0.5:
                            output_main += f"\n{data_json['instrument']} {data_archive['observation_class']} {data_label} {data_archive['name']}: "
                            output_main += f"ODB exptime is: {data_json['redExposureTime']} but header exptime is {data_archive['redexpt']}" + '\n' +  outputmain
                            output_plot += f"{data_json['instrument']},{data_archive['ut_datetime']},{data_archive['observation_class']},{data_json['redExposureTime']},{next_data_json['redexpt']}\n"
                        if abs(float(next_data_json['blueExposureTime']) - data_archive['blueexpt']) < 0.5:
                            output_main += f"\n{data_json['instrument']} {data_archive['observation_class']} {data_label} {data_archive['name']}: "
                            output_main += f"ODB exptime is: {data_json['blueExposureTime']} but header exptime is {data_archive['blueexpt']}" + '\n' + outputmain
                            output_plot += f"{data_json['instrument']},{data_archive['ut_datetime']},{data_archive['observation_class']},{data_json['blueExposureTime']},{next_data_json['blueexpt']}\n"

        except ValueError:
            traceback.print_exc()
            print(data_json['exposureTime'], data_label)
            if type(data_json['exposureTime']) == str:
                output_main += f"\n{data_label} ERROR: ODB JSON exposureTime " + data_json['exposureTime']
            if type(data_archive.get['exposure_time']) == str:
                output_main += f"\n{data_label} ERROR: archive jsonsummary exposure_time " + data_archive.get[
                    'exposure_time']
        except TypeError:
            traceback.print_exc()
            if data_json['instrument'] != 'GHOST' and data_archive.get('exposure_time') is None:
                output_main += f"\n{data_label} ERROR: archive jsonsummary exposure_time " + str(
                    data_archive.get('exposure_time'))
            if data_json['instrument'] == 'GHOST' and (
                    data_archive.get('redexpt') is None or type(data_archive.get('redexpt')) == str):
                output_main += f"\n{data_label} ERROR: archive fullheader redexpt " + data_archive.get('redexpt')
            if data_json['instrument'] == 'GHOST' and (
                    data_archive.get('blueexpt') is None or type(data_archive.get('blueexpt')) == str):
                output_main += f"\n{data_label} ERROR: archive fullheader blueexpt " + data_archive.get('blueexpt')
        except Exception as e:
            print(e)
            traceback.print_exc()
            print(data_from_json[data_label]['filename'], data_label)
            with open(output_plot_filename, 'w', encoding='utf-8') as plot:
                plot.write(output_plot)

    counter = {}
    for obs in observations:
        instrument = obs[1]['instrument']
        counter[instrument] = counter.get(instrument, 0) + 1

    counter_errors = {}
    for instrument in counter:
        counter_errors[instrument] = output_plot.count(instrument)

    print(output_main)

    with open(output_counts_filename, 'w', encoding='utf-8') as counts:  

        print('Total data and errors per instrument:')
        counts.write('Total data and errors per instrument:\n')
        for k, v in counter.items():
            if k != 'GSAOI':
                print(f'{k:<10s} : {counter_errors[k]:4d}/{v:<4d} = {counter_errors[k] / v * 100:.2f}%')
                counts.write(f'{k:<10s} : {counter_errors[k]:4d}/{v:<4d} = {counter_errors[k] / v * 100:.2f}%\n')

    with open(output_main_filename, 'w', encoding='utf-8') as output:
        output.write(output_main)

    with open(output_plot_filename, 'w', encoding='utf-8') as plot:
        plot.write(output_plot)

    for _f in json_files:
        os.remove(_f)


if __name__ == '__main__':
    main(sys.argv)
