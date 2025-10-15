import requests
import os
import json
import gzip
import sys
from datetime import datetime, timedelta

def search_sequences(dictionary,key='sequence'):
    sequences = []
    if key in dictionary:
        sequences.append(dictionary[key])
    for value in dictionary.values():
        if isinstance(value,dict):
            sequences.extend(search_sequences(value,key))

        elif isinstance(value,list):
            for item in value:
                if isinstance(item,dict):
                    sequences.extend(search_sequences(item,key))

    return sequences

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
                #print(e)
                pass

    gemprgid_set.add(progid)
  


def get_exposuretime_from_archive(info):
    # Construct the URL. We'll use the jsonsummary service
    url = "https://archive.gemini.edu/jsonsummary/"

    # List the OBJECT files taken with GMOS-N on 2010-12-31
    url += "canonical/" + info

    # Open the URL and fetch and decode the JSON
    r = requests.get(url)
    files = r.json()

    lista = {}
    progids = set()
    for f in files:
        lista[f['data_label']] = f['exposure_time']
        progids.add(f['program_id'])
    return lista, progids



def expand_date_range(datestring):
    start_str, end_str = datestring.split('-')
    start_date = datetime.strptime(start_str, "%Y%m%d")
    end_date = datetime.strptime(end_str, "%Y%m%d")
    date_list = []
    while start_date <= end_date:
        date_list.append(start_date.strftime("%Y%m%d"))
        start_date += timedelta(days=1)
    return date_list



gemprgid_set = set()
exptimes_from_json = {}
json_files = []
file_names = {}
instrumes = {}

def main(args):

    exptimes_from_archive = {}
    progids = set()
    
    if '-' not in args[1]:
        exptimes_from_archive,progids = get_exposuretime_from_archive(args[1])
    else:
 
        for date in expand_date_range(args[1]):
            partial_exptimes, partial_progids = get_exposuretime_from_archive(date)
            exptimes_from_archive.update(partial_exptimes)
            progids.update(partial_progids)
    
    #if len(args) <=1:
    #    args.append('20241129-20241130')    
    
    #exptimes_from_archive,progids = get_exposuretime_from_archive(args[1])

    #print(progids)
    for progid in progids:
        get_exptimes(progid, exptimes_from_json)


    for data_label in exptimes_from_json:
        try:
 

            #if  float(exptimes_from_json[data_label]) != exptimes_from_archive[data_label]:
             if  (float(exptimes_from_json[data_label]) - exptimes_from_archive[data_label]) > 1:
                 print("DATALABEL:",data_label,'File_name:',file_names[data_label])
                 print('ODB exptime:',exptimes_from_json[data_label],'Header exptime:',exptimes_from_archive[data_label],'\n')

        except Exception as e:
            #print(data_label)
            #print(e)
            pass

if __name__ == '__main__':
    main(sys.argv)


