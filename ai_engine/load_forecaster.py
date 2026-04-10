"""
SHDN -- Load Forecaster
MLP model for 24-hour (48 step) load forecasting (Replaced LSTM due to Py3.14 TensorFlow compatibility).
"""

import numpy as np
import json
import joblib
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
from data_processor import get_load_sequences

MODEL_PATH = Path(__file__).parent / "models" / "load_forecaster.pkl"
SCALE_PATH = Path(__file__).parent / "models" / "load_scale.json"
SEQ_LEN = 48


def build_model():
    from sklearn.neural_network import MLPRegressor
    # Simulates LSTM sequential depth using dense layers
    return MLPRegressor(
        hidden_layer_sizes=(128, 64, 32),
        activation="relu",
        solver="adam",
        max_iter=300,
        early_stopping=True,
        n_iter_no_change=5,
        random_state=42,
        verbose=True
    )


def train():
    print("Preparing Load sequences ...")
    X, y, scale = get_load_sequences(seq_len=SEQ_LEN)
    
    # Sklearn MLP expects (N, SEQ_LEN) instead of (N, SEQ_LEN, 1) needed for Keras
    X = X.reshape(X.shape[0], X.shape[1])

    split = int(len(X) * 0.8)
    X_train, X_test = X[:split], X[split:]
    y_train, y_test = y[:split], y[split:]

    print(
        f"Training MLP Forecaster: {X_train.shape[0]} train, {X_test.shape[0]} test samples ..."
    )
    model = build_model()
    model.fit(X_train, y_train)

    preds = model.predict(X_test)
    mae = np.mean(np.abs(preds - y_test))
    print(f"\nTest MAE: {mae * scale:.2f} kW  (normalised MAE: {mae:.4f})")

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, str(MODEL_PATH))
    with open(SCALE_PATH, "w") as f:
        json.dump({"max_load_kw": float(scale)}, f)
    print(f"Model saved -> {MODEL_PATH}")
    return model, scale


def load_model():
    if not MODEL_PATH.exists():
        print("MLP model not found, training now ...")
        return train()
    model = joblib.load(str(MODEL_PATH))
    with open(SCALE_PATH) as f:
        scale = json.load(f)["max_load_kw"]
    return model, scale


def predict_next_24h(recent_loads_kw: list) -> dict:
    """
    recent_loads_kw: list of last SEQ_LEN load values in kW.
    Returns 48-step (24h) forecast in kW.
    """
    model, scale = load_model()
    seq = np.array(recent_loads_kw[-SEQ_LEN:], dtype=np.float32) / scale
    seq = seq.reshape(1, SEQ_LEN)

    # Autoregressive rollout for 48 steps
    preds = []
    current = seq.copy()
    for _ in range(48):
        p = model.predict(current)[0]
        preds.append(float(p) * scale)
        current = np.roll(current, -1, axis=1)
        current[0, -1] = p

    return {
        "forecast_kw": [round(v, 2) for v in preds],
        "peak_kw": round(max(preds), 2),
        "avg_kw": round(sum(preds) / len(preds), 2),
        "horizon_hours": 24,
    }


if __name__ == "__main__":
    train()
