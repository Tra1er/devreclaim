from __future__ import annotations
import argparse, json, secrets, threading, webbrowser, sys, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from . import __version__
from .scanner import scan, suggestions

WEB=Path(__file__).parent/'web'
class State:
    def __init__(self):
        self.lock=threading.Lock(); self.cancel=threading.Event(); self.status={'state':'idle'}
    def start(self,paths):
        with self.lock:
            if self.status['state']=='running': return False
            self.cancel=threading.Event(); self.status={'state':'running','progress':{}}
        def progress(p):
            with self.lock: self.status['progress']=p
        def run():
            try:
                report=scan(paths,self.cancel,progress)
                with self.lock: self.status={'state':'done','report':report}
            except Exception as e:
                with self.lock: self.status={'state':'error','message':str(e)}
        threading.Thread(target=run,daemon=True).start(); return True

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def reply(self,code,body,content_type='application/json'):
        if isinstance(body,dict) or isinstance(body,list): body=json.dumps(body,ensure_ascii=True).encode()
        if isinstance(body,str): body=body.encode()
        self.send_response(code); self.send_header('Content-Type',content_type); self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('X-Frame-Options','DENY'); self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"); self.end_headers(); self.wfile.write(body)
    def valid_host(self): return self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}'
    def authorized(self): return secrets.compare_digest(self.headers.get('X-DevReclaim-Token',''),self.server.token)
    def do_GET(self):
        if not self.valid_host(): return self.reply(403,{'error':'Invalid host'})
        p=urlsplit(self.path).path
        assets={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8'),'/demo.json':('demo.json','application/json')}
        if p in assets:
            name,mime=assets[p]; return self.reply(200,(WEB/name).read_bytes(),mime)
        if not self.authorized(): return self.reply(403,{'error':'Missing local session token'})
        if p=='/api/info': return self.reply(200,{'version':__version__,'home':str(Path.home()),'suggestions':suggestions()})
        if p=='/api/status':
            with self.server.state.lock: return self.reply(200,self.server.state.status)
        return self.reply(404,{'error':'Not found'})
    def do_POST(self):
        if not self.valid_host() or not self.authorized() or self.headers.get('Origin') not in (None,f'http://127.0.0.1:{self.server.server_port}'):
            return self.reply(403,{'error':'Invalid local session'})
        p=urlsplit(self.path).path
        if p=='/api/cancel':
            self.server.state.cancel.set(); return self.reply(200,{'ok':True})
        if p=='/api/scan':
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=100000: raise ValueError('Invalid request length')
                body=json.loads(self.rfile.read(n)); paths=body['paths']
                if not isinstance(paths,list) or not 1<=len(paths)<=50 or not all(isinstance(x,str) and 0<len(x)<=4096 and '\x00' not in x for x in paths): raise ValueError('Choose 1–50 valid paths')
                if not all(Path(os.path.expanduser(x)).is_absolute() for x in paths): raise ValueError('Use absolute folder paths')
            except (ValueError,TypeError,KeyError) as e: return self.reply(400,{'error':str(e)})
            if not self.server.state.start(paths): return self.reply(409,{'error':'A scan is already running'})
            return self.reply(202,{'ok':True})
        return self.reply(404,{'error':'Not found'})

def main():
    parser=argparse.ArgumentParser(description='DevReclaim — read-only local developer storage inventory'); parser.add_argument('--version',action='version',version=__version__); sub=parser.add_subparsers(dest='command'); cli=sub.add_parser('scan',help='Scan directories and print JSON'); cli.add_argument('paths',nargs='+'); cli.add_argument('--known',action='store_true',help='Also scan detected tool locations'); ui=sub.add_parser('ui',help='Launch local dashboard'); ui.add_argument('--no-browser',action='store_true'); args=parser.parse_args()
    if args.command=='scan':
        paths=args.paths+[x['path'] for x in suggestions()] if args.known else args.paths
        try: print(json.dumps(scan(paths),indent=2,ensure_ascii=True))
        except KeyboardInterrupt: return 130
        return 0
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler); server.token=secrets.token_urlsafe(32); server.state=State(); url=f'http://127.0.0.1:{server.server_port}/#{server.token}'
    print(f'DevReclaim {__version__}\nOpen: {url}\nLocal only. Ctrl+C to stop.',flush=True)
    if not getattr(args,'no_browser',False): webbrowser.open(url)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.state.cancel.set(); server.server_close()
    return 0
if __name__=='__main__': sys.exit(main())
