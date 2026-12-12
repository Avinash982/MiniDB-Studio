import unittest,tempfile,os,random
from engine import Database,BPlusTree,Pager
class Tests(unittest.TestCase):
    def test_tree(self):
        with tempfile.TemporaryDirectory() as d:
            path=os.path.join(d,'tree.db'); p=Pager(path,3); t=BPlusTree(p,p.allocate(BPlusTree.leaf())); ref={}; rng=random.Random(42)
            for i in range(1500):
                k=rng.randrange(400)
                if rng.randrange(2):
                    if k not in ref: t.insert(k,{'id':k}); ref[k]={'id':k}
                else: self.assertEqual(t.delete(k),k in ref); ref.pop(k,None)
                self.assertEqual(t.search(k),ref.get(k))
            root=t.root; p.close(); p=Pager(path,3); t=BPlusTree(p,root)
            self.assertEqual(list(t.scan()),[ref[k] for k in sorted(ref)]); self.assertEqual(list(t.scan(30,80)),[ref[k] for k in sorted(ref) if 30<=k<=80]); p.close()
    def test_sql(self):
        with tempfile.TemporaryDirectory() as d:
            path=os.path.join(d,'sql.db')
            with Database(path,3) as db:
                db.execute('CREATE TABLE students (id INT PRIMARY KEY, name TEXT, marks INT);')
                for i in range(100): db.execute(f"INSERT INTO students VALUES ({i}, 'Ravi', {i});")
                self.assertEqual(db.execute('SELECT COUNT(*) FROM students WHERE marks >= 90;'),[{'count':10}])
                self.assertEqual(db.execute('SELECT id FROM students WHERE id BETWEEN 20 AND 30 ORDER BY id DESC LIMIT 2;'),[{'id':30},{'id':29}])
                db.execute('UPDATE students SET marks = 100 WHERE id = 5;'); db.execute('DELETE FROM students WHERE id = 6;')
                with self.assertRaises(ValueError): db.execute("INSERT INTO students VALUES (5,'X',1);")
            with Database(path,2) as db:
                self.assertEqual(db.execute('SELECT marks FROM students WHERE id = 5;'),[{'marks':100}]); self.assertEqual(db.execute('SELECT * FROM students WHERE id = 6;'),[])
                self.assertEqual(db.execute('SELECT id FROM students WHERE id = 1 OR id = 2 AND marks = 2;'),[{'id':1},{'id':2}])
if __name__=='__main__': unittest.main()
