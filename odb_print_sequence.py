#!/usr/bin/env python3
# coding: utf-8

# Code for manipulating ODB Extractor json files
# Bryan Miller
# 2024-03-27 updated

import os
import sys
import argparse
import json
import gzip
import numpy as np
import requests


fpuinst = {'GSAOI': 'instrument:utilityWheel', 'GPI': 'instrument:observingMode', 'Flamingos2': 'instrument:fpu',
           'NIFS': 'instrument:mask', 'GNIRS': 'instrument:slitWidth', 'GMOS-N': 'instrument:fpu',
           'GMOS-S': 'instrument:fpu', 'NIRI': 'instrument:mask'}

gpi_filter_wav = {'Y': 1.05, 'J': 1.25, 'H': 1.65, 'K1': 2.05, 'K2': 2.25}
nifs_filter_wav = {'ZJ': 1.05, 'JH': 1.25, 'HK': 2.20}


def find_filter(input, filter_dict):
    """Match input string with filter list (in dictionary)"""

    filter = ''
    filters = list(filter_dict.keys())
    for filt in filters:
        if filt in input:
            filter = filt
            break
    return filter


def uniquelist(seq):
    """Make a list of unique values"""
    # http://stackoverflow.com/questions/480214/how-do-you-remove-duplicates-from-a-list-in-python-whilst-preserving-order
    seen = set()
    seen_add = seen.add
    return [x for x in seq if not (x in seen or seen_add(x))]


def searchlist(val, alist):
    """Search for existence of val in any element of alist"""
    found = False
    for elem in alist:
        if val in elem:
            found = True
            break
    return found


def shortid(idin):
    """Return short form of obsid or data label"""
    idsp = idin.split('-')
    #         print(obsidsp)
    idout = idsp[0][1] + idsp[1][2:5] + '-' + idsp[2] + '-' + idsp[3] + '[' + idsp[4] + ']'
    if len(idsp) == 6:
        idout += '-' + idsp[5]
    return idout


def odb_json(progid, server='sched', path='None', overwrite=False, verbose=False):
    """
    Download json of ODB program information

    Parameters
        progid:  Program ID of program to extract
        server: one of sched, gs, gn
        path:    Path for json files
        overwrite: Overwrite any existing json files?
        verbose: Verbose output?

    Return
        json_result:   JSON query result as a list of dictionaries
    """

    json_result = None

    if progid == "":
        print('odb_json: program id not given.')
        raise ValueError('Program id not given.')

    server_url = ''
    match server:
        case 'sched':
            server_url = 'http://gnodbscheduler.hi.gemini.edu'
        case 'gs':
            server_url = 'http://gsodb.cl.gemini.edu'
        case 'gn':
            server_url = 'http://gnodb.hi.gemini.edu'
        case _:
            print('Server not supported, must be "sched", "gs", or "gn".')
            return json_result
    # print(server_url + ':8442/programexport?id=' + progid)

    file = progid + '.json.gz'
    if not overwrite and path != 'None' and os.path.exists(os.path.join(path, file)):
        with gzip.open(os.path.join(path, file), 'r') as fin:
            json_bytes = fin.read()

        print(f'Reading {file}')
        json_str = json_bytes.decode('utf-8')
        json_result = json.loads(json_str)
    else:
        print(f'Querying {progid} from {server_url}')
        response = requests.get(
            server_url + ':8442/programexport?id=' + progid)
        try:
            response.raise_for_status()
        except requests.exceptions.HTTPError as exc:
            print('odb_json: request failed: {}'.format(response.text))
            raise exc
        else:
            json_result = response.json()
            if (overwrite or not os.path.exists(os.path.join(path, file))) and path != 'None':
                json_str = json.dumps(json_result, indent=2)
                with gzip.open(os.path.join(path, file), 'wb') as fout:
                    fout.write(json_str.encode('utf-8'))

        if verbose:
            print(response.url)
        # print(response.text)

    return json_result

# --------------


def obsmode(config):
    """Determine the observation mode (e.g. imaging, longslit, mos, ifu,..."""

    mode = 'unknown'
    if searchlist('GMOS', config['inst']):
        if 'MIRROR' in config['disperser']:
            mode = 'imaging'
        elif searchlist('arcsec', config['fpu']):
            mode = 'longslit'
        elif searchlist('IFU', config['fpu']):
            mode = 'ifu'
        elif 'CUSTOM_MASK' in config['fpu']:
            mode = 'mos'
    elif config['inst'] in ["GSAOI", "'Alopeke", "Zorro"]:
        mode = 'imaging'
    elif config['inst'] in ['IGRINS', 'MAROON-X']:
        mode = 'longslit'
    elif config['inst'] in ['GHOST', 'MAROON-X', 'GRACES', 'Phoenix']:
        mode = 'xd'
    elif config['inst'] == 'Flamingos2':
        if searchlist('LONGSLIT', config['fpu']):
            mode = 'longslit'
        if searchlist('FPU_NONE', config['fpu']) \
                and searchlist('IMAGING', config['disperser']):
            mode = 'imaging'
    elif config['inst'] == 'NIRI':
        if searchlist('NONE', config['disperser']) and searchlist('MASK_IMAGING', config['fpu']):
            mode = 'imaging'
    elif config['inst'] == 'NIFS':
        mode = 'ifu'
    elif config['inst'] == 'GNIRS':
        if searchlist('mirror', config['disperser']):
            mode = 'imaging'
        elif searchlist('XD', config['disperser']):
            mode = 'xd'
        else:
            mode = 'longslit'
    elif config['inst'] == 'GPI':
        if searchlist('CORON', config['fpu']):
            mode = 'coron'
        elif searchlist('NRM', config['fpu']):
            mode = 'nrm'
        elif searchlist('DIRECT', config['fpu']):
            mode = 'imaging'
        else:
            mode = 'ifu'

    return mode

# --------------


def guide_state(step):
    """Determine if guiding is on/off for a sequence step"""
    # One could also extract the guider used if needed
    guiding = False
    for key in list(step.keys()):
        if 'guideWith' in key:
            if step[key] == 'guide':
                guiding = True
                break
    return guiding

# --------------


def select_qastate(states):
    """Return the qastate based on precedence

        states: list of observe states from the ODB extractor obsLog
    """
    qastate = ''

    # Precedence order for observation classes.
    qastate_order = ['NONE', 'UNDEFINED', 'FAIL', 'USABLE', 'PASS']

    # Set the qastate for the entire observation based on precedence
    for state in qastate_order:
        if state in states:
            qastate = state
            break

    return qastate

# --------------


def select_obsclass(classes):
    """Return the obsclass based on precedence

        classes: list of observe classes from the ODB extractor
    """
    obsclass = ''

    # Precedence order for observation classes.
    obsclass_order = ['SCIENCE', 'PROGCAL', 'PARTNERCAL', 'ACQ', 'ACQCAL', 'DAYCAL']

    # Set the obsclass for the entire observation based on obsclass precedence
    for oclass in obsclass_order:
        if oclass in classes:
            obsclass = oclass
            break

    return obsclass

# --------------


def group_proc(group, sel_obs_class=['SCIENCE', 'PROGCAL', 'PARTNERCAL', 'ACQ', 'ACQCAL', 'DAYCAL'],
               sel_obs_status=['PHASE_2', 'FOR_REVIEW', 'IN_REVIEW', 'FOR_ACTIVATION', 'ON_HOLD', 'READY',
                               'ONGOING', 'OBSERVED', 'INACTIVE'], fid=sys.stdout, verbose=False):
    """Process observations within groups"""

    obsnum = []
    for item in list(group.keys()):
        obsid = ''
        if 'OBSERVATION' in item:
            obsid = group[item]['observationId']
            obsnum.append(int(item.split('-')[1]))

    if len(obsnum) > 0:
        isrt = np.argsort(obsnum)
        for ii in isrt:
            obs_program_used = 0.0
            obs_partner_used = 0.0
            item = 'OBSERVATION_BASIC-' + str(obsnum[ii])
            #     obsid = program[prog][group][item]['sequence'][0]['ocs:observationId']
            obsid = group[item]['observationId']
            print(f"{obsnum[ii], obsid}", file=fid)
            obs_class = group[item]['obsClass'].upper()
            phase2stat = group[item]['phase2Status'].upper()
            obs_stat = group[item]['obsStatus'].upper()
            #             print(obs_class, phase2stat, obs_stat)
            if obs_class in sel_obs_class and obs_stat in sel_obs_status:
                printseq(group[item]['sequence'])
                print('', file=fid)

            print('', file=fid)

    return


def prog_proc(program, sel_obs_class=['SCIENCE', 'PROGCAL', 'PARTNERCAL', 'ACQ', 'ACQCAL', 'DAYCAL'], \
              sel_obs_status=['PHASE_2', 'FOR_REVIEW', 'IN_REVIEW', 'FOR_ACTIVATION', 'ON_HOLD', 'READY', \
                              'ONGOING', 'OBSERVED', 'INACTIVE'], fid=sys.stdout, verbose=False):
    """Process top-level of program"""

    grpnum = []
    grplist = []
    for prog in list(program.keys()):
        #     print(list(program[prog].keys()))
        print(f"**** {program[prog]['programId']} ****", file=fid)

        # First pass to count and record groups, also show the ATOM note
        for item in list(program[prog].keys()):
            if 'INFO' in item:
                if 'ATOM' in program[prog][item]['title']:
                    print(f"{program[prog][item]['title']}: {program[prog][item]['text']}\n", file=fid)
            if 'GROUP' in item:
                #                 print(item, program[prog][item]['name'])
                #         print(program[prog][item])
                grpnum.append(int(item.split('-')[1]))
                grplist.append(item.split('-')[0])

        if len(grpnum) > 0:
            # Second pass to put the groups in the same order as in the program
            #             print(grplist)
            #             print(grpnum)
            isrt = np.argsort(grpnum)
            #     print(grpnum)
            for ii in isrt:
                group = grplist[ii] + '-' + str(grpnum[ii])
                print(group, program[prog][group]['name'], file=fid)
                group_proc(program[prog][group], sel_obs_class=sel_obs_class, sel_obs_status=sel_obs_status,
                           fid=fid, verbose=verbose)

        # Process any observations at the root level
        group_proc(program[prog], sel_obs_class=sel_obs_class, sel_obs_status=sel_obs_status, fid=fid,
                   verbose=verbose)
        print('', file=fid)


    return


def printseq(sequence, comment='', csv=False, path=''):
    '''Print basic configuration information about a sequence, with an option to write to a csv file'''

    print('{:25} {:10} {:7} {:7} {:10} {:20} {:12} {:12} {:10} {:>5} {:>5}'.format('datalab', 'class', 'exptime',
                                                        'coadds', 'inst', 'fpu', 'filter', 'disperser', 'wavelength',
                                                                                'p', 'q'))

    atom = '1'
    if csv and path != '':
        obsid = sequence[0]['ocs:observationId']
        filename = os.path.join(path, obsid + '_seq.csv')
        f = open(filename, 'w')
        print('{},{}'.format('comment', comment), file=f)
        print('{},{},{},{},{},{},{},{},{},{},{},{}'.format('datalab', 'class', 'exptime', 'coadds', 'inst', 'fpu',
                                                        'filter_name', 'disperser', 'wavelength', 'p', 'q', 'atom'), file=f)

    for step in list(sequence):
        datalab = step['observe:dataLabel']
        observe_class = step['observe:class']
        exptime = step['observe:exposureTime']
        inst = step['instrument:instrument']
    #     print(inst, fpuinst[inst])
        fpu = step[fpuinst[inst]]
        # if 'instrument:filter_name' in step.keys():
        #     filter_name = step["instrument:filter_name"]
        if 'instrument:filter' in step.keys():
            filter_name = step["instrument:filter"]
        else:
            filter_name = 'None'
        wavelength = step['instrument:observingWavelength']
        if inst in ['GMOS-S', 'GMOS-N', 'Flamingos2']:
            coadds = '1'
            # convert wavelength to microns
#             wavelength = '{:5.3f}'.format(float(wavelength) / 1000.)
        else:
            coadds = step['observe:coadds']
        disperser = step['instrument:disperser']
        if 'telescope:p' in step.keys():
            p = step['telescope:p']
        else:
            p = '0.0'
        if 'telescope:q' in step.keys():
            q = step['telescope:q']
        else:
            q = '0.0'    
        print('{:25} {:10} {:7} {:7} {:10} {:20} {:12} {:12} {:10} {:>5} {:>5}'.format(datalab, observe_class, exptime, coadds,
                                                                       inst, fpu, filter_name, disperser, wavelength, p, q))
        if csv and path != '':
            print('{},{},{},{},{},{},{},{},{},{},{},{}'.format(datalab, observe_class, exptime, coadds, inst, fpu,
                                                               filter_name, disperser, wavelength, p, q, atom), file=f)

    if csv and path != '':
        f.close()


def readseq(file, path):
    '''Read sequence information from a csv file'''

    filename = os.path.join(path, file)
    f = open(filename, 'r')
    
    sequence = {}
    
    # Read and parse csv file: first line is a comment, second has column headings
    nline = 0
    for line in f:
#         line = line.rstrip('\n')
        values = line.rstrip('\n').split(',')
        if nline == 0:
            sequence['comment'] = values[1]
        elif nline == 1:
            columns = list(values)
            print(columns)
            for col in columns:
                sequence[col.strip(' ')] = []
        else:
            for i, val in enumerate(values):
                sequence[columns[i].strip(' ')].append(val.strip(' '))
        nline += 1
        
    f.close()
    
    return sequence


if __name__ == '__main__':

    parser = argparse.ArgumentParser()
    parser.add_argument("programid", help="Program ID")
    parser.add_argument("-p","--path", help="Path for json files", default="None")
    parser.add_argument("-s","--server", help="Server", type=str, choices=["gs", "gn", "sched"],
                        default="gs")
    args = parser.parse_args()

    # programs = ['GN-2018B-Q-101', 'GN-2018B-Q-106', 'GN-2018B-FT-206', ]
    # programs = ['GN-2018B-DD-104', 'GS-2018B-Q-226']
    # programs = ['GS-2018B-Q-102']
    programs = [args.programid]
    for progid in programs:
        program = odb_json(progid, server=args.server, path=args.path)
        if program is not None:
            prog_proc(program, sel_obs_class=['SCIENCE', 'PROGCAL', 'PARTNERCAL'],
                    sel_obs_status=['READY', 'ONGOING', 'OBSERVED'], verbose=False)

