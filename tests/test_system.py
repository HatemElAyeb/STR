import io
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from airport.ml import generate, predict
from airport.network import message, receive, run_distributed
from airport.resources import Resources, race_experiment
from airport.scheduler import Task, BASE, simulate, response_time, edf_demand


class SchedulerTests(unittest.TestCase):
    def test_manual_preemption_and_deadline(self):
        tasks=[Task('A',2,5,5),Task('B',4,10,10)]
        result=simulate(tasks,'RM',10)
        self.assertEqual(result['timeline'],[
            dict(start=0,end=2,task='A'),dict(start=2,end=5,task='B'),
            dict(start=5,end=7,task='A'),dict(start=7,end=8,task='B'),dict(start=8,end=10,task='idle')])
        self.assertEqual(result['deadline_misses'],0)

    def test_unfinished_and_late_jobs_are_counted(self):
        result=simulate([Task('A',4,5,2)],'EDF',10)
        self.assertEqual(result['deadline_misses'],2)
        result=simulate([Task('A',20,5,2)],'EDF',10)
        self.assertEqual(result['deadline_misses'],2)

    def test_dm_resolves_tight_deadline(self):
        tasks=[Task('Safety',4,20,20),Task('Flow',8,50,10),Task('AI',10,100,80)]
        self.assertEqual(simulate(tasks,'RM')['deadline_misses'],2)
        self.assertEqual(simulate(tasks,'DM')['deadline_misses'],0)
        self.assertTrue(edf_demand(tasks)['schedulable'])
        self.assertFalse(response_time(tasks,'RM')['Flow']['schedulable'])

    def test_intelligence_uses_only_idle_hard_slots(self):
        soft=[dict(id='low',risk=.1,release=0,cost=8),dict(id='high',risk=.9,release=0,cost=8)]
        fixed=simulate(BASE,soft=soft)
        smart=simulate(BASE,soft=soft,intelligent=True)
        self.assertLess(smart['soft_jobs'][1]['finish'],fixed['soft_jobs'][1]['finish'])
        self.assertEqual(fixed['jobs'],smart['jobs'])

    def test_edf_constrained_deadlines_need_demand_check(self):
        tasks=[Task('A',4,20,4),Task('B',4,30,4)]
        self.assertLess(sum(t.c/t.period for t in tasks),1)
        self.assertFalse(edf_demand(tasks)['schedulable'])


class ResourceTests(unittest.TestCase):
    def test_race_and_capacity(self):
        result=race_experiment()
        self.assertTrue(result['unsafe_double_allocation'])
        self.assertFalse(result['safe_double_allocation'])
        self.assertLessEqual(result['peak_buses'],2)

    def test_timeout_release_and_idempotence(self):
        resources=Resources(('G15',))
        self.assertEqual(resources.reserve('A'),'G15')
        self.assertEqual(resources.reserve('A'),'G15')
        self.assertIsNone(resources.reserve('B',timeout=.001))
        resources.release('A')
        self.assertEqual(resources.reserve('B'),'G15')

    def test_stress_gate_exclusion(self):
        r=Resources(('G15','G18'))
        def work(i):
            flight=str(i)
            gate=r.reserve(flight,timeout=1)
            self.assertIsNotNone(gate)
            with r.condition:
                self.assertEqual(r.gates[gate],flight)
            r.transport()
            r.release(flight)
        with ThreadPoolExecutor(12) as pool:
            list(pool.map(work,range(60)))
        self.assertTrue(all(x is None for x in r.gates.values()))


class ModelAndNetworkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model=json.loads(Path('artifacts/model.json').read_text(encoding='utf-8'))

    def test_data_and_risk_direction(self):
        self.assertEqual(generate(10),generate(10))
        low=predict(self.model,[0,90,200,10,15,0])
        high=predict(self.model,[30,55,450,150,35,1])
        self.assertLess(low,.5)
        self.assertGreater(high,.65)

    def test_invalid_frames(self):
        for frame in [b'{}\n',b'{"id":1}',b'x'*65537+b'\n']:
            with self.assertRaises((ValueError,json.JSONDecodeError)):
                receive(io.BytesIO(frame))
        msg=message('event','test',{})
        self.assertEqual(receive(io.BytesIO((json.dumps(msg)+'\n').encode())),msg)

    def test_real_processes_and_tcp_burst(self):
        data=run_distributed(self.model,count=8,concurrency=4)
        self.assertEqual(data['processes'],3)
        self.assertEqual(len(data['results']),8)
        for result in data['results']:
            decisions=result['decisions']
            self.assertTrue(decisions[0]['flight'].startswith('TU701'))
            self.assertEqual(len({p['gate'] for p in decisions}),3)
            self.assertEqual(result['schedule']['deadline_misses'],0)
            self.assertLessEqual(result['peak_buses'],2)
        self.assertTrue(data['periodic_observations'])


if __name__=='__main__':
    unittest.main()
