import argparse, contextlib, io, socket, sys, tempfile, unittest, urllib.error, urllib.request
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
import auth_helper
from auth_helper import authorization_details, start_receiver

class CallbackTests(unittest.TestCase):
    def test_simulated_login_end_to_end(self):
        with socket.socket() as probe:
            probe.bind(('127.0.0.1',0)); port=probe.getsockname()[1]
        redirect='http://127.0.0.1:'+str(port)+'/callback'
        with tempfile.TemporaryDirectory() as folder:
            fake=Path(folder)/'fake_codex.py'
            lines=['import sys','from urllib.parse import urlencode',
                   'print("https://provider.example/authorize?"+urlencode({"redirect_uri":'+repr(redirect)+',"state":"expected"}),flush=True)',
                   'callback=sys.stdin.readline()',
                   'assert "state=expected" in callback and "code=example" in callback',
                   'print("Successfully logged in to MCP server",flush=True)']
            fake.write_text(chr(10).join(lines),encoding='utf-8')
            def browser(url):
                q=parse_qs(urlsplit(url).query)
                self.assertEqual(q['redirect_uri'],[redirect])
                urllib.request.urlopen(redirect+'?state=expected&code=example').read()
                return True
            args=argparse.Namespace(server='example',callback_url=None,scopes=None,timeout=5,no_open_browser=False)
            with patch.object(auth_helper,'codex_command',return_value=[sys.executable,str(fake)]),patch.object(auth_helper.webbrowser,'open',side_effect=browser),contextlib.redirect_stdout(io.StringIO()) as capture:
                self.assertEqual(auth_helper.login(args),0)
            self.assertIn('MCP login succeeded',capture.getvalue())
            self.assertNotIn('code=example',capture.getvalue())
    def test_reject_external_redirect(self):
        with self.assertRaises(ValueError): authorization_details('https://provider.example/auth?state=x&redirect_uri=https://example.com/callback')
    def test_requires_state(self):
        with self.assertRaises(ValueError): authorization_details('https://provider.example/auth?redirect_uri=http://127.0.0.1:5302/callback')
    def test_state_delivery_and_replay(self):
        with socket.socket() as probe:
            probe.bind(('127.0.0.1',0)); port=probe.getsockname()[1]
        redirect='http://127.0.0.1:'+str(port)+'/callback'; received=[]
        server=start_receiver(redirect,'expected',received.append)
        try:
            with self.assertRaises(urllib.error.HTTPError) as exc: urllib.request.urlopen(redirect+'?state=wrong&code=example')
            self.assertEqual(exc.exception.code,400); self.assertEqual(received,[])
            url=redirect+'?state=expected&code=example'
            self.assertEqual(urllib.request.urlopen(url).status,200); self.assertEqual(received,[url])
            with self.assertRaises(urllib.error.HTTPError) as exc: urllib.request.urlopen(url)
            self.assertEqual(exc.exception.code,409); self.assertEqual(received,[url])
        finally: server.shutdown(); server.server_close()
    def test_denial_forwarded(self):
        with socket.socket() as probe:
            probe.bind(('127.0.0.1',0)); port=probe.getsockname()[1]
        redirect='http://127.0.0.1:'+str(port)+'/callback'; received=[]
        server=start_receiver(redirect,'expected',received.append)
        try:
            url=redirect+'?state=expected&error=access_denied'
            self.assertEqual(urllib.request.urlopen(url).status,200); self.assertEqual(received,[url])
        finally: server.shutdown(); server.server_close()
