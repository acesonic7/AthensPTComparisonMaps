"""Fit the car model's hourly congestion profile and per-class peak multipliers to detector speed ratios.

Model: speed ratio r(c,h) = 1 / (1 + (M_c - 1) * p(h)),  so  1/r - 1 = (M_c - 1) * p(h): a rank-1 matrix.
Fitted by weighted alternating least squares on classes with enough stations, with max p = 1.
Reads prep/traffic_cache/profile_by_class.csv (from traffic_profile.py).
"""
import csv, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FIT = ["trunk", "primary", "secondary", "tertiary"]   # motorway: wait for Attiki Odos; residential: 2 stations

rows = {r["class"]: r for r in csv.DictReader(open(os.path.join(HERE, "traffic_cache", "profile_by_class.csv")))}
R = np.array([[float(rows[c][f"r{h:02d}"]) for h in range(24)] for c in FIT])
w = np.array([float(rows[c]["n_stations"]) for c in FIT])
Y = 1 / R - 1
a = np.ones(len(FIT)); p = Y.mean(0)
for _ in range(200):
    p = (w[:, None] * a[:, None] * Y).sum(0) / (w * a * a).sum()
    p = np.clip(p, 0, None)
    a = (Y * p).sum(1) / (p * p).sum()
s = p.max(); p /= s; a *= s
M = 1 + a
fit = 1 / (1 + a[:, None] * p)
print("peak multipliers:", {c: round(m, 2) for c, m in zip(FIT, M)})
print("profile p(h) at h+0.5:", [round(x, 2) for x in p])
for c, r, f in zip(FIT, R, fit):
    print(f"{c:9s} max |err| {np.abs(r - f).max():.3f}  mean |err| {np.abs(r - f).mean():.3f}")
