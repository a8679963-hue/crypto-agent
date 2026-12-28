import requests
r = requests.get('https://cryptocurrency.cv/api/news', params={'limit': 50}, timeout=15)
d = r.json()
print('top-level keys:', list(d.keys()))
print('articles count:', len(d.get('articles', [])))
print('total/pagination:', {k: v for k, v in d.items() if k != 'articles'})
