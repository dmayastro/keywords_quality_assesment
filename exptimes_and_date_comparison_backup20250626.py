import requests
import os
import json
import gzip
import sys
import re
from datetime import datetime, timedelta
import traceback

def find_observation_basic(data):
    """
    Função recursiva para encontrar todas as entradas OBSERVATION_BASIC em qualquer nível do JSON.
    
    Args:
        data: Dados do JSON (pode ser dict, list ou valor simples)
        
    Returns:
        list: Lista de todas as entradas OBSERVATION_BASIC encontradas
    """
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


    """
    Extrai informações de observações de um arquivo JSON e retorna uma lista de dicionários com:
    - dataLabel
    - instrument
    - exposureTime
    - redExposureTime
    - blueExposureTime
    - title (da observação, no nível de OBSERVATION_BASIC)
    
    Args:
        json_file_path (str): Caminho para o arquivo JSON
        
    Returns:
        list: Lista de dicionários com as informações extraídas
    """
    # Carrega o arquivo JSON
    # with open(json_file_path, 'r') as f:
    #   data = json.load(f)
    
    # Lista para armazenar os dados extraídos
    #extracted_data = {}
    
    # Encontra todas as observações básicas em qualquer nível do JSON
    observations_basic = find_observation_basic(data)
    
    for obs_data in observations_basic:
        # Obtém o título da observação (está no mesmo nível que obsClass)
        title = obs_data.get('title', '')
        
        # Obtém o obsLog (pode ser uma lista)
        obs_logs = obs_data.get('obsLog', [])
        
        # Obtém a sequência (pode ser uma lista)
        sequences = obs_data.get('sequence', [])
        
        # Cria um dicionário para mapear dataLabel para as informações da sequência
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
        
        # Para cada entrada no obsLog, encontra as informações correspondentes
        for log_entry in obs_logs:
            if isinstance(log_entry, dict):
                data_label = log_entry.get('label')
                file_name = log_entry.get('filename')
                if data_label in seq_info:
                    # Adiciona os dados à lista
                    data_output[data_label] = {
                        'instrument': seq_info[data_label]['instrument'],
                        'exposureTime': seq_info[data_label]['exposureTime'],
                        'redExposureTime': seq_info[data_label]['redExposureTime'],
                        'blueExposureTime': seq_info[data_label]['blueExposureTime'],
                        'observationId': seq_info[data_label]['observationId'],
                        'title': title,  # Usa o title do nível OBSERVATION_BASIC
                        'filename': file_name
                    }

    gemprgid_set.add(progid)
    
    

def get_exposuretime_from_archive(info):
    # Construct the URL. We'll use the jsonsummary service
    url = "https://archive.gemini.edu/jsonsummary/"

    # List the OBJECT files taken with GMOS-N on 2010-12-31
    url += "canonical/" + info

    # Open the URL and fetch and decode the JSON
    r = requests.get(url)
    files = r.json()

    observations = {}
    progids = set()
    for f in files:

        observation = {'exposure_time':f['exposure_time'],
                       'ut_datetime': f['ut_datetime'],
                       'local_time': f['local_time'],
                       'observation_id':f['observation_id']}
                       
        
        observations[f['data_label']] = observation
        
        progids.add(f['program_id'])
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



gemprgid_set = set()
data_from_json = {}
json_files = []
file_names = {}
instrumes = {}

def main(args):

    data_from_archive = {}
    progids = set()
    
    if '-' not in args[1]:
        data_from_archive,progids = get_exposuretime_from_archive(args[1])
    else:
 
        for date in expand_date_range(args[1]):
            partial_exptimes, partial_progids = get_exposuretime_from_archive(date)
            data_from_archive.update(partial_exptimes)
            progids.update(partial_progids)
    
    #if len(args) <=1:
    #    args.append('20241129-20241130')    
    
    #exptimes_from_archive,progids = get_exposuretime_from_archive(args[1])

    #print(progids)
    for progid in progids:
        get_exptimes(progid, data_from_json)

    observations = list(data_from_json.items())

    for i in range(len(observations)-1):
        try:
            data_label = observations[i][0]
            next_data_label = observations[i+1][0]
            data_json = observations[i][1]
            next_data_json = observations[i+1][1]
            data_archive = data_from_archive[data_label]
 
            #if 'Baseline' in  data_json['title'] and (float(data_json['exposureTime']) - data_archive['exposure_time']) > 1:
            #    print('Baseline observation! Exposure time probably  adjusted by  Observer')
            #    print("DATALABEL:",data_label,'File_name:',data_json['filename'])
            #    print('ODB exptime:',data_json['exposureTime'],'Header exptime:',data_archive['exposure_time'],'\n') 

            #if  float(exptimes_from_json[data_label]) != exptimes_from_archive[data_label]:
            if 'Baseline' not in data_json['title'] and abs(float(data_json['exposureTime']) - data_archive['exposure_time']) > 0.5:
            #if  abs(float(data_json['exposureTime']) - data_archive['exposure_time']) > 0.5:    
                #print('Baseline') 
                #pat_end = re.compile(r'\d{1,2}-\d{3}$')
               
                if next_data_json['observationId'] == data_archive['observation_id']: #and \
                   #pat_end.search(data_label) and pat_end.search(next_data_label) and \
                   #data_label.split('-')[-2] == next_data_label.split('-')[-2]:
   
                    if abs(float(next_data_json['exposureTime']) - data_archive['exposure_time']) < 0.5:
                        print("DATALABEL:",next_data_label,'File_name:',next_data_json['filename'])
                        print('ODB exptime:',next_data_json['exposureTime'],'Header exptime:',data_archive['exposure_time'],'\n')

        except Exception as e:
            #print(data_label)
            print(e)
            traceback.print_exc()
            print(data_from_json[data_label]['filename'])
            pass

    #observations2 = list(data_from_archive.items())
    #for i in range(len(observations2)):
    #    print(observations2[i][0],observations[i][0])

if __name__ == '__main__':
    main(sys.argv)

'''
1) selecionar na saida so os que tem exptimes trocados com a observaçao seguinte
2) pegar a hora/datas para fazer grafico linha do tempo dos problemas
3) pode renomear os programas para termos a versao que so faz isso depois
'''



