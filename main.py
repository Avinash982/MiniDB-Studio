from engine import Database
import sys
if __name__=='__main__':
    with Database(sys.argv[1] if len(sys.argv)>1 else 'college.db') as db:
        pending=''
        while True:
            try: line=input('... ' if pending else 'minidb> ')
            except (EOFError,KeyboardInterrupt): break
            if not pending and line.strip().lower() in ('exit','quit'): break
            pending+=' '+line
            # Semicolons inside quoted strings are not statement terminators.
            import re
            if not re.sub(r"'(?:''|[^'])*'",'',pending).rstrip().endswith(';'): continue
            try: print(db.execute(pending))
            except Exception as e: print(type(e).__name__+':',e)
            pending=''
