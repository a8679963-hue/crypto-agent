"""Quick test: can we reach Cloudflare Workers AI?"""
import os
import requests
from dotenv import load_dotenv

load_dotenv()

ACCOUNT_ID = os.getenv("CF_ACCOUNT_ID")
API_TOKEN = os.getenv("CF_API_TOKEN")
MODEL = os.getenv("CF_MODEL", "@cf/meta/llama-3.1-8b-instruct")

if not ACCOUNT_ID or not API_TOKEN:
    raise SystemExit("Missing CF_ACCOUNT_ID or CF_API_TOKEN in .env")

url = f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}/ai/v1/chat/completions"
headers = {"Authorization": f"Bearer {API_TOKEN}"}
payload = {
    "model": MODEL,
    "messages": [{"role": "user", "content": "Say hello in one word."}],
}

r = requests.post(url, headers=headers, json=payload, timeout=30)
print("status:", r.status_code)
print(r.text[:500])
