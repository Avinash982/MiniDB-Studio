import tkinter as tk
from tkinter import ttk, messagebox
from engine import Database

def main():
    db=Database('studio.db'); root=tk.Tk(); root.title('MiniDB Studio'); root.geometry('900x600')
    ttk.Label(root,text='MiniDB Studio | SQL editor',font=('Arial',18)).pack(pady=10)
    editor=tk.Text(root,height=8); editor.pack(fill='x',padx=12); editor.insert('1.0','SHOW TABLES;')
    status=tk.StringVar(value='Ready'); table=ttk.Treeview(root,show='headings');
    def run():
        try:
            result=db.execute(editor.get('1.0','end').strip()); table.delete(*table.get_children())
            if isinstance(result,list):
                rows=[r if isinstance(r,dict) else {'table':r} for r in result]; cols=list(rows[0]) if rows else []
                table['columns']=cols
                for c in cols: table.heading(c,text=c); table.column(c,width=130)
                for r in rows: table.insert('', 'end',values=[r[c] for c in cols])
                status.set(f'{len(rows)} rows')
            else: status.set(str(result))
        except Exception as e: messagebox.showerror('SQL error',str(e))
    ttk.Button(root,text='Execute SQL',command=run).pack(pady=8); table.pack(fill='both',expand=True,padx=12); ttk.Label(root,textvariable=status).pack(pady=8)
    def close(): db.close(); root.destroy()
    root.protocol('WM_DELETE_WINDOW',close); root.mainloop()
if __name__=='__main__': main()
