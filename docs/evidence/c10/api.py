"""Tiny HTTP client for the C10 trials: prints UTC time, request, status and body."""
import json, sys, urllib.request, urllib.error
from datetime import datetime, UTC
BASE = "http://127.0.0.1:8010"
def call(method, path, body=None, headers=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            status, text = r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        status, text = e.code, e.read().decode()
    except Exception as e:
        status, text = "ERR", repr(e)
    ts = datetime.now(UTC).strftime("%H:%M:%S.%f")[:-3] + "Z"
    short = text if len(text) < 300 else text[:300] + "..."
    print(f"[{ts}] {method} {path} {json.dumps(body) if body else ''} -> {status} {short}", flush=True)
    try: return status, json.loads(text)
    except Exception: return status, text
if __name__ == "__main__":
    m, p = sys.argv[1], sys.argv[2]
    b = json.loads(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] else None
    h = json.loads(sys.argv[4]) if len(sys.argv) > 4 else None
    call(m, p, b, h)
