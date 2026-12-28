from database import get_recent_news

rows = get_recent_news(3)
print('count:', len(rows))
for r in rows:
    print(f'- {r["source"]}: {r["title"][:60]}... | {r["published_at"]}')