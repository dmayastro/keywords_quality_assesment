import requests
import os
import json
import gzip
import sys
import re
from datetime import datetime, timedelta
import traceback
import time

def progressBar(current,total,length=50):
    percent = current / total
    filled = int(length * percent)
    bar = '\u2588' * filled + '-' * (length - filled)
    sys.stdout.write(f'\r[{bar}] {percent:.1%}')
    sys.stdout.flush()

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
                        'instrument': seq_info[data_label]['instrument'].strip(),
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
                       'observation_id':f['observation_id'],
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
            f = requests.get(_url).text
            f = f.split('\n')

            found_redexp=False
            found_blueexp=False

            obs['redexpt'] = None
            obs['blueexpt'] = None

            for line in f:
                if 'REDEXPT' in line and not found_redexp:
                    red_exptime = float(re.search(r'\d+', line).group())
                    obs['redexpt'] = red_exptime
                    found_redexp=True

                if 'BLUEEXPT' in line and not found_blueexp:
                    blue_exptime = float(re.search(r'\d+', line).group())
                    obs['blueexpt'] = blue_exptime
                    found_blueexp=True

                if found_redexp and found_blueexp:
                    break

        #time.sleep(150/1000)
    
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

    output_plot_filename = 'output_plot_' + args[1] + '.csv'
    output_main_filename = 'output_main_' + args[1] + '.txt'
    data_from_archive = {}
    progids = set()
    
    if '-' not in args[1]:
        data_from_archive,progids = get_exposuretime_from_archive(args[1])
    else:
 
        expanded_date = expand_date_range(args[1])
        i = 0
        print('\nFetching the archive...')
        for date in expanded_date:
            progressBar(i,len(expanded_date)-1)
            partial_exptimes, partial_progids = get_exposuretime_from_archive(date)
            data_from_archive.update(partial_exptimes)
            progids.update(partial_progids)
            i += 1
    
    #if len(args) <=1:
    #    args.append('20241129-20241130')    
    
    #exptimes_from_archive,progids = get_exposuretime_from_archive(args[1])

    #print(progids)
    i = 0
    print('\nFetching the ODB...')
    for progid in progids:
        progressBar(i,len(progids)-1)
        get_exptimes(progid, data_from_json)
        i += 1

    archive = list(data_from_archive.items())
    missing_data_labels = []
    observations = []

    for data_label,_ in archive:
        try:
            observations.append((data_label,data_from_json[data_label]))
        except:
            missing_data_labels.append(data_label)

    output_main = ''
    output_plot = ''

    print('\nComparing the archive and ODB exposure times...')
    for i in range(len(observations)-1):
      
        progressBar(i,len(observations)-2)

        try:
            data_label = observations[i][0]
            next_data_label = observations[i+1][0]
            data_json = observations[i][1]
            next_data_json = observations[i+1][1]
            data_archive = data_from_archive[data_label]
 
    
            #if data_json['instrument'] != 'GSAOI' and 'GNIRS' and 'NICI' and  'Baseline' not in data_json['title'] and \
               #abs(float(data_json['exposureTime']) - data_archive['exposure_time']) > 0.5:
               
            if data_json['instrument'] != 'GSAOI' and data_json['instrument'] != 'GHOST' and 'Baseline' not in data_json['title'] and \
                abs(float(data_json['exposureTime']) - data_archive['exposure_time']) > 0.5:
               
                if next_data_json['observationId'] == data_archive['observation_id']:
   
                    if abs(float(next_data_json['exposureTime']) - data_archive['exposure_time']) < 0.5:
                        output_main += '\n' + data_json['instrument'] + ' ' + data_archive['observation_class'] + ' ' + data_label + ' ' + \
                                       data_archive['name'] + ': ODB exptime is: ' + data_json['exposureTime'] + ' but header exptime is ' + \
                                       str(data_archive['exposure_time'])
         
                        output_plot += data_json['instrument'] + ',' + data_archive['ut_datetime'] + ',' + data_archive['observation_class'] + \
                                       ',' + data_json['exposureTime'] + ',' + next_data_json['exposureTime'] + '\n'
        
            if data_json['instrument'] == 'GHOST' and (abs(float(data_json['redExposureTime']) - data_archive['redexpt']) > 0.5 or \
                                          abs(float(data_json['blueExposureTime']) - data_archive['blueexpt']) > 0.5):
                
                if next_data_json['observationId'] == data_archive['observation_id']:

                    if abs(float(next_data_json['redExposureTime']) - data_archive['redexpt']) < 0.5:
                        output_main += '\n' + data_json['instrument'] + ' ' + data_archive['observation_class'] + ' ' + data_label + ' ' + \
                                       data_archive['name'] + ': ODB exptime is: ' + data_json['redExposureTime'] + ' but header exptime is ' + \
                                       str(data_archive['redexpt'])
         
                        output_plot += data_json['instrument'] + ',' + data_archive['ut_datetime'] + ',' + data_archive['observation_class'] + \
                                       ',' + data_json['redExposureTime'] + ',' + next_data_json['redexpt'] + '\n'

                    if abs(float(next_data_json['blueExposureTime']) - data_archive['blueexpt']) < 0.5:

                        output_main += '\n' + data_json['instrument'] + ' ' + data_archive['observation_class'] + ' ' + data_label + ' ' + \
                                       data_archive['name'] + ': ODB exptime is: ' + data_json['blueExposureTime'] + ' but header exptime is ' + \
                                       str(data_archive['blueexpt'])
            
                        output_plot += data_json['instrument'] + ',' + data_archive['ut_datetime'] + ',' + data_archive['observation_class'] + \
                                       ',' + data_json['blueExposureTime'] + ',' + next_data_json['blueexpt'] + '\n'


        except ValueError as ve:
            traceback.print_exc() 
            print(data_json['exposureTime'], data_label)
            if data_json['exposureTime'] == '':
                output_main += '\n'+ data_label  + ' JSON exposureTime empty value found'

        except TypeError as te:
            traceback.print_exc()
            if data_archive['exposure_time'] == None:
                output_main += '\n'+ data_label  + ' jsonsummary exposure_time null value found (header EXPTIME written as a string)'
                print(data_archive['exposure_time'], data_label)
            if data_archive['redexpt'] == None:
                output_main += '\n'+ data_label  + ' jsonsummary redexpt null value found (header EXPTIME written as a string)'
                print(data_archive['redexpt'], data_label)
            if data_archive['blueexpt'] == None:
                output_main += '\n'+ data_label  + ' jsonsummary blueexpt null value found (header EXPTIME written as a string)'
                print(data_archive['blueexpt'], data_label)

        except Exception as e:
            print(e)
            traceback.print_exc()
            print(data_from_json[data_label]['filename'], data_label)
            with open (output_plot_filename, 'w', encoding='utf-8') as plot:
                plot.write(output_plot)

    counter = {}
    for obs in observations:
        instrument = obs[1]['instrument']
        try:
            counter[instrument] += 1
        except:
            counter[instrument] = 1
  
    counter_errors = {}
    instruments = list(counter.keys())
    for instrument in instruments:
        counter_errors[instrument] = output_plot.count(instrument)
  
    print(output_main)
    print('Total data and errors per instrument:')
    for k,v in counter.items():
        if k != 'GSAOI':
            print('%-10s : %4d/%-4d = %3.2f%%'%(k, counter_errors[k], v, counter_errors[k]/v*100))

    with open(output_main_filename, 'w', encoding='utf-8') as output:
        output.write(output_main)

    with open(output_plot_filename, 'w', encoding='utf-8') as plot:
        plot.write(output_plot)

    for _f in json_files:
        os.remove(_f)



    #observations2 = list(data_from_archive.items())
    #for i in range(len(observations2)):
    #    print(observations2[i][0],observations[i][0])
    #print(missing_data_labels)

if __name__ == '__main__':
    main(sys.argv)

'''
1) selecionar na saida so os que tem exptimes trocados com a observaçao seguinte
2) pegar a hora/datas para fazer grafico linha do tempo dos problemas
3) pode renomear os programas para termos a versao que so faz isso depois
'''



