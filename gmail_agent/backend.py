"""Explicit backends; never falls back from MCP to Gmail API."""
import json
import os
import urllib.request
import urllib.error
from urllib.parse import urlsplit
from pathlib import Path

class NoMCPRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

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
    def __init__(self, config, inspect_only=False, opener=None):
        self.config = config
        self.url = config['url']
        parsed = urlsplit(self.url)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError('MCP endpoint requires HTTPS without credentials, query or fragment')
        self.opener = opener or urllib.request.build_opener(NoMCPRedirect())
        self.session = None
        self.counter = 0
        self.protocol = '2024-11-05'
        initialized = self.rpc('initialize', {'protocolVersion':self.protocol, 'capabilities':{},
                 'clientInfo':{'name':'inbox-butler','version':'1.0'}})
        self.protocol = initialized.get('protocolVersion',self.protocol)
        if self.protocol not in {'2024-11-05','2025-03-26','2025-06-18'}:
            raise ValueError('Unsupported MCP protocol version')
        self.rpc('notifications/initialized', {}, notification=True)
        if inspect_only: return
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
        if method != 'initialize': headers['MCP-Protocol-Version'] = self.protocol
        req = urllib.request.Request(self.url, json.dumps(payload).encode(), headers)
        try:
            with self.opener.open(req, timeout=60) as response:
                self.session = response.headers.get('Mcp-Session-Id', self.session)
                if notification: return None
                if 'text/event-stream' in response.headers.get('Content-Type',''):
                    data = self.read_sse(response,self.counter)
                else:
                    raw = response.read(8_000_001)
                    if len(raw)>8_000_000: raise ValueError('Response exceeds limit')
                    data = json.loads(raw)
        except (urllib.error.URLError, ValueError, TimeoutError):
            raise RuntimeError('MCP transport failed; check connectivity, authentication and response format') from None
        if not isinstance(data,dict) or data.get('jsonrpc')!='2.0' or data.get('id') != self.counter:
            raise RuntimeError('MCP response does not match request')
        if 'error' in data: raise RuntimeError('MCP rejected request; no alternate backend used')
        if 'result' not in data: raise RuntimeError('MCP response has no result')
        return data['result']

    @staticmethod
    def read_sse(response, request_id):
        event=[]; total=0
        while True:
            line=response.readline(8_000_001)
            total+=len(line)
            if total>8_000_000: raise ValueError('SSE response exceeds limit')
            if not line or line.strip()==b'':
                if event:
                    packet=json.loads(chr(10).join(event))
                    if isinstance(packet,dict) and packet.get('id')==request_id: return packet
                    event=[]
                if not line: raise ValueError('SSE closed without matching response')
            elif line.startswith(b'data:'):
                event.append(line[5:].decode('utf-8').lstrip(' ' ).rstrip(chr(10)+chr(13)))

    def inspect(self):
        tools=[]; cursor=None; seen=set()
        for _ in range(100):
            page=self.rpc('tools/list', {'cursor':cursor} if cursor else {})
            if not isinstance(page,dict) or not isinstance(page.get('tools'),list):
                raise ValueError('Invalid MCP tool list')
            tools.extend(page['tools'])
            cursor=page.get('nextCursor')
            if not cursor: break
            if not isinstance(cursor,str) or cursor in seen: raise ValueError('Repeated or invalid MCP cursor')
            seen.add(cursor)
        else: raise ValueError('MCP tool pagination exceeds limit')
        names=[t.get('name') for t in tools]
        if any(not isinstance(n,str) or not n for n in names) or len(names)!=len(set(names)):
            raise ValueError('Invalid or duplicate MCP tool names')
        required={'mailbox_snapshot','mailbox_modify_message'}
        return {'mode':'tools-only inspection','protocolVersion':self.protocol,
                'tools':[{'name':t['name'],'inputSchema':t.get('inputSchema',{})} for t in tools],
                'missingGatewayTools':sorted(required-set(names)),
                'gatewayNamesPresent':required.issubset(names),
                'mailboxVerified':False,
                'note':'Tool names do not establish compatible arguments, mailbox behavior or authorization. No mail tools called.'}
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
