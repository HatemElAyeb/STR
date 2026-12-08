"""Reproducible synthetic data and logistic regression, using only the stdlib."""
import csv
import json
import math
import random
import statistics
import time
from pathlib import Path

FEATURES = ['delay_min', 'connection_min', 'walk_m', 'queue_people', 'connecting_pax', 'gate_unavailable']


def sigmoid(x):
    return 1 / (1 + math.exp(-max(-40, min(40, x))))


def generate(n=5000, seed=2026):
    rng = random.Random(seed)
    rows = []
    for _ in range(n):
        x = [rng.uniform(0, 45), rng.uniform(35, 100), rng.uniform(100, 1200),
             rng.randint(0, 180), rng.randint(5, 80), rng.randint(0, 1)]
        # Hidden travel/processing time, with unobserved operational noise.
        needed = x[0] + x[2] / 75 + x[3] / 8 + x[4] * .08 + x[5] * 8 + 12
        y = int(needed + rng.gauss(0, 7) > x[1])
        rows.append((x, y))
    return rows


def predict(model, x):
    z = [(v-m)/s for v, m, s in zip(x, model['mean'], model['scale'])]
    return sigmoid(model['bias'] + sum(a*b for a, b in zip(model['weights'], z)))


def train(output=Path('artifacts'), n=5000):
    output.mkdir(parents=True, exist_ok=True)
    rows = generate(n)
    random.Random(7).shuffle(rows)
    cut = int(.8 * n)
    training, testing = rows[:cut], rows[cut:]
    means = [statistics.mean(x[j] for x, _ in training) for j in range(6)]
    scales = [statistics.pstdev(x[j] for x, _ in training) or 1 for j in range(6)]
    data = [([(v-m)/s for v, m, s in zip(x, means, scales)], y) for x, y in training]
    w, bias = [0.] * 6, 0.
    for _ in range(240):
        grad, gb = [0.] * 6, 0.
        for x, y in data:
            error = sigmoid(bias + sum(a*b for a, b in zip(w, x))) - y
            gb += error
            for j in range(6):
                grad[j] += error * x[j]
        bias -= .25 * gb / len(data)
        w = [a - .25 * (g/len(data) + .001*a) for a, g in zip(w, grad)]
    model = dict(features=FEATURES, mean=means, scale=scales, weights=w, bias=bias,
                 seed=2026, training_rows=cut, test_rows=n-cut, synthetic=True)
    probs = [predict(model, x) for x, _ in testing]
    tp = sum(p >= .5 and y == 1 for p, (_, y) in zip(probs, testing))
    fp = sum(p >= .5 and y == 0 for p, (_, y) in zip(probs, testing))
    fn = sum(p < .5 and y == 1 for p, (_, y) in zip(probs, testing))
    tn = len(testing)-tp-fp-fn
    durations = []
    for i in range(1000):
        start = time.perf_counter_ns()
        predict(model, testing[i % len(testing)][0])
        durations.append((time.perf_counter_ns()-start)/1e6)
    metrics = dict(accuracy=(tp+tn)/len(testing), precision=tp/max(1,tp+fp),
                   recall=tp/max(1,tp+fn), f1=2*tp/max(1,2*tp+fp+fn),
                   brier=sum((p-y)**2 for p, (_, y) in zip(probs, testing))/len(testing),
                   confusion=dict(tp=tp, fp=fp, fn=fn, tn=tn),
                   inference_mean_ms=statistics.mean(durations),
                   inference_p95_ms=sorted(durations)[949], synthetic=True)
    (output/'model.json').write_text(json.dumps(model, indent=2), encoding='utf-8')
    (output/'ml_metrics.json').write_text(json.dumps(metrics, indent=2), encoding='utf-8')
    with (output/'dataset.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(FEATURES + ['missed', 'split'])
        writer.writerows(x + [y, 'train' if i < cut else 'test'] for i, (x, y) in enumerate(rows))
    return model, metrics
