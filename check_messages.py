from database import get_conn

with get_conn() as conn:
    rows = conn.execute(
        "SELECT id, llm_message FROM analyses WHERE id = 32"
    ).fetchall()
    for r in rows:
        print(f"--- id={r['id']} ---")
        print(r["llm_message"])
    if not rows:
        print("No row with id=32")