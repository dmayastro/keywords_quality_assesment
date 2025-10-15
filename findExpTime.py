import json
import gzip
import os

def find_exposure_time(data, string, current_path=""):
    """
    Percorre um objeto JSON (dict/list) recursivamente procurando pela chave 'exposureTime'.
    Exibe o caminho completo de cada ocorrência encontrada.
    
    Args:
        data: Objeto JSON (dict ou list)
        current_path: Caminho atual (usado na recursão)
    """
    if isinstance(data, dict):
        for key, value in data.items():
            new_path = f"{current_path}['{key}']" if current_path else f"['{key}']"
            
            if key == string:
                print(f"Encontrado em: {new_path}")
                print(f"Valor: {value}\n")
            if value == string:
                print(f"Encontrado em: {new_path}")
                print(f"Chave: {key}\n")
            
            find_exposure_time(value,string, new_path)
    
    elif isinstance(data, list):
        for index, item in enumerate(data):
            new_path = f"{current_path}[{index}]"
            find_exposure_time(item, string,  new_path)

data = None

def f():
    global data
    filepath = os.path.join('.','GS-CAL20250517'+'.json.gz')

    with gzip.open(filepath, 'rt', encoding='utf-8') as fin:
        data = json.load(fin)

