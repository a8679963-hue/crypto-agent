import requests
for page in [1, 2, 3]:
    r = requests.get('https://cryptocurrency.cv/api/news',
                     params={'page': page}, timeout=15)
    d = r.json()
    arts = d.get('articles', [])
    titles = [a.get('title', '?')[:40] for a in arts]
    print(f'page={page}: count={len(arts)} | first={titles[0] if titles else None}')
