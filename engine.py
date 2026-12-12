"""Single-process educational page-backed database. No external database dependency."""
import json, struct, os, re, math
from bisect import bisect_left, bisect_right
from collections import OrderedDict
from copy import deepcopy
PAGE_SIZE=4096
ORDER=8

def encode(obj):
    raw=json.dumps(obj,ensure_ascii=False,allow_nan=False).encode()
    if len(raw)>PAGE_SIZE-4: raise ValueError('Page payload too large')
    return struct.pack('>I',len(raw))+raw+bytes(PAGE_SIZE-4-len(raw))

def decode(raw):
    if len(raw)!=PAGE_SIZE: raise ValueError('Truncated page')
    n=struct.unpack('>I',raw[:4])[0]
    if not 0<n<=PAGE_SIZE-4: raise ValueError('Invalid page length')
    return json.loads(raw[4:4+n])

class Pager:
    def __init__(self,path,capacity=16):
        if capacity<1: raise ValueError('Invalid cache capacity')
        self.path=path; self.capacity=capacity; self.cache=OrderedDict(); self.dirty=set()
        self.hits=self.misses=self.writes=0
        self.file=open(path,'r+b' if os.path.exists(path) else 'w+b')
        self.file.seek(0,2); size=self.file.tell()
        if size%PAGE_SIZE: raise ValueError('Invalid file size')
        self.count=size//PAGE_SIZE
        if not self.count: self.allocate({'magic':'MINIDB2','tables':{}}); self.flush()
        if self.get(0).get('magic')!='MINIDB2': raise ValueError('Wrong file format')
    def _write(self,p):
        self.file.seek(p*PAGE_SIZE); self.file.write(encode(self.cache[p])); self.dirty.remove(p); self.writes+=1
    def _trim(self):
        while len(self.cache)>self.capacity:
            p=next(iter(self.cache))
            if p in self.dirty: self._write(p)
            self.cache.pop(p)
    def get(self,p):
        if not 0<=p<self.count: raise ValueError('Invalid page ID')
        if p in self.cache: self.hits+=1
        else:
            self.misses+=1; self.file.seek(p*PAGE_SIZE); self.cache[p]=decode(self.file.read(PAGE_SIZE))
        self.cache.move_to_end(p); self._trim(); return deepcopy(self.cache[p])
    def put(self,p,obj):
        encode(obj)
        if not 0<=p<self.count: raise ValueError('Invalid page ID')
        self.cache[p]=deepcopy(obj); self.cache.move_to_end(p); self.dirty.add(p); self._trim()
    def allocate(self,obj):
        encode(obj); p=self.count; self.count+=1; self.put(p,obj); return p
    def flush(self):
        for p in sorted(self.dirty): self._write(p)
        self.file.flush(); os.fsync(self.file.fileno())
    def close(self): self.flush(); self.file.close()

class BPlusTree:
    def __init__(self,pager,root): self.p=pager; self.root=root
    @staticmethod
    def leaf(): return {'leaf':True,'keys':[],'rows':[],'next':None}
    def find(self,key):
        p=self.root
        while True:
            n=self.p.get(p)
            if n['leaf']: return p,n
            p=n['children'][bisect_right(n['keys'],key)]
    def search(self,key):
        _,n=self.find(key); i=bisect_left(n['keys'],key)
        return n['rows'][i] if i<len(n['keys']) and n['keys'][i]==key else None
    def scan(self,start=None,end=None):
        if start is None:
            p=self.root; n=self.p.get(p)
            while not n['leaf']: p=n['children'][0]; n=self.p.get(p)
        else: p,n=self.find(start)
        while True:
            for k,row in zip(n['keys'],n['rows']):
                if end is not None and k>end: return
                if start is None or k>=start: yield row
            if n['next'] is None: return
            n=self.p.get(n['next'])
    def insert(self,key,row):
        if len(encode({'leaf':True,'keys':[key],'rows':[row],'next':None}).rstrip(b'\0'))>500: raise ValueError('Record too large (educational limit)')
        def rec(p):
            n=self.p.get(p); keys=n['keys']
            if n['leaf']:
                i=bisect_left(keys,key)
                if i<len(keys) and keys[i]==key: raise ValueError('Duplicate primary key')
                keys.insert(i,key); n['rows'].insert(i,row)
                if len(keys)<ORDER: self.p.put(p,n); return None
                m=len(keys)//2; right={'leaf':True,'keys':keys[m:],'rows':n['rows'][m:],'next':n['next']}
                q=self.p.allocate(right); n['keys']=keys[:m]; n['rows']=n['rows'][:m]; n['next']=q
                self.p.put(p,n); return right['keys'][0],q
            i=bisect_right(keys,key); split=rec(n['children'][i])
            if split is None: return None
            k,q=split; keys.insert(i,k); n['children'].insert(i+1,q)
            if len(keys)<ORDER: self.p.put(p,n); return None
            m=len(keys)//2; sep=keys[m]; right={'leaf':False,'keys':keys[m+1:],'children':n['children'][m+1:]}
            q=self.p.allocate(right); n['keys']=keys[:m]; n['children']=n['children'][:m+1]; self.p.put(p,n); return sep,q
        split=rec(self.root)
        if split:
            k,q=split; self.root=self.p.allocate({'leaf':False,'keys':[k],'children':[self.root,q]})
    def delete(self,key):
        # Lazy deletion: separators remain valid routing fences, empty leaves allowed.
        p,n=self.find(key); i=bisect_left(n['keys'],key)
        if i==len(n['keys']) or n['keys'][i]!=key: return False
        n['keys'].pop(i); n['rows'].pop(i); self.p.put(p,n); return True
    def update(self,key,row):
        p,n=self.find(key); i=bisect_left(n['keys'],key)
        if i==len(n['keys']) or n['keys'][i]!=key: return False
        if len(encode({'leaf':True,'keys':[key],'rows':[row],'next':None}).rstrip(b'\0'))>500: raise ValueError('Record too large')
        n['rows'][i]=row; self.p.put(p,n); return True

TOKEN=re.compile(r"\s+|'(?:''|[^'])*'|-?\d+(?:\.\d+)?|[A-Za-z_][A-Za-z0-9_]*|<=|>=|!=|<>|[(),;*=<>]")
class Parser:
    def __init__(self,sql):
        self.t=[]; self.i=0; pos=0
        while pos<len(sql):
            m=TOKEN.match(sql,pos)
            if not m: raise SyntaxError(f'Invalid token at {pos}')
            if not m[0].isspace(): self.t.append(m[0])
            pos=m.end()
    def peek(self): return self.t[self.i] if self.i<len(self.t) else ''
    def take(self):
        t=self.peek()
        if not t: raise SyntaxError('Unexpected end')
        self.i+=1; return t
    def accept(self,t):
        if self.peek().upper()==t: self.i+=1; return True
        return False
    def expect(self,t):
        if not self.accept(t): raise SyntaxError('Expected '+t)
    def ident(self):
        t=self.take()
        if not re.fullmatch('[A-Za-z_][A-Za-z0-9_]*',t): raise SyntaxError('Expected identifier')
        return t.lower()
    def value(self):
        t=self.take()
        if t.startswith("'"): return t[1:-1].replace("''", "'")
        if re.fullmatch(r'-?\d+',t): return int(t)
        if re.fullmatch(r'-?\d+\.\d+',t): return float(t)
        raise SyntaxError('Expected literal')
    def many(self,fn):
        a=[fn()]
        while self.accept(','): a.append(fn())
        return a
    def atom(self):
        if self.accept('('):
            e=self.expr(); self.expect(')'); return e
        c=self.ident()
        if self.accept('BETWEEN'):
            a=self.value(); self.expect('AND'); return ('and',('>=',c,a),('<=',c,self.value()))
        op=self.take()
        if op not in ('=','!=','<>','<','>','<=','>='): raise SyntaxError('Expected comparison')
        return (op,c,self.value())
    def conjunction(self):
        e=self.atom()
        while self.accept('AND'): e=('and',e,self.atom())
        return e
    def expr(self):
        e=self.conjunction()
        while self.accept('OR'): e=('or',e,self.conjunction())
        return e
    def where(self): return self.expr() if self.accept('WHERE') else None
    def parse(self):
        cmd=self.take().upper(); q={'cmd':cmd}
        if cmd=='CREATE':
            self.expect('TABLE'); q['table']=self.ident(); self.expect('('); schema={}; pk=None
            while True:
                c=self.ident(); t=self.take().upper()
                if c in schema or t not in ('INT','TEXT','FLOAT'): raise SyntaxError('Invalid column/type')
                schema[c]=t
                if self.accept('PRIMARY'):
                    self.expect('KEY')
                    if pk is not None: raise SyntaxError('Multiple primary keys')
                    pk=c
                if not self.accept(','): break
            self.expect(')')
            if pk is None or schema[pk]!='INT': raise SyntaxError('INT primary key required')
            q.update(schema=schema,pk=pk)
        elif cmd=='INSERT':
            self.expect('INTO'); q['table']=self.ident(); self.expect('VALUES'); self.expect('('); q['values']=self.many(self.value); self.expect(')')
        elif cmd=='SELECT':
            if self.accept('*'): q['columns']=['*']
            elif self.peek().upper() in ('COUNT','SUM','AVG','MIN','MAX'):
                q['agg']=self.take().upper(); self.expect('('); q['columns']=['*'] if self.accept('*') else [self.ident()]; self.expect(')')
            else: q['columns']=self.many(self.ident)
            self.expect('FROM'); q['table']=self.ident(); q['where']=self.where()
            if self.accept('ORDER'):
                self.expect('BY'); q['sort']=self.ident(); q['desc']=self.accept('DESC')
                if not q['desc']: self.accept('ASC')
            if self.accept('LIMIT'):
                q['limit']=self.value()
                if type(q['limit']) is not int or q['limit']<0: raise SyntaxError('Invalid LIMIT')
        elif cmd=='UPDATE':
            q['table']=self.ident(); self.expect('SET'); changes={}
            while True:
                c=self.ident(); self.expect('='); changes[c]=self.value()
                if not self.accept(','): break
            q.update(changes=changes,where=self.where())
        elif cmd=='DELETE': self.expect('FROM'); q['table']=self.ident(); q['where']=self.where()
        elif cmd=='SHOW': self.expect('TABLES')
        elif cmd=='EXPLAIN': self.expect('SELECT'); self.i-=1; q['query']=self.parse(); return q
        else: raise SyntaxError('Unsupported command: '+cmd)
        self.accept(';')
        if self.peek(): raise SyntaxError('Extra tokens')
        return q

class Database:
    def __init__(self,path,capacity=16): self.p=Pager(path,capacity)
    def close(self): self.p.close()
    def __enter__(self): return self
    def __exit__(self,*args): self.close()
    def execute(self,sql): return self.run(Parser(sql).parse())
    def run(self,q):
        import operator
        ops={'=':operator.eq,'!=':operator.ne,'<>':operator.ne,'<':operator.lt,'>':operator.gt,'<=':operator.le,'>=':operator.ge}
        cat=self.p.get(0); tables=cat['tables']; cmd=q['cmd']
        if cmd=='SHOW': return sorted(tables)
        if cmd=='EXPLAIN':
            x=q['query']; t=tables[x['table']]; w=x['where']; return [{'plan':'PRIMARY KEY LOOKUP' if w and w[0]=='=' and w[1]==t['pk'] else 'PRIMARY KEY RANGE' if w and w[0]=='and' and w[1][:2]==('>=',t['pk']) and w[2][:2]==('<=',t['pk']) else 'FULL LEAF SCAN'}]
        name=q['table']
        if cmd=='CREATE':
            if name in tables: raise ValueError('Table exists')
            t={'schema':q['schema'],'pk':q['pk'],'root':self.p.count}; tables[name]=t; encode(cat)
            self.p.allocate(BPlusTree.leaf()); self.p.put(0,cat); self.p.flush(); return 'Table created'
        if name not in tables: raise ValueError('Unknown table')
        t=tables[name]; schema=t['schema']; pk=t['pk']; tree=BPlusTree(self.p,t['root'])
        def valid(c,v):
            if c not in schema: raise ValueError('Unknown column: '+c)
            if type(v) is not {'INT':int,'TEXT':str,'FLOAT':float}[schema[c]]: raise TypeError('Wrong type for '+c)
            if type(v) is float and not math.isfinite(v): raise ValueError('Non-finite value')
            if c==pk and not -(2**63)<=v<2**63: raise ValueError('Primary key outside int64')
        def check(w):
            if w is None: return
            if w[0] in ('and','or'): check(w[1]); check(w[2])
            else: valid(w[1],w[2])
        def matches(row,w):
            if w is None: return True
            if w[0]=='and': return matches(row,w[1]) and matches(row,w[2])
            if w[0]=='or': return matches(row,w[1]) or matches(row,w[2])
            return ops[w[0]](row[w[1]],w[2])
        if cmd=='INSERT':
            if len(q['values'])!=len(schema): raise ValueError('Wrong value count')
            row=dict(zip(schema,q['values']))
            for c,v in row.items(): valid(c,v)
            tree.insert(row[pk],row); t['root']=tree.root; self.p.put(0,cat); self.p.flush(); return '1 record inserted'
        w=q.get('where'); check(w)
        if w and w[0]=='=' and w[1]==pk:
            row=tree.search(w[2]); source=[] if row is None else [row]
        elif w and w[0]=='and' and w[1][:2]==('>=',pk) and w[2][:2]==('<=',pk): source=tree.scan(w[1][2],w[2][2])
        else: source=tree.scan()
        rows=[r for r in source if matches(r,w)]
        if cmd=='SELECT':
            cols=q['columns']; cols=list(schema) if cols==['*'] and 'agg' not in q else cols
            for c in cols:
                if c not in schema and not (c=='*' and q.get('agg')=='COUNT'): raise ValueError('Unknown column')
            if 'agg' in q:
                a=q['agg']; c=cols[0]; vals=[r[c] for r in rows] if c!='*' else []
                if a in ('SUM','AVG') and schema[c]=='TEXT': raise TypeError('Numeric column required')
                value=len(rows) if a=='COUNT' else None if not vals else {'SUM':lambda:sum(vals),'AVG':lambda:sum(vals)/len(vals),'MIN':lambda:min(vals),'MAX':lambda:max(vals)}[a]()
                return [] if q.get('limit')==0 else [{a.lower():value}]
            if 'sort' in q:
                if q['sort'] not in schema: raise ValueError('Unknown sort column')
                rows.sort(key=lambda r:r[q['sort']],reverse=q['desc'])
            return [{c:r[c] for c in cols} for r in rows[:q.get('limit')]]
        if cmd=='UPDATE':
            changes=q['changes']
            if pk in changes: raise ValueError('Cannot update primary key')
            for c,v in changes.items(): valid(c,v)
            updated=[dict(r,**changes) for r in rows]
            for r in updated:
                if len(encode({'leaf':True,'keys':[r[pk]],'rows':[r],'next':None}).rstrip(b'\0'))>500: raise ValueError('Record too large')
            for r in updated: tree.update(r[pk],r)
        elif cmd=='DELETE':
            for r in rows: tree.delete(r[pk])
        self.p.flush(); return f'{len(rows)} records {"updated" if cmd=="UPDATE" else "deleted"}'
