"""Exercise the real Tk button and complete the distributed flow, with a hidden window."""
import json
import sys
from pathlib import Path
import tkinter as tk
from tkinter import ttk

root_path=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root_path))
from airport.ui import launch


def main():
    original=tk.Tk
    outcome={}
    def factory(*args,**kwargs):
        root=original(*args,**kwargs)
        root.withdraw()
        attempts=[0]
        def inspect():
            attempts[0]+=1
            tables=[w for w in root.winfo_children() if isinstance(w,ttk.Treeview)]
            if tables and len(tables[0].get_children())==3:
                outcome['rows']=[tables[0].item(i,'values') for i in tables[0].get_children()]
                outcome['success']=True
                root.destroy()
            elif attempts[0]>150:
                outcome['success']=False
                root.destroy()
            else:
                root.after(100,inspect)
        def click():
            buttons=[w for w in root.winfo_children() if isinstance(w,ttk.Button)]
            buttons[0].invoke()
            inspect()
        root.after(100,click)
        return root
    tk.Tk=factory
    try:
        launch(root_path/'artifacts')
    finally:
        tk.Tk=original
    (root_path/'artifacts'/'ui_validation.json').write_text(json.dumps(outcome,indent=2),encoding='utf-8')
    if not outcome.get('success'):
        raise RuntimeError('UI did not display all three decisions')
    print('GUI validation OK:',outcome['rows'])


if __name__=='__main__':
    main()
