"""Reproducible supervised training on a disclosed synthetic deadline simulator."""
from math import exp
from random import Random

FEATURES = ['Дефицит материалов', 'Сложность выполнения', 'Срочность', 'Близость срока', 'Разногласие экспертов']


def sigmoid(value):
    value = max(-40.0, min(40.0, value))
    return 1.0 / (1.0 + exp(-value))


def samples(seed, count):
    rng = Random(seed)
    rows = []
    # Teaching simulator, not observations of real customers or project outcomes.
    for _ in range(count):
        x = [rng.random() for _ in FEATURES]
        latent = -4.0 + sum(w*v for w, v in zip([2.5, 3.0, 0.4, 2.0, 0.5], x))
        rows.append((x, int(rng.random() < sigmoid(latent))))
    return rows


def probability(parameters, x):
    return sigmoid(parameters['intercept'] + sum(w*v for w, v in zip(parameters['coefficients'], x)))


def train():
    rows = samples(1102, 1600)
    coefficients, intercept = [0.0]*5, 0.0
    for _ in range(1200):
        dw, db = [0.0]*5, 0.0
        for x, y in rows:
            error = sigmoid(intercept + sum(w*v for w, v in zip(coefficients, x))) - y
            db += error
            for j, value in enumerate(x):
                dw[j] += error*value
        intercept -= 0.7*db/len(rows)
        coefficients = [w - 0.7*(g/len(rows) + 0.001*w) for w, g in zip(coefficients, dw)]
    model = {'version': 'reload-delay-logistic-v1', 'intercept': intercept, 'coefficients': coefficients,
             'features': FEATURES, 'source': 'Синтетический симулятор сроков, не реальные наблюдения',
             'training_seed': 1102, 'training_size': 1600, 'holdout_seed': 2304, 'holdout_size': 400}
    holdout = samples(2304, 400)
    predictions = [probability(model, x) for x, _ in holdout]
    labels = [y for _, y in holdout]
    prior = sum(y for _, y in rows)/len(rows)
    model['metrics'] = {
        'accuracy': sum((p >= .5) == y for p, y in zip(predictions, labels))/len(labels),
        'brier': sum((p-y)**2 for p, y in zip(predictions, labels))/len(labels),
        'baseline_brier': sum((prior-y)**2 for y in labels)/len(labels),
        'baseline_accuracy': sum((prior >= .5) == y for y in labels)/len(labels),
    }
    return model
