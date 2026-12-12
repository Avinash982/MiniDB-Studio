from contextlib import asynccontextmanager
from threading import RLock
from time import perf_counter
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from engine import Database, PAGE_SIZE
import os
lock = RLock()
@asynccontextmanager
async def lifespan(app):
    app.state.db = Database(os.environ.get('MINIDB_FILE','web.db'))
    try: yield
    finally: app.state.db.close()
app = FastAPI(title='MiniDB Studio', lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:5173','http://127.0.0.1:5173'], allow_methods=['GET','POST'], allow_headers=['Content-Type'])
class Query(BaseModel):
    sql: str
@app.post('/api/query')
def query(body: Query):
    with lock:
        start=perf_counter()
        try: result=app.state.db.execute(body.sql)
        except (ValueError, SyntaxError, TypeError, KeyError, OverflowError) as e: raise HTTPException(400,str(e)) from e
        return {'result':result,'ms':round((perf_counter()-start)*1000,3)}
@app.get('/api/state')
def state():
    with lock:
        p=app.state.db.p
        # Inspection must not change cache statistics or LRU ordering.
        from engine import decode
        def peek(i):
            if i in p.cache: return p.cache[i]
            p.file.seek(i*PAGE_SIZE); return decode(p.file.read(PAGE_SIZE))
        return {'tables':peek(0)['tables'],'capacity':p.capacity,'pages':p.count,'hits':p.hits,'misses':p.misses,'writes':p.writes,'cache':[{'id':i,'dirty':i in p.dirty} for i in p.cache],'pageSize':PAGE_SIZE}
@app.get('/api/tree/{name}')
def tree(name:str):
    with lock:
        p=app.state.db.p
        from engine import decode
        def peek(i):
            if i in p.cache: return p.cache[i]
            p.file.seek(i*PAGE_SIZE); return decode(p.file.read(PAGE_SIZE))
        t=peek(0)['tables'].get(name)
        if t is None: raise HTTPException(404,'Unknown table')
        nodes=[]; queue=[(t['root'],0)]; seen=set()
        while queue and len(nodes)<500:
            i,depth=queue.pop(0)
            if i in seen: continue
            seen.add(i); n=peek(i); children=n.get('children',[])
            nodes.append({'id':i,'depth':depth,'keys':n['keys'],'leaf':n['leaf'],'children':children,'next':n.get('next')})
            queue.extend((c,depth+1) for c in children)
        return {'nodes':nodes,'truncated':bool(queue)}
