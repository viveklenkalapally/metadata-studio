"""Run on localhost only. No external network, cookies, telemetry or accounts."""
import argparse, secrets, json, webbrowser, re, threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qs,quote
from cleaner import analyze, MediaError, tools_available

ROOT=Path(__file__).resolve().parent
MAX=256*1024*1024
TOKEN=secrets.token_hex(32)
LOCK=threading.Lock()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def safe_host(self):
        return self.headers.get('Host','')==f'127.0.0.1:{self.server.server_port}'
    def reply(self,status,data,mime='application/json',extra=None):
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'")
        for k,v in (extra or {}).items(): self.send_header(k,v)
        self.end_headers(); self.wfile.write(data)
    def error(self,status,message): self.reply(status,json.dumps({'error':message}).encode())
    def do_GET(self):
        if not self.safe_host(): return self.error(403,'Localhost only.')
        route=urlsplit(self.path).path
        if route=='/':
            html=(ROOT/'index.html').read_text(encoding='utf-8').replace('__TOKEN__',TOKEN)
            return self.reply(200,html.encode(),'text/html; charset=utf-8')
        if route in ('/style.css','/app.js'):
            typ='text/css' if route.endswith('.css') else 'text/javascript'
            return self.reply(200,(ROOT/route[1:]).read_bytes(),typ)
        if route=='/health': return self.reply(200,json.dumps({'status':'ok','video':tools_available(),'max_bytes':MAX}).encode())
        return self.error(404,'Not found.')
    def do_POST(self):
        if not self.safe_host() or self.headers.get('X-Local-Token')!=TOKEN or self.headers.get('Origin') not in (None,f'http://127.0.0.1:{self.server.server_port}'):
            return self.error(403,'Invalid local request.')
        url=urlsplit(self.path)
        if url.path not in ('/inspect','/clean'): return self.error(404,'Not found.')
        try: n=int(self.headers.get('Content-Length','0'))
        except ValueError: return self.error(400,'Invalid request size.')
        if n<=0 or n>MAX: return self.error(413,'File must be between 1 byte and 256 MiB.')
        name=parse_qs(url.query).get('name',['file'])[0]
        name=re.sub(r'[^a-zA-Z0-9._ -]','_',name.replace('\\','/').split('/')[-1])[:180] or 'file'
        try:
            with LOCK:
                data=self.rfile.read(n)
                if len(data)!=n: raise MediaError('Incomplete upload.')
                result,report=analyze(data,name,clean=url.path=='/clean')
            if url.path=='/inspect': return self.reply(200,json.dumps(report).encode())
            ext={'JPEG':'.jpg','PNG':'.png','WebP':'.webp','MP4':'.mp4','MOV':'.mov'}[report['format']]
            dest=Path(name).stem+'_clean'+ext
            return self.reply(200,result,'application/octet-stream',{'Content-Disposition':"attachment; filename*=UTF-8''"+quote(dest)})
        except MediaError as e: return self.error(422,str(e))
        except (OSError, ValueError): return self.error(422,'Unable to process this media safely. Original left unchanged.')
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8766); parser.add_argument('--no-browser',action='store_true')
    args=parser.parse_args()
    with ThreadingHTTPServer(('127.0.0.1',args.port),Handler) as server:
        url=f'http://127.0.0.1:{server.server_port}/'
        print('Metadata Cleaner running at '+url+' — close this window or press Ctrl+C to stop.',flush=True)
        if not args.no_browser: webbrowser.open(url)
        try: server.serve_forever()
        except KeyboardInterrupt: pass
if __name__=='__main__': main()
