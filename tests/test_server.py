import json, os, tempfile, threading, time, unittest, urllib.request, urllib.error
from pathlib import Path
from http.server import ThreadingHTTPServer
from devreclaim.__main__ import Handler, State

class ServerTests(unittest.TestCase):
    def setUp(self):
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.server.state=State(); self.server.token='test-token'; self.url=f'http://127.0.0.1:{self.server.server_port}'
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True); self.thread.start()
        self.addCleanup(self.close)
    def close(self):
        self.server.state.cancel.set(); self.server.shutdown(); self.server.server_close(); self.thread.join()
    def request(self,path,body=None,token=True,headers=None):
        h={'X-DevReclaim-Token':'test-token'} if token else {}; h.update(headers or {})
        data=None if body is None else json.dumps(body).encode()
        if data is not None: h['Content-Type']='application/json'
        return urllib.request.urlopen(urllib.request.Request(self.url+path,data=data,headers=h),timeout=10)
    def test_assets_and_auth(self):
        for path in ('/','/style.css','/app.js','/demo.json'):
            with self.request(path,token=False) as r: self.assertEqual(r.status,200); self.assertTrue(r.read())
        with self.assertRaises(urllib.error.HTTPError) as e: self.request('/api/status',token=False)
        self.assertEqual(e.exception.code,403)
        with self.assertRaises(urllib.error.HTTPError) as e: self.request('/api/scan',{'paths':[]},headers={'Origin':'https://example.com'})
        self.assertEqual(e.exception.code,403)
        with self.assertRaises(urllib.error.HTTPError) as e: self.request('/',headers={'Host':'evil.example'})
        self.assertEqual(e.exception.code,403)
    def test_scan_roundtrip(self):
        base=Path.cwd().anchor if os.name=='nt' else None
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            root=Path(tmp).resolve(); (root/'app/node_modules').mkdir(parents=True); (root/'app/package.json').write_text('{}'); (root/'app/node_modules/data').write_bytes(b'x'*1024)
            with self.request('/api/scan',{'paths':[str(root)]}) as r: self.assertEqual(r.status,202)
            for _ in range(100):
                with self.request('/api/status') as r: data=json.load(r)
                if data['state']!='running': break
                time.sleep(.025)
            self.assertEqual(data['state'],'done'); self.assertEqual(data['report']['counts']['review_bytes'],1024)
            self.assertEqual(data['report']['items'][0]['children'][0]['bytes'],1024)
            self.assertTrue((root/'app/node_modules/data').exists())
    def test_invalid_scan(self):
        for body in ({'paths':[]},{'paths':['relative/path']},{'paths':'not-a-list'}):
            with self.assertRaises(urllib.error.HTTPError) as e: self.request('/api/scan',body)
            self.assertEqual(e.exception.code,400)
