"""Explicit backends; never falls back from MCP to Gmail API."""
import json
import os
import urllib.request
from pathlib import Path

class FixtureBackend:
    name = 'fixture'
    def __init__(self, path):
        self.path = Path(path)
        self.data = json.loads(self.path.read_text(encoding='utf-8'))
        self.account = self.data['account']
    def snapshot(self):
        return self.data['messages']
    def apply(self, action, prefix):
        row = next(m for m in self.data['messages'] if m['id'] == action['messageId'])
        labels = set(row['labelIds'])
        labels.add(prefix + '/' + action['category'])
        if action['markRead']: labels.discard('UNREAD')
        row['labelIds'] = sorted(labels)
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding='utf-8')

class MCPBackend:
    """HTTP MCP adapter for an explicitly configured gateway contract.

    Gateway tools: mailbox_snapshot (complete messages + account),
    mailbox_modify_message (exact ID, addLabelNames, removeLabelIds).
    OAuth tokens owned by Codex are NOT exported to this client.
    """
    name = 'mcp'
    def __init__(self, config):
        self.config = config
        self.url = config['url']
        if not self.url.startswith('https://'):
            raise ValueError('MCP endpoint requires HTTPS')
        self.session = None
        self.counter = 0
        self.rpc('initialize', {'protocolVersion':'2024-11-05', 'capabilities':{},
                 'clientInfo':{'name':'personal-mail-agent','version':'1.0'}})
        self.rpc('notifications/initialized', {}, notification=True)
        result = self.call('mailbox_snapshot', {})
        if result.get('paginationComplete') is not True:
            raise ValueError('Gateway must return a complete snapshot')
        self.account = result['account']
    def rpc(self, method, params, notification=False):
        self.counter += 1
        payload = {'jsonrpc':'2.0','method':method,'params':params}
        if not notification: payload['id'] = self.counter
        headers = {'Content-Type':'application/json','Accept':'application/json, text/event-stream'}
        token = os.environ.get(self.config.get('tokenEnv','MCP_ACCESS_TOKEN'))
        if token: headers['Authorization'] = 'Bearer ' + token
        if self.session: headers['Mcp-Session-Id'] = self.session
        req = urllib.request.Request(self.url, json.dumps(payload).encode(), headers)
        with urllib.request.urlopen(req, timeout=60) as response:
            self.session = response.headers.get('Mcp-Session-Id', self.session)
            raw = response.read().decode()
        if notification: return None
        if raw.startswith('event:') or raw.startswith('data:'):
            packets = [json.loads(line[5:].strip()) for line in raw.splitlines() if line.startswith('data:')]
            data = next(p for p in packets if p.get('id') == self.counter)
        else: data = json.loads(raw)
        if 'error' in data: raise RuntimeError('MCP rejected request: ' + str(data['error']))
        return data['result']
    def call(self, name, arguments):
        result = self.rpc('tools/call', {'name':name,'arguments':arguments})
        if result.get('isError'): raise RuntimeError('MCP tool rejected request')
        if 'structuredContent' in result: return result['structuredContent']
        return json.loads(next(c['text'] for c in result['content'] if c['type']=='text'))
    def snapshot(self):
        result = self.call('mailbox_snapshot', {})
        if result.get('paginationComplete') is not True or result['account'] != self.account:
            raise ValueError('Incomplete snapshot or changed account')
        return result['messages']
    def apply(self, action, prefix):
        self.call('mailbox_modify_message', {'messageId':action['messageId'],
                  'addLabelNames':[prefix+'/'+action['category']],
                  'removeLabelIds':['UNREAD'] if action['markRead'] else []})
