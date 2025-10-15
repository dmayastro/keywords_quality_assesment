import requests 

url = 'https://archive.gemini.edu/jsonsummary/'
url += 'canonical/20250621'

r = requests.get(url)

files = r.json()

for f in files:
    print('Filename', f['data_label'], f['exposure_time'])
    
    
