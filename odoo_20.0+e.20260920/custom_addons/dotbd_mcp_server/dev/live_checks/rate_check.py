"""Fire parallel requests at a multi-worker server: the limit must hold across workers."""
import json, sys, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
KEY = open(sys.argv[1]).read().strip(); LIMIT = int(sys.argv[2])
def one(_):
    req = urllib.request.Request('http://localhost:8182/dotbd/mcp', data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}).encode(),
                                 headers={'Authorization': 'Bearer ' + KEY, 'Content-Type': 'application/json'})
    try:
        return urllib.request.urlopen(req, timeout=60).status
    except urllib.error.HTTPError as e:
        return e.code
with ThreadPoolExecutor(12) as pool:
    print(Counter(pool.map(one, range(LIMIT * 3))))
