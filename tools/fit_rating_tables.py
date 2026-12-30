"""Fit per-game metric tables from Stockfish UCI_Elo calibration samples.

Run after collecting data with calibrate_rating.py:
    python -m tools.calibrate_rating > calibration.jsonl
    python -m tools.fit_rating_tables calibration.jsonl

The output is an engine/version-specific game-performance benchmark, never a
universal conversion from ACPL to a person's official chess rating.
"""
import json
import statistics
import sys
from collections import defaultdict

if len(sys.argv) != 2:
    raise SystemExit("Usage: python -m tools.fit_rating_tables calibration.jsonl")

by_elo = defaultdict(lambda: {"acpl": [], "accuracy": []})
with open(sys.argv[1], encoding="utf-8") as source:
    for line_no, line in enumerate(source, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            elo = int(row["elo"])
            acpl = float(row["acpl"])
            accuracy = float(row["acc"])
        except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
            raise SystemExit(f"Invalid calibration row at line {line_no}: {exc}")
        if acpl < 0 or not 0.0 <= accuracy <= 100.0:
            raise SystemExit(f"Out-of-range metric at line {line_no}")
        by_elo[elo]["acpl"].append(acpl)
        by_elo[elo]["accuracy"].append(accuracy)

if not by_elo:
    raise SystemExit("No calibration rows found")

# Every engine Elo level contributes a median of independent player-game
# samples. The resulting tables are specific to this Stockfish build and review
# search budget. Game performance uses the calibrated game Accuracy table;
# ACPL is retained as a separately reported diagnostic, not blended by a
# hand-picked coefficient.
accuracy_points = []
print("target Elo  player-samples  median ACPL  median Accuracy")
for elo in sorted(by_elo):
    acpl_values = by_elo[elo]["acpl"]
    accuracy_values = by_elo[elo]["accuracy"]
    median_acpl = statistics.median(acpl_values)
    median_accuracy = statistics.median(accuracy_values)
    sample_count = min(len(acpl_values), len(accuracy_values))
    print(f"{elo:9d} {sample_count:15d} {median_acpl:12.1f} {median_accuracy:16.1f}")
    accuracy_points.append((median_accuracy, max(100, min(3000, elo))))


def merge_x(points):
    merged = defaultdict(list)
    for x, rating in points:
        merged[round(float(x), 1)].append(int(rating))
    return [(x, int(round(statistics.median(values))))
            for x, values in sorted(merged.items())]


# Higher Accuracy must never imply lower strength. This is calibrated separately
# instead of mixing an empirical ACPL curve with an arbitrary Accuracy curve.
accuracy_fitted = [(0.0, 100)]
last_rating = 100
for accuracy, rating in merge_x(accuracy_points):
    if accuracy <= 0.0 or accuracy >= 100.0:
        continue
    last_rating = max(last_rating, rating)
    if accuracy > accuracy_fitted[-1][0]:
        accuracy_fitted.append((accuracy, last_rating))
if accuracy_fitted[-1][0] < 100.0:
    accuracy_fitted.append((100.0, 3000))

print("\nACCURACY_RATING_TABLE = [")
for accuracy, rating in accuracy_fitted:
    print(f"    ({accuracy:.1f}, {rating}),")
print("]")
print("\nAfter reviewing sample counts and the monotone Accuracy curve for this Stockfish build,")
print("replace ACCURACY_RATING_TABLE in src/chess/move_evaluator.py and set:")
print("ACCURACY_RATING_TABLE_CALIBRATED = True")
print("ACPL remains a separately reported diagnostic; it is not blended into Performance.")
