"""Small local demonstration interface. Network work stays off the UI thread."""
import json
import queue
import threading
import tkinter as tk
from tkinter import ttk
from .ml import train
from .network import run_distributed


def launch(output):
    root = tk.Tk()
    root.title('AI Smart Airport — gestion des correspondances')
    root.geometry('920x560')
    style = ttk.Style(root)
    style.theme_use('clam')
    ttk.Label(root, text='AI SMART AIRPORT', font=('Segoe UI',24,'bold')).pack(pady=18)
    ttk.Label(root, text='TU701 · G12 indisponible · 35 passagers en correspondance').pack()
    form = ttk.Frame(root); form.pack(pady=18)
    delay, people = tk.IntVar(value=25), tk.IntVar(value=150)
    intelligent = tk.BooleanVar(value=True)
    for i, (label, var) in enumerate([('Retard (min)',delay),('File de sécurité',people)]):
        ttk.Label(form,text=label).grid(row=0,column=i*2,padx=8)
        ttk.Spinbox(form,from_=0,to=180,textvariable=var,width=8).grid(row=0,column=i*2+1)
    ttk.Checkbutton(root,text='Priorité des décisions selon le risque IA',variable=intelligent).pack()
    table = ttk.Treeview(root,columns=('flight','risk','gate','action','time'),show='headings',height=6)
    for col,title in zip(table['columns'],['Vol','Risque estimé','Porte réservée','Décision','Temps décision']):
        table.heading(col,text=title); table.column(col,width=170,anchor='center')
    table.pack(pady=18,fill='x',padx=20)
    status = tk.StringVar(value='Prêt. Modèle synthétique · TCP local · temps réel simulé.')
    ttk.Label(root,textvariable=status,wraplength=850).pack(pady=12)
    mailbox = queue.Queue()
    def start():
        try:
            d,q = delay.get(),people.get()
            if d < 0 or q < 0: raise ValueError()
        except (ValueError,tk.TclError):
            status.set('Entrer des valeurs entières positives.'); return
        flag = intelligent.get()
        button.configure(state='disabled'); status.set('Exécution des trois processus…')
        def work():
            try:
                model_path=output/'model.json'
                model=json.loads(model_path.read_text(encoding='utf-8')) if model_path.exists() else train(output)[0]
                data=run_distributed(model,delay=d,queue=q,intelligent=flag)
                (output/'demo_ui.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
                mailbox.put(data)
            except Exception as exc:
                mailbox.put(exc)
        threading.Thread(target=work,daemon=True).start()
    button=ttk.Button(root,text='Déclencher le scénario',command=start); button.pack(pady=8)
    def poll():
        try:
            data=mailbox.get_nowait()
            button.configure(state='normal')
            if isinstance(data,Exception): status.set(str(data))
            else:
                table.delete(*table.get_children())
                for p in data['results'][0]['decisions']:
                    table.insert('', 'end', values=(p['flight'],f"{p['risk']:.1%}",p['gate'],p['action'],f"{p['decision_ms']:.2f} ms"))
                status.set(f"3 processus · aller-retour TCP {data['rtt_ms'][0]:.2f} ms · allocations exclusives · bus max {data['results'][0]['peak_buses']}/2")
        except queue.Empty: pass
        root.after(100,poll)
    poll(); root.mainloop()
