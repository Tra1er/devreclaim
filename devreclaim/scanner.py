"""Metadata-only scanner. No shell commands, content reads or filesystem writes."""
from __future__ import annotations
import os, stat, time, threading
from pathlib import Path
from dataclasses import dataclass
from collections import defaultdict
from typing import Callable

@dataclass(frozen=True)
class Rule:
    category: str
    risk: str
    reason: str
    advice: str

RULES = {
    'dependencies': Rule('Dependencies', 'rebuild', 'Installed dependencies or virtual environment', 'Confirm dependency manifests and lockfiles exist; reinstall with the original package manager if needed.'),
    'build': Rule('Build outputs', 'review', 'Likely generated build output or compiler cache', 'Verify it is generated and not checked-in or manually produced content.'),
    'cache': Rule('Tool caches', 'review', 'Recognized package/tool cache', 'Prefer the tool’s own cleanup command. Cached downloads may be needed offline.'),
    'sessions': Rule('Agent history', 'protect', 'Coding agent history, logs or project state', 'May contain conversations, memory and recovery data. Review retention inside the agent; do not blindly remove.'),
    'worktrees': Rule('Agent workspaces', 'protect', 'Agent-managed workspace or worktree directory', 'May contain uncommitted changes or unique commits. Inspect in the original agent and Git before any removal.'),
    'checkout': Rule('Linked checkouts', 'protect', 'Directory has a .git file (linked worktree or submodule)', 'May contain unique work. Verify Git status and ownership manually; this app does not check whether it is clean.'),
}

# Known locations are deliberately narrow; credentials/config roots are never suggested.
def known_locations(home=None, env=None):
    home = Path(home or Path.home()); env = os.environ if env is None else env
    codex = Path(env.get('CODEX_HOME') or home/'.codex').expanduser()
    claude = Path(env.get('CLAUDE_CONFIG_DIR') or home/'.claude').expanduser()
    cache = Path(env.get('XDG_CACHE_HOME') or home/'.cache').expanduser()
    items = [(codex/'sessions','sessions','Codex sessions'),(codex/'archived_sessions','sessions','Codex archived sessions'),(codex/'worktrees','worktrees','Codex worktrees (if present)'),(claude/'projects','sessions','Claude project history and memory'),(home/'.cursor'/'worktrees','worktrees','Cursor worktrees'),(home/'.npm'/'_cacache','cache','npm cache'),(cache/'pip','cache','pip cache'),(cache/'uv','cache','uv cache'),(home/'.cargo'/'registry'/'cache','cache','Cargo downloads'),(home/'Library'/'Caches'/'pip','cache','pip cache (macOS)'),(home/'Library'/'Caches'/'uv','cache','uv cache (macOS)')]
    local = env.get('LOCALAPPDATA')
    if local:
        local = Path(local); items += [(local/'npm-cache'/'_cacache','cache','npm cache (Windows)'),(local/'pip'/'Cache','cache','pip cache (Windows)'),(local/'uv'/'cache','cache','uv cache (Windows)')]
    if env.get('PIP_CACHE_DIR'): items.append((Path(env['PIP_CACHE_DIR']).expanduser(),'cache','Configured pip cache'))
    if env.get('UV_CACHE_DIR'): items.append((Path(env['UV_CACHE_DIR']).expanduser(),'cache','Configured uv cache'))
    return [(Path(os.path.abspath(p)), k, name) for p,k,name in items]

def is_link(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st,'st_file_attributes',0) & 0x400)

def safe_root(path):
    # Reject symlinks/junctions in the selected path, not just its final component.
    raw = Path(os.path.abspath(os.path.expanduser(str(path))))
    for component in reversed((raw, *raw.parents)):
        # A Windows drive root is a volume mount point, not a user-selected linked directory.
        if component == Path(component.anchor): continue
        if is_link(component.lstat()): raise ValueError(f'Linked or reparse-point path: {component}')
    if not stat.S_ISDIR(raw.lstat().st_mode): raise ValueError('Not a directory')
    return raw

def suggestions():
    out=[]; seen=set()
    for p,k,name in known_locations():
        key=os.path.normcase(str(p))
        if key in seen: continue
        seen.add(key)
        try: safe_root(p)
        except (OSError,ValueError): continue
        out.append({'path':str(p),'label':name,'category':RULES[k].category})
    return out

def inside(child, parent):
    try: return os.path.commonpath([os.path.normcase(str(child)),os.path.normcase(str(parent))]) == os.path.normcase(str(parent))
    except ValueError: return False

def has_file(p):
    try:
        s=p.lstat(); return not is_link(s) and stat.S_ISREG(s.st_mode)
    except OSError: return False

def has_dir(p):
    try:
        s=p.lstat(); return not is_link(s) and stat.S_ISDIR(s.st_mode)
    except OSError: return False

def classify(p, known):
    # Exact paths take precedence; never treat nested agent storage as disposable.
    if str(p) in known: return known[str(p)]
    if p.name == 'worktrees' and p.parent.name in {'.claude','.cursor','.codex'}: return 'worktrees'
    if has_file(p/'.git'): return 'checkout'
    name=p.name; parent=p.parent
    if name == 'node_modules': return 'dependencies' if has_file(parent/'package.json') else 'build'
    if name in {'.venv','venv','env'} and has_file(p/'pyvenv.cfg'): return 'dependencies'
    if name == 'vendor' and (has_file(parent/'composer.json') or has_file(parent/'go.mod')): return 'review_vendor'
    if name in {'__pycache__','.pytest_cache','.mypy_cache','.ruff_cache','.tox','.nox'}: return 'build'
    if name in {'.next','.nuxt','.svelte-kit','.parcel-cache','.turbo','.angular'} and has_file(parent/'package.json'): return 'build'
    if name in {'dist','build','coverage','out'} and any(has_file(parent/x) for x in ('package.json','pyproject.toml','setup.py','build.gradle','build.gradle.kts')): return 'build'
    if name == 'target' and (has_file(parent/'Cargo.toml') or has_file(parent/'pom.xml')): return 'build'
    if name in {'bin','obj'} and any(has_file(parent/x) for x in ('Directory.Build.props','Directory.Build.targets')): return 'build'
    if name == '.gradle' and any(has_file(parent/x) for x in ('build.gradle','build.gradle.kts','settings.gradle','settings.gradle.kts')): return 'build'
    return None
RULES['review_vendor'] = Rule('Dependencies','review','Vendored dependencies may be tracked or manually changed','Check version control and build requirements before touching vendored code.')

def scan(paths, cancel=None, progress: Callable|None=None, *, known=None, max_rows=5000):
    cancel=cancel or threading.Event(); start=time.monotonic(); errors=[]; counts=defaultdict(int); rows=[]; roots=[]; totals=defaultdict(lambda:{'bytes':0,'items':0}); seen=set(); last=0
    def issue(p,e):
        counts['errors']+=1
        if len(errors)<100: errors.append({'path':str(p),'message':str(e)})
    for value in paths:
        try: roots.append(safe_root(value))
        except (OSError,ValueError) as e: issue(value,e)
    unique=[]
    for p in sorted(set(roots),key=lambda p:len(p.parts)):
        if not any(inside(p,x) for x in unique): unique.append(p)
    known=known if known is not None else {str(p):k for p,k,_ in known_locations()}
    # Preserve protected classification when a user selects a subdirectory of known storage.
    def rule_for(p, selected_root=False):
        protected = next((k for a,k in known.items() if inside(p,Path(a)) and RULES[k].risk=='protect'),None)
        if protected: return protected
        # A manually selected subfolder of a linked checkout or agent workspace is still protected.
        for a in ((p, *p.parents) if selected_root else (p,)):
            if a.name=='worktrees' and a.parent.name in {'.claude','.cursor','.codex'}: return 'worktrees'
            if has_file(a/'.git'): return 'checkout'
        return next((k for a,k in known.items() if inside(p,Path(a))),None) or classify(p,known)
    def tick(p, force=False):
        nonlocal last
        now=time.monotonic()
        if progress and (force or now-last>.15):
            last=now; progress({'path':str(p),'files':counts['files'],'directories':counts['directories'],'bytes':counts['bytes'],'matches':counts['matches'],'errors':counts['errors']})
    def walk(root):
        try: device=root.lstat().st_dev
        except OSError as e: issue(root,e); return
        stack=[(root,None)]; active_rows=[]
        while stack and not cancel.is_set():
            p, owner=stack.pop()
            try:
                s=p.lstat()
                if is_link(s) or (os.name != 'nt' and s.st_dev != device): counts['skipped_links_or_mounts']+=1; continue
                if not stat.S_ISDIR(s.st_mode): continue
                counts['directories']+=1
                if p.name=='.git': counts['skipped_git_metadata']+=1; continue
                if owner is None:
                    k=rule_for(p,p==root)
                    if k:
                        rule=RULES[k]; owner={'path':str(p),'category':rule.category,'risk':rule.risk,'reason':rule.reason,'advice':rule.advice,'bytes':0,'files':0,'modified':s.st_mtime,'partial':False,'_children':{}}
                        active_rows.append(owner); counts['matches']+=1
                tick(p)
                with os.scandir(p) as entries:
                    for entry in entries:
                        if cancel.is_set(): break
                        try:
                            es=os.stat(entry.path,follow_symlinks=False) if os.name == 'nt' else entry.stat(follow_symlinks=False)
                            if is_link(es) or (os.name != 'nt' and es.st_dev != device): counts['skipped_links_or_mounts']+=1; continue
                            if stat.S_ISDIR(es.st_mode): stack.append((Path(entry.path),owner)); continue
                            if not stat.S_ISREG(es.st_mode): counts['skipped_special']+=1; continue
                            counts['files']+=1
                            # Hardlinked files counted once across the scan when stable inode IDs exist.
                            if es.st_nlink>1 and es.st_ino:
                                ident=(es.st_dev,es.st_ino)
                                if ident in seen: counts['skipped_hardlinks']+=1; continue
                                seen.add(ident)
                            counts['bytes']+=es.st_size
                            if owner is not None:
                                owner['bytes']+=es.st_size; owner['files']+=1; owner['modified']=max(owner['modified'],es.st_mtime)
                                first=Path(entry.path).relative_to(owner['path']).parts[0]
                                children=owner['_children']
                                # Bound per-finding detail memory; aggregate excess names rather than hiding their size.
                                if first not in children and len(children)>=2000: first='[other entries]'
                                children[first]=children.get(first,0)+es.st_size
                            tick(p)
                        except OSError as e:
                            issue(entry.path,e)
                            if owner is not None: owner['partial']=True
            except OSError as e:
                issue(p,e)
                if owner is not None: owner['partial']=True
        for row in active_rows:
            if cancel.is_set(): row['partial']=True
            row['children']=[{'name':name,'bytes':size} for name,size in sorted(row.pop('_children').items(),key=lambda x:-x[1])[:10]]
            totals[row['category']]['bytes']+=row['bytes']; totals[row['category']]['items']+=1
            counts['protected_bytes' if row['risk']=='protect' else 'review_bytes']+=row['bytes']
            rows.append(row)
    for root in unique:
        if cancel.is_set(): break
        walk(root)
    rows.sort(key=lambda r:r['bytes'], reverse=True); tick('',True)
    return {'version':1,'roots':[str(x) for x in unique],'cancelled':cancel.is_set(),'seconds':round(time.monotonic()-start,2),'counts':dict(counts),'categories':dict(totals),'items':rows[:max_rows],'omitted_items':max(0,len(rows)-max_rows),'errors':errors,'note':'Logical file bytes, not guaranteed freed disk space. No files deleted. Classifications are heuristics; Git status is not checked.'}
