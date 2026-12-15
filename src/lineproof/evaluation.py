"""Probability forecast metrics and reliability bins."""

from __future__ import annotations

import numpy as np

EPS = 1e-12


def log_loss_multiclass(y_true: np.ndarray, probs: np.ndarray) -> float:
    y = np.asarray(y_true, dtype=int)
    p = np.clip(np.asarray(probs, dtype=float), EPS, 1.0)
    p = p / p.sum(axis=1, keepdims=True)
    return float(-np.mean(np.log(p[np.arange(len(y)), y])))


def log_loss_binary(y_true: np.ndarray, probs: np.ndarray) -> float:
    y = np.asarray(y_true, dtype=float)
    p = np.clip(np.asarray(probs, dtype=float), EPS, 1.0 - EPS)
    return float(-np.mean(y * np.log(p) + (1.0 - y) * np.log(1.0 - p)))


def brier_multiclass(y_true: np.ndarray, probs: np.ndarray) -> float:
    y = np.asarray(y_true, dtype=int)
    p = np.asarray(probs, dtype=float)
    onehot = np.eye(p.shape[1])[y]
    return float(np.mean(np.sum((p - onehot) ** 2, axis=1)))


def rps_multiclass(y_true: np.ndarray, probs: np.ndarray) -> np.ndarray:
    """Ranked probability score for ordered categories (H, D, A)."""
    y = np.asarray(y_true, dtype=int)
    p = np.asarray(probs, dtype=float)
    k = p.shape[1]
    onehot = np.eye(k)[y]
    cum_p = np.cumsum(p, axis=1)[:, :-1]
    cum_o = np.cumsum(onehot, axis=1)[:, :-1]
    return np.sum((cum_p - cum_o) ** 2, axis=1) / (k - 1)


def reliability_bins(y_true: np.ndarray, probs: np.ndarray, n_bins: int = 10) -> list[dict]:
    y = np.asarray(y_true, dtype=float)
    p = np.asarray(probs, dtype=float)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    out = []
    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        if i == n_bins - 1:
            mask = (p >= lo) & (p <= hi)
        else:
            mask = (p >= lo) & (p < hi)
        count = int(mask.sum())
        if count == 0:
            continue
        out.append({
            "lo": float(lo), "hi": float(hi), "count": count,
            "mean_pred": float(p[mask].mean()), "frac_pos": float(y[mask].mean()),
        })
    return out


def ece_binary(y_true: np.ndarray, probs: np.ndarray, n_bins: int = 10) -> float:
    y = np.asarray(y_true, dtype=float)
    p = np.asarray(probs, dtype=float)
    if len(y) == 0:
        return float("nan")
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    total = 0.0
    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        mask = (p >= lo) & ((p <= hi) if i == n_bins - 1 else (p < hi))
        if mask.any():
            total += abs(float(p[mask].mean()) - float(y[mask].mean())) * int(mask.sum())
    return float(total / len(y))


def binary_metrics(y_true: np.ndarray, probs: np.ndarray) -> dict:
    y = np.asarray(y_true, dtype=float)
    p = np.asarray(probs, dtype=float)
    if len(y) == 0:
        return {"n": 0, "log_loss": None, "brier": None, "ece": None}
    return {
        "n": int(len(y)),
        "log_loss": log_loss_binary(y, p),
        "brier": float(np.mean((y - p) ** 2)),
        "ece": ece_binary(y, p),
    }


def multiclass_metrics(y_true: np.ndarray, probs: np.ndarray) -> dict:
    y = np.asarray(y_true, dtype=int)
    p = np.asarray(probs, dtype=float)
    if len(y) == 0:
        return {"n": 0, "log_loss": None, "brier": None, "rps": None, "ece": None, "accuracy": None}
    p = p / p.sum(axis=1, keepdims=True)
    ece = float(np.mean([ece_binary((y == k).astype(float), p[:, k]) for k in range(p.shape[1])]))
    return {
        "n": int(len(y)),
        "log_loss": log_loss_multiclass(y, p),
        "brier": brier_multiclass(y, p),
        "rps": float(np.mean(rps_multiclass(y, p))),
        "ece": ece,
        "accuracy": float(np.mean(p.argmax(axis=1) == y)),
    }
