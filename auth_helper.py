"""OAuth callback helper for MCP servers already configured in Codex."""
import argparse, hmac, json, queue, re, shutil, subprocess, threading, time, webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlsplit

def authorization_details(url):
    p=urlsplit(url); q=parse_qs(p.query)
    if p.scheme!='https' or not p.hostname:
        raise ValueError('Authorization provider must use HTTPS')
    if len(q.get('redirect_uri',[]))!=1 or len(q.get('state',[]))!=1:
        raise ValueError('Authorization URL requires redirect_uri and state')
    redirect=q['redirect_uri'][0]; callback=urlsplit(redirect)
    if callback.scheme!='http' or callback.hostname not in {'127.0.0.1','localhost'}:
        raise ValueError('Only local HTTP callbacks are supported')
    if not callback.port or not callback.path or callback.query or callback.fragment or callback.username or callback.password:
        raise ValueError('Use a local callback with explicit port and path')
    return redirect,q['state'][0],p.hostname

def start_receiver(redirect,state,deliver):
    target=urlsplit(redirect); lock=threading.Lock(); consumed=threading.Event()
    class Callback(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_GET(self):
            p=urlsplit(self.path); q=parse_qs(p.query)
            states=q.get('state',[]); codes=q.get('code',[]); errors=q.get('error',[])
            if p.path!=target.path or len(states)!=1 or not hmac.compare_digest(states[0],state):
                self.send_error(400,'Invalid callback'); return
            if not ((len(codes)==1 and not errors) or (len(errors)==1 and not codes)):
                self.send_error(400,'Invalid authorization result'); return
            with lock:
                if consumed.is_set(): self.send_error(409,'Already received'); return
                try: deliver(redirect+'?'+p.query)
                except OSError: self.send_error(503,'Login unavailable'); return
                consumed.set()
            self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Cache-Control','no-store'); self.send_header('Referrer-Policy','no-referrer'); self.end_headers()
            self.wfile.write(b'<h2>Authorization received.</h2><p>Return to the terminal for the login result.</p>')
    server=ThreadingHTTPServer(('127.0.0.1',target.port),Callback)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    return server

def codex_command():
    executable=shutil.which('codex.cmd') or shutil.which('codex')
    if not executable: raise ValueError('Codex CLI is required')
    if Path(executable).suffix.lower() in {'.cmd','.bat','.ps1'}:
        entry=Path(executable).parent/'node_modules/@openai/codex/bin/codex.js'
        node=shutil.which('node')
        if entry.is_file() and node: return [node,str(entry)]
        raise ValueError('Use a standard Codex npm installation or a native Codex executable')
    return [executable]

def login(args):
    if not re.fullmatch(r'[A-Za-z0-9_-]+',args.server): raise ValueError('Invalid server name')
    command=codex_command()
    if args.callback_url:
        authorization_details('https://example.com/auth?state=validate&redirect_uri='+quote(args.callback_url,safe=''))
        command+=['-c','mcp_servers.'+args.server+'.oauth.callback_url='+json.dumps(args.callback_url)]
    command+=['mcp','login',args.server,'--no-browser']
    if args.scopes: command+=['--scopes',args.scopes]
    process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace')
    lines=queue.Queue(); receiver=None; success=False
    def read_output():
        for line in process.stdout: lines.put(line)
        lines.put(None)
    threading.Thread(target=read_output,daemon=True).start()
    deadline=time.monotonic()+args.timeout
    try:
        while time.monotonic()<deadline:
            try: line=lines.get(timeout=.2)
            except queue.Empty: continue
            if line is None: break
            if line.strip().startswith('https://') and receiver is None:
                redirect,state,provider=authorization_details(line.strip())
                def deliver(url):
                    process.stdin.write(url+chr(10)); process.stdin.flush()
                receiver=start_receiver(redirect,state,deliver)
                print('Callback ready: '+redirect,flush=True)
                print('Authorize with '+provider+'. Codex manages credentials.',flush=True)
                if args.no_open_browser: print(line.strip(),flush=True)
                elif not webbrowser.open(line.strip()): raise ValueError('Cannot open browser; use --no-open-browser')
            elif 'Successfully logged in' in line: success=True
            elif 'Dynamic client registration not supported' in line:
                print('Configure a pre-registered OAuth client in Codex first.',flush=True)
        if not success and process.poll() is None: process.terminate()
        code=process.wait(timeout=5)
        if success and code==0:
            print('MCP login succeeded. Verify a read-only tool call in Codex next.'); return 0
        print('Login incomplete; check provider error details or retry after resolving configuration.'); return 1
    finally:
        if receiver: receiver.shutdown(); receiver.server_close()
        if process.poll() is None: process.kill(); process.wait()
        process.stdin.close(); process.stdout.close()

def main():
    parser=argparse.ArgumentParser(description=__doc__); sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('doctor'); auth=sub.add_parser('login'); auth.add_argument('server')
    auth.add_argument('--callback-url'); auth.add_argument('--scopes'); auth.add_argument('--timeout',type=int,default=300)
    auth.add_argument('--no-open-browser',action='store_true'); args=parser.parse_args()
    if args.command=='doctor':
        try: available=bool(codex_command())
        except ValueError: available=False
        print(json.dumps({'codexAvailable':available,'credentialsStoredByHelper':False,'networkChecked':False})); return 0
    if args.timeout<=0: parser.error('timeout must be positive')
    try: return login(args)
    except (ValueError,OSError,subprocess.TimeoutExpired) as e: print('Cannot complete login: '+str(e)); return 1
    except KeyboardInterrupt: print('Login cancelled.'); return 130

if __name__=='__main__': raise SystemExit(main())
