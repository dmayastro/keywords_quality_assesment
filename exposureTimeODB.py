import json
import gzip
import os
import requests

def get_exptimes(progid, server='gs', path='.', overwrite=False):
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
        url = f"{server_url}:8442/programexport?id={progid}"
        response = requests.get(url)
        response.raise_for_status()
        data = response.json()

        # Salva
        os.makedirs(path, exist_ok=True)
        with gzip.open(filepath, 'wt', encoding='utf-8') as fout:
            json.dump(data, fout)

    # Extrai exptime
    exptimes = {} 
    sequence = data['PROGRAM_BASIC']['OBSERVATION_BASIC-1'].get('sequence',[]) 
    for i in range(len(sequence)):
        filename = data['PROGRAM_BASIC']['OBSERVATION_BASIC-1']['obsLog'][i]['filename']
        exptimes[filename] =  sequence[i]['observe:exposureTime']
        

    """
    for prog in data:
        for item in data[prog]:
            if item.startswith('GROUP'):
                group = data[prog][item]
                for obs in group:
                    if obs.startswith('OBSERVATION_BASIC'):
                        sequence = group[obs].get('sequence', [])
                        for step in sequence:
                            exptime = step.get('observe:exposureTime')
                            if exptime is not None:
                                exptimes.append(exptime)
    """
    return exptimes

if __name__=='__main__':
   print(get_exptimes('GS-CAL20250517'))
 
