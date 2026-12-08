import argparse
import json
from pathlib import Path
from .ml import train
from .network import run_distributed
from .resources import race_experiment
from .scheduler import BASE, Task, simulate, response_time, edf_demand


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description='AI Smart Airport')
    parser.add_argument('command', choices=['train', 'demo', 'experiments', 'gui'])
    parser.add_argument('--delay', type=int, default=25)
    parser.add_argument('--queue', type=int, default=150)
    parser.add_argument('--fixed', action='store_true')
    parser.add_argument('--policy', choices=['RM','DM','EDF'], default='EDF')
    parser.add_argument('--output', type=Path, default=Path('artifacts'))
    args = parser.parse_args()
    if args.delay < 0 or args.queue < 0:
        parser.error('Delay and queue must be nonnegative')
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    if args.command == 'gui':
        from .ui import launch
        launch(out)
        return
    if args.command == 'train' or not (out/'model.json').exists():
        model, metrics = train(out)
        print(json.dumps(metrics, indent=2))
    else:
        model = json.loads((out/'model.json').read_text(encoding='utf-8'))
    if args.command == 'demo':
        data = run_distributed(model, delay=args.delay, queue=args.queue, intelligent=not args.fixed, policy=args.policy)
        save(out/'demo.json', data)
        for row in data['results'][0]['decisions']:
            print(f"{row['flight']}: risque={row['risk']:.1%}, porte={row['gate']}, action={row['action']}, decision={row['decision_ms']:.2f} ms")
        print(f"TCP aller-retour: {data['rtt_ms'][0]:.2f} ms; 3 processus")
    elif args.command == 'experiments':
        schedules = {}
        for label, tasks in [('normal', BASE),
                             ('tight', [Task('Safety',4,20,20), Task('Flow',8,50,10), Task('AI',10,100,80)]),
                             ('overload', [Task('Safety',10,20,20), Task('Flow',15,50,15), Task('AI',40,100,80)])]:
            schedules[label] = {p:simulate(tasks,p) for p in ('RM','DM','EDF')}
            schedules[label]['analysis'] = dict(RM=response_time(tasks,'RM'), DM=response_time(tasks,'DM'), EDF=edf_demand(tasks))
        save(out/'schedules.json', schedules)
        save(out/'synchronization.json', race_experiment())
        risks = run_distributed(model, delay=args.delay, queue=args.queue)
        save(out/'demo.json', risks)
        predictions = risks['results'][0]['decisions']
        # Same simultaneous jobs and costs; only their soft priority changes.
        soft = [dict(id=p['flight'], risk=p['risk'], release=0, cost=8) for p in reversed(predictions)]
        smart = {label:simulate(BASE,'EDF',soft=soft,intelligent=flag)
                 for label,flag in [('fixed',False),('intelligent',True)]}
        save(out/'intelligent.json', smart)
        loads = {}
        for n in (1,10,20,40):
            data = run_distributed(model,count=n,delay=args.delay,queue=args.queue,concurrency=1 if n == 1 else 4)
            loads[str(n)] = {k:v for k,v in data.items() if k not in ('trace','results','periodic_observations')}
        save(out/'network_load.json', loads)
        print('Experiments saved:', out.resolve())
        for label, policies in schedules.items():
            print(label, {p:policies[p]['deadline_misses'] for p in ('RM','DM','EDF')})


if __name__ == '__main__':
    main()
