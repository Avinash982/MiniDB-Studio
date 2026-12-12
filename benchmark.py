import tempfile,os,time,sqlite3,random
from engine import Database

def main(n=1000):
    with tempfile.TemporaryDirectory() as d:
        keys=list(range(n)); random.Random(42).shuffle(keys)
        for label in ('MiniDB','SQLite'):
            path=os.path.join(d,label+'.db'); db=Database(path) if label=='MiniDB' else sqlite3.connect(path)
            db.execute('CREATE TABLE records (id INT PRIMARY KEY, value INT)'); start=time.perf_counter()
            for k in keys:
                db.execute(f'INSERT INTO records VALUES ({k},{k});')
                if label=='SQLite': db.commit()
            insert=time.perf_counter()-start; start=time.perf_counter()
            for k in keys:
                r=db.execute(f'SELECT value FROM records WHERE id = {k};')
                assert (r[0]['value'] if label=='MiniDB' else r.fetchone()[0])==k
            search=time.perf_counter()-start; db.close(); print(label, 'insert seconds',round(insert,4),'search seconds',round(search,4),'bytes',os.path.getsize(path))
if __name__=='__main__': main()
