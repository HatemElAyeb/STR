"""Three real processes, bounded TCP JSON messages and explicit request/reply."""
import json
import multiprocessing as mp
import socket
import socketserver
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from .ml import predict
from .resources import Resources
from .periodic import Observers
from .scheduler import BASE, simulate

LIMIT = 65536


def message(kind, origin, payload, correlation=None):
    return dict(id=str(uuid.uuid4()), type=kind, origin=origin,
                timestamp=datetime.now(timezone.utc).isoformat(),
                correlation_id=correlation, payload=payload)


def receive(stream):
    line = stream.readline(LIMIT+1)
    if not line.endswith(b'\n') or len(line) > LIMIT:
        raise ValueError('Truncated or oversized message')
    obj = json.loads(line)
    if not all(k in obj for k in ('id', 'type', 'origin', 'timestamp', 'payload')):
        raise ValueError('Invalid envelope')
    return obj


def rpc(address, msg):
    start = time.perf_counter_ns()
    with socket.create_connection(address, timeout=5) as sock:
        sock.settimeout(5)
        sock.sendall((json.dumps(msg)+'\n').encode())
        with sock.makefile('rb') as stream:
            reply = receive(stream)
    if reply.get('correlation_id') != msg['id']:
        raise ValueError('Mismatched response')
    if reply['type'] == 'error':
        raise RuntimeError(reply['payload'])
    return reply, (time.perf_counter_ns()-start)/1e6


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = False
    request_queue_size = 32


def serve(conn, function):
    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            self.request.settimeout(5)
            req = None
            try:
                req = receive(self.rfile)
                result = message('result', 'server', function(req), req['id'])
            except Exception as exc:
                result = message('error', 'server', str(exc), req['id'] if req else None)
            self.wfile.write((json.dumps(result)+'\n').encode())
    with Server(('127.0.0.1', 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval':.02})
        thread.start()
        conn.send(server.server_address)
        try:
            conn.recv()  # explicit parent shutdown, no polling or daemon children
        finally:
            server.shutdown()
            thread.join()
            conn.close()


def ai_node(conn, model):
    def inference(req):
        start = time.perf_counter_ns()
        risk = predict(model, req['payload']['features'])
        return dict(risk=risk, inference_ms=(time.perf_counter_ns()-start)/1e6)
    serve(conn, inference)


def decision_node(conn, ai_address):
    resources = Resources()
    admission = threading.BoundedSemaphore(1)
    def handle(req):
        payload = req['payload']
        queue = payload['queue_people']
        blocked = payload['blocked_gate']
        flights = payload['flights']
        def assess(flight):
            features = [flight['delay_min'], flight['connection_min'], flight['walk_m'],
                        queue, flight['connecting_pax'], int(blocked == flight['gate'])]
            reply, rtt = rpc(ai_address, message('predict', 'decision', dict(features=features)))
            return dict(flight=flight['id'], risk=reply['payload']['risk'], ai_rtt_ms=rtt,
                        inference_ms=reply['payload']['inference_ms'])
        start = time.perf_counter_ns()
        with ThreadPoolExecutor(3) as pool:
            predictions = list(pool.map(assess, flights))
        ordered = sorted(predictions, key=lambda p: -p['risk']) if payload['intelligent'] else predictions
        soft = [dict(id=p['flight'], risk=p['risk'], release=0, cost=8) for p in predictions]
        plan = simulate(BASE, payload.get('policy', 'EDF'), soft=soft, intelligent=payload['intelligent'])
        finish = {j['id']: j['finish'] for j in plan['soft_jobs']}
        ordered.sort(key=lambda p: finish[p['flight']])
        # The monitor owns state; the decision order determines admission to gates.
        allocated = []
        try:
            for p in ordered:
                gate = resources.reserve(p['flight'], timeout=.05)
                if gate is None:
                    raise TimeoutError('No gate available')
                allocated.append(p['flight'])
                p.update(gate=gate, action='fast_track' if p['risk'] >= .65 else 'standard',
                         decision_ms=(time.perf_counter_ns()-start)/1e6,
                         simulated_response_ms=finish[p['flight']])
            with ThreadPoolExecutor(3) as pool:
                list(pool.map(lambda _: resources.transport(), ordered))
            return dict(decisions=ordered, gate_state=dict(resources.gates), peak_buses=resources.peak_buses,
                        elapsed_ms=(time.perf_counter_ns()-start)/1e6,
                        events=payload['events'], schedule=plan)
        finally:
            for flight in allocated:
                resources.release(flight)
    def bounded_handle(req):
        if not admission.acquire(timeout=5):
            raise TimeoutError('Decision queue saturated')
        try:
            return handle(req)
        finally:
            admission.release()
    serve(conn, bounded_handle)


def scenario(delay=25, queue=150, intelligent=True, index=0, policy='EDF'):
    return dict(queue_people=queue, blocked_gate='G12', intelligent=intelligent, policy=policy,
                events=[dict(time='10:05', type='flight_delay', flight='TU701', delay_min=delay),
                        dict(time='10:10', type='gate_unavailable', gate='G12'),
                        dict(time='10:10', type='security_queue', people=queue)],
                flights=[dict(id=f'TU702-{index}', delay_min=2, connection_min=90, walk_m=200, connecting_pax=15, gate='G18'),
                         dict(id=f'TU703-{index}', delay_min=15, connection_min=65, walk_m=700, connecting_pax=30, gate='G20'),
                         dict(id=f'TU701-{index}', delay_min=delay, connection_min=55, walk_m=450, connecting_pax=35, gate='G12')])


def run_distributed(model, count=1, delay=25, queue=150, intelligent=True, policy='EDF', concurrency=1):
    # Parent is the Flight/Passenger node; spawned children are Decision and AI.
    ctx = mp.get_context('spawn')
    processes, controls = [], []
    observers = Observers()
    observers.__enter__()
    try:
        parent, child = ctx.Pipe()
        ai = ctx.Process(target=ai_node, args=(child, model), name='AI-Edge')
        ai.start(); child.close()
        processes.append(ai); controls.append(parent)
        if not parent.poll(10):
            raise TimeoutError('AI startup failed')
        ai_address = parent.recv()
        parent, child = ctx.Pipe()
        decision = ctx.Process(target=decision_node, args=(child, ai_address), name='Decision')
        decision.start(); child.close()
        processes.append(decision); controls.append(parent)
        if not parent.poll(10):
            raise TimeoutError('Decision startup failed')
        address = parent.recv()
        results, latencies, trace = [], [], []
        start = time.perf_counter()
        def send(i):
            msg = message('airport_snapshot', 'Flight-Passenger', scenario(delay, queue, intelligent, i, policy))
            observers.sent()
            reply, rtt = rpc(address, msg)
            return msg, reply, rtt
        with ThreadPoolExecutor(concurrency) as pool:
            for msg, reply, rtt in pool.map(send, range(count)):
                results.append(reply['payload']); latencies.append(rtt)
                trace.extend([msg, reply])
        elapsed = time.perf_counter()-start
        return dict(processes=3, snapshots=count, concurrency=concurrency, flight_predictions=3*count,
                    tcp_request_reply_pairs=4*count, elapsed_s=elapsed,
                    snapshots_per_second=count/elapsed, rtt_ms=latencies,
                    results=results, trace=trace, periodic_observations=observers.records)
    finally:
        observers.__exit__()
        for control, process in reversed(list(zip(controls, processes))):
            if process.is_alive():
                try:
                    control.send('stop')
                except (BrokenPipeError, EOFError):
                    pass
            process.join(7)
            if process.is_alive():
                process.terminate(); process.join()
            control.close()
