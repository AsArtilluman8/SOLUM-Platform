"""Trusted HOST SIMULATION adapter: no network, accounts or source writes."""
import json
import sys
import time

context = json.load(sys.stdin)
if sys.argv[1] == 'root':
    print(json.dumps({'decision': 'ACCEPT'}))
else:
    time.sleep(float(sys.argv[2]) if len(sys.argv) > 2 else 0)
    item = context['item']
    print(json.dumps({'type': 'turn.completed', 'usage': {
        'input_tokens': 11, 'cached_input_tokens': 3, 'output_tokens': 2}}))
    print(json.dumps({'packet': {'evidence': {'value': item['workItemId']},
        'gates': {'correct': True}, 'resultRevision': 'rev-' + item['workItemId'],
        'usage': {'input_tokens': 999999}}}))
