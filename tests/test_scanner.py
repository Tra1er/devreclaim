import os, tempfile, threading, unittest
from pathlib import Path
from devreclaim.scanner import scan

class ScannerTests(unittest.TestCase):
    def setUp(self):
        base=Path.cwd().anchor if os.name=='nt' else None; self.tmp=tempfile.TemporaryDirectory(dir=base); self.addCleanup(self.tmp.cleanup); self.root=Path(self.tmp.name).resolve()
    def file(self,name,bytes=10):
        p=self.root/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(b'x'*bytes); return p
    def test_project_and_no_double_count(self):
        self.file('app/package.json',3); self.file('app/node_modules/pkg/data',100); self.file('app/node_modules/pkg/node_modules/other',50); self.file('app/dist/app.js',20); self.file('app/src/index.js',8)
        r=scan([self.root,self.root/'app'],known={}); self.assertEqual(len(r['roots']),1,r['errors']); self.assertIn('bytes',r['counts'],r); self.assertEqual(r['counts']['bytes'],181); self.assertEqual(r['counts']['review_bytes'],170); self.assertEqual(len(r['items']),2)
    def test_agent_protection(self):
        self.file('agent/workspaces/repo/.git',1); self.file('agent/workspaces/repo/package.json',3); self.file('agent/workspaces/repo/node_modules/file',200)
        a=self.root/'agent/workspaces'; r=scan([self.root],known={str(a):'worktrees'}); self.assertEqual(r['counts']['protected_bytes'],204); self.assertEqual(len(r['items']),1)
        r=scan([a/'repo/node_modules'],known={str(a):'worktrees'}); self.assertEqual(r['items'][0]['risk'],'protect')
    def test_linked_checkout(self):
        self.file('project/.git',8); self.file('project/code.py',20); r=scan([self.root],known={}); self.assertEqual(r['items'][0]['category'],'Linked checkouts'); self.assertEqual(r['items'][0]['risk'],'protect')
        self.file('project/node_modules/file',100); nested=scan([self.root/'project/node_modules'],known={}); self.assertEqual(nested['items'][0]['risk'],'protect')
    def test_unrelated_build_not_classified(self):
        self.file('photos/build/image.jpg',200); r=scan([self.root],known={}); self.assertEqual(r['items'],[])
    def test_virtualenv(self):
        self.file('app/.venv/pyvenv.cfg',8); self.file('app/.venv/lib/thing',20); r=scan([self.root],known={}); self.assertEqual(r['items'][0]['bytes'],28)
    def test_symlink(self):
        f=self.file('data/file',100); link=self.root/'alias'
        try: link.symlink_to(f)
        except OSError: self.skipTest('symlink permission unavailable')
        r=scan([self.root],known={}); self.assertEqual(r['counts']['bytes'],100); self.assertEqual(r['counts']['skipped_links_or_mounts'],1)
    def test_hardlink(self):
        f=self.file('data/file',100)
        try: os.link(f,self.root/'alias')
        except OSError: self.skipTest('hardlinks unavailable')
        info=f.stat(); alias_info=(self.root/'alias').stat()
        if not info.st_ino or info.st_nlink < 2 or (info.st_dev,info.st_ino)!=(alias_info.st_dev,alias_info.st_ino): self.skipTest('stable hardlink identifiers unavailable on this filesystem')
        r=scan([self.root],known={}); self.assertEqual(r['counts']['bytes'],100); self.assertEqual(r['counts']['skipped_hardlinks'],1)
    def test_cancel(self):
        self.file('app/package.json'); self.file('app/node_modules/data',100); flag=threading.Event(); flag.set(); r=scan([self.root],flag,known={}); self.assertTrue(r['cancelled']); self.assertEqual(r['items'],[])
    def test_invalid_root(self):
        r=scan([self.root/'missing'],known={}); self.assertEqual(r['counts']['errors'],1); self.assertEqual(r['roots'],[])
    def test_git_metadata(self):
        self.file('app/.git/objects/data',100); self.file('app/source.py',50); r=scan([self.root],known={}); self.assertEqual(r['counts']['bytes'],50); self.assertEqual(r['counts']['skipped_git_metadata'],1)
    def test_row_limit(self):
        self.file('a/__pycache__/x',10); self.file('b/__pycache__/x',20); r=scan([self.root],known={},max_rows=1); self.assertEqual(r['omitted_items'],1); self.assertEqual(r['counts']['review_bytes'],30); self.assertEqual(r['items'][0]['bytes'],20)
if __name__=='__main__': unittest.main()
