"""Which tests notice when the source is broken? Usage: mutants.py plan | run SHARD SHARDS SECONDS"""
import ast,collections,concurrent.futures as cf,json,os,random,re,shutil,signal,sqlite3,subprocess,sys,threading,time
from pathlib import Path
ROOT=Path.cwd(); SRC=ROOT/'src/duress'; PY=sys.executable; OUT=Path(os.environ.get('OUT','out')); OUT.mkdir(exist_ok=True)
CMP={ast.Eq:'!=',ast.NotEq:'==',ast.Lt:'<=',ast.LtE:'<',ast.Gt:'>=',ast.GtE:'>',ast.In:'not in',ast.NotIn:'in',ast.Is:'is not',ast.IsNot:'is'}
def mutants(path):
    src=path.read_text(); tree=ast.parse(src); lines=src.splitlines(True); off=[0]
    for l in lines: off.append(off[-1]+len(l.encode()))
    b=src.encode(); pos=lambda n:(off[n.lineno-1]+n.col_offset,off[n.end_lineno-1]+n.end_col_offset)
    doc={id(n.body[0].value) for n in ast.walk(tree) if isinstance(n,(ast.Module,ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.body and isinstance(n.body[0],ast.Expr)}
    ann=set(); fstr=set()
    for n in ast.walk(tree):
        for a in ('annotation','returns'):
            if getattr(n,a,None) is not None: ann|={id(x) for x in ast.walk(getattr(n,a))}
        if isinstance(n,ast.JoinedStr): fstr|={id(x) for x in ast.walk(n)}
    out=[]
    def add(n,new,kind):
        s,e=pos(n); out.append((n.lineno,s,e,new,kind))
    for n in ast.walk(tree):
        if id(n) in ann or id(n) in fstr or id(n) in doc: continue
        if isinstance(n,ast.Compare) and len(n.ops)==1:
            l,r=pos(n.left)[1],pos(n.comparators[0])[0]
            out.append((n.lineno,l,r,f' {CMP[type(n.ops[0])]} ' if type(n.ops[0]) in CMP else ' == ','compare')) if b[l:r].count(b'(')==b[l:r].count(b')')==0 and b'\n' not in b[l:r] else None
        elif isinstance(n,ast.BoolOp):
            l,r=pos(n.values[0])[1],pos(n.values[1])[0]
            if len(n.values)==2 and b'(' not in b[l:r] and b')' not in b[l:r] and b'\n' not in b[l:r]: out.append((n.lineno,l,r,' or ' if isinstance(n.op,ast.And) else ' and ','boolop'))
        elif isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.Not): add(n,'bool('+b[slice(*pos(n.operand))].decode()+')','not')
        elif isinstance(n,ast.Constant):
            if n.value is True or n.value is False: add(n,str(not n.value),'bool')
            elif isinstance(n.value,int): add(n,str(n.value+1),'int')
            elif isinstance(n.value,str) and n.value and n.lineno==n.end_lineno: add(n,repr(n.value+'XX'),'str')
        elif isinstance(n,ast.Return) and n.value is not None and not(isinstance(n.value,ast.Constant) and n.value.value is None): add(n,'return None','return')
        elif isinstance(n,ast.Raise): add(n,'pass','raise')
    return b,out
def valid(b,m):
    x=b[:m[1]]+m[3].encode()+b[m[2]:]
    try: compile(x,'m','exec'); return x
    except SyntaxError: return None
def plan():
    cmd=[PY,'-m','pytest','-q','-p','no:cacheprovider','-m','not browser','--cov=duress','--cov-context=test','--cov-report=','--junitxml',str(OUT/'cov.xml'),'tests/unit','tests/integration','targets',
         '--ignore=tests/integration/test_investigation_e2e.py','--ignore=tests/integration/test_matrix_m2.py','--ignore=tests/integration/test_differential.py','--ignore=tests/integration/test_reduce.py','--ignore=tests/integration/test_matrix_fast.py','--ignore=tests/integration/test_naive_fix_matrix.py']
    print(subprocess.run(cmd,capture_output=True,text=True).stdout[-1500:])
    import xml.etree.ElementTree as E
    slow=set(); every=[]
    for c in E.parse(OUT/'cov.xml').iter('testcase'):
        k=(c.get('classname'),c.get('name')); every.append(k)
        if float(c.get('time'))>1.0 or len(c): slow.add(k)
    db=sqlite3.connect('.coverage'); ctx=dict(db.execute('select id,context from context')); files=dict(db.execute('select id,path from file'))
    from coverage.numbits import numbits_to_nums
    cov=collections.defaultdict(lambda:collections.defaultdict(set))
    for f,c,nb in db.execute('select file_id,context_id,numbits from line_bits'):
        t=ctx[c].split('|')[0]
        if t:
            for l in numbits_to_nums(nb): cov[str(Path(files[f]).relative_to(ROOT))][l].add(t)
    # arcs when branch data is on are not used
    def key(t): p,_,n=t.partition('::'); return (p[:-3].replace('/','.'),n.replace('::','.'))
    ok=lambda t:key(t) not in slow
    allm=[]
    for p in sorted(SRC.rglob('*.py')):
        rel=str(p.relative_to(ROOT)); b,ms=mutants(p); c=cov.get(rel,{})
        whole=sorted({t for s in c.values() for t in s if ok(t)})
        for m in ms:
            ts=sorted(t for t in c.get(m[0],()) if ok(t)); lvl='line'
            if not ts: ts=whole; lvl='module'
            if len(ts)>250: ts=random.Random(m[1]).sample(ts,250)
            if ts and valid(b,m): allm.append(dict(file=rel,line=m[0],s=m[1],e=m[2],new=m[3],kind=m[4],tests=ts,level=lvl))
    random.Random(7).shuffle(allm); json.dump(allm,open(OUT/'plan.json','w'))
    json.dump(dict(tests=['::'.join(k) for k in every],slow=sorted('::'.join(k) for k in slow),covering=sorted({t for f in cov.values() for s in f.values() for t in s})),open(OUT/'tests.json','w'))
    print(len(allm),'mutants',collections.Counter(m['kind'] for m in allm),collections.Counter(m['level'] for m in allm),len(slow),'slow of',len(every))
def run(shard,shards,seconds):
    ms=json.load(open(OUT/'plan.json'))[shard::shards]; end=time.time()+seconds; out=open(OUT/f'res{shard}.jsonl','w'); lock=threading.Lock(); it=iter(ms); n=[0]
    def worker(w):
        d=Path(f'/tmp/mut{w}'); shutil.rmtree(d,ignore_errors=True); shutil.copytree(ROOT,d,ignore=shutil.ignore_patterns('.git','.venv','out'),symlinks=True)
        env={**os.environ,'PYTHONPATH':str(d/'src'),'DURESS_HOME':f'/tmp/muthome{w}','PYTHONDONTWRITEBYTECODE':'1'}
        def tests(m,**k):
            shutil.rmtree(env['DURESS_HOME'],ignore_errors=True)
            p=subprocess.Popen([PY,'-m','pytest','-q','-p','no:cacheprovider','--tb=no','-rfE',*m],cwd=d,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,start_new_session=True)
            try: return p.communicate(timeout=60)[0]
            except subprocess.TimeoutExpired:
                try: os.killpg(p.pid,signal.SIGKILL)
                except OSError: pass
                p.wait(); return None
        while time.time()<end:
            with lock: m=next(it,None)
            if m is None: return
            f=d/m['file']; b=f.read_bytes(); f.write_bytes(b[:m['s']]+m['new'].encode()+b[m['e']:])
            try: o=tests(m['tests'])
            finally: f.write_bytes(b)
            if o is None: r=dict(status='timeout',killers=[])
            else:
                k=re.findall(r'^(?:FAILED|ERROR) (\S+::.*?)(?: - .*)?$',o,re.M); ran=re.search(r'\d+ (passed|failed|error)',o)
                r=dict(status='killed' if k else 'survived' if ran and 'failed' not in o and 'error' not in o.splitlines()[-1] else 'broken',killers=k)
            with lock:
                out.write(json.dumps({**{x:m[x] for x in('file','line','new','kind','level')},'ran':m['tests'],**r})+'\n'); out.flush(); n[0]+=1
    with cf.ThreadPoolExecutor(4) as ex: list(ex.map(worker,range(4)))
    print(n[0],'of',len(ms),'mutants run')
if sys.argv[1]=='plan': plan()
else: run(*map(int,sys.argv[2:5]))
