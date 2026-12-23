import io
import json
import unittest
import urllib.error
from gmail_agent.backend import MCPBackend, NoMCPRedirect

class Response(io.BytesIO):
    def __init__(self, data, headers=None):
        super().__init__(data); self.headers=headers or {}

class Endpoint:
    def __init__(self, pages, sse=False):
        self.pages=iter(pages); self.requests=[]; self.sse=sse
    def open(self, request, timeout):
        payload=json.loads(request.data); self.requests.append((payload,request.headers))
        if payload['method']=='notifications/initialized': return Response(b'')
        if payload['method']=='initialize': result={'protocolVersion':'2025-03-26'}
        elif payload['method']=='tools/list': result=next(self.pages)
        else: raise AssertionError('Inspection must not call mail tools')
        data={'jsonrpc':'2.0','id':payload['id'],'result':result}
        if self.sse and payload['method']=='tools/list':
            raw=(': heartbeat'+chr(10)+'data: '+json.dumps({'jsonrpc':'2.0','method':'notifications/progress'})+chr(10)*2+
                 'event: message'+chr(10)+'data: '+json.dumps(data)+chr(10)*2).encode()
            return Response(raw,{'Content-Type':'text/event-stream'})
        return Response(json.dumps(data).encode(),{'Mcp-Session-Id':'synthetic-session'})

class InspectionTests(unittest.TestCase):
    def test_only_lists_tools_and_follows_empty_page(self):
        endpoint=Endpoint([{'tools':[],'nextCursor':'page2'},
                           {'tools':[{'name':'search_threads','inputSchema':{'type':'object'}}]}])
        backend=MCPBackend({'url':'https://example.invalid/mcp'},inspect_only=True,opener=endpoint)
        report=backend.inspect()
        self.assertFalse(report['gatewayNamesPresent'])
        self.assertFalse(report['mailboxVerified'])
        self.assertEqual(report['tools'][0]['name'],'search_threads')
        self.assertEqual(endpoint.requests[-1][0]['params'],{'cursor':'page2'})
        self.assertEqual(endpoint.requests[-1][1]['Mcp-session-id'],'synthetic-session')
        self.assertEqual(endpoint.requests[-1][1]['Mcp-protocol-version'],'2025-03-26')
    def test_sse_ignores_notification_and_returns_matching_response(self):
        endpoint=Endpoint([{'tools':[]}],sse=True)
        backend=MCPBackend({'url':'https://example.invalid/mcp'},inspect_only=True,opener=endpoint)
        self.assertEqual(backend.inspect()['tools'],[])
    def test_multiline_sse_data(self):
        raw='data: {"jsonrpc":"2.0",'+chr(10)+'data: "id":3,"result":{}}'+chr(10)*2
        self.assertEqual(MCPBackend.read_sse(Response(raw.encode()),3)['id'],3)
    def test_duplicate_cursor_or_tool_rejected(self):
        for pages in ([{'tools':[],'nextCursor':'same'},{'tools':[],'nextCursor':'same'}],
                      [{'tools':[{'name':'x'},{'name':'x'}]}]):
            backend=MCPBackend({'url':'https://example.invalid/mcp'},inspect_only=True,opener=Endpoint(pages))
            with self.assertRaises(ValueError): backend.inspect()
    def test_wrong_response_id_rejected(self):
        class WrongEndpoint:
            def open(self, request, timeout): return Response(b'{"jsonrpc":"2.0","id":999,"result":{}}')
        with self.assertRaises(RuntimeError):
            MCPBackend({'url':'https://example.invalid/mcp'},inspect_only=True,opener=WrongEndpoint())
    def test_transport_error_does_not_echo_private_response(self):
        class FailedEndpoint:
            def open(self, request, timeout): raise urllib.error.URLError('private provider details')
        with self.assertRaises(RuntimeError) as error:
            MCPBackend({'url':'https://example.invalid/mcp'},inspect_only=True,opener=FailedEndpoint())
        self.assertNotIn('private provider details',str(error.exception))
    def test_redirect_and_unsafe_urls_rejected(self):
        self.assertIsNone(NoMCPRedirect().redirect_request(None,None,302,'',{},'https://elsewhere.example.invalid'))
        for url in ('http://example.invalid','https://example.invalid?query=1','https://example.invalid/#fragment'):
            with self.assertRaises(ValueError): MCPBackend({'url':url},inspect_only=True)
