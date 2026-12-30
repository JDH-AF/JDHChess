"""Validate all character opening PGNs: python -m tools.validate_openings"""
from src.chess.opening_repertoire import PROFILE_POLICY, repertoire_load_errors

errors = repertoire_load_errors()
for profile in PROFILE_POLICY:
    profile_errors = errors.get(profile, [])
    print(f"{profile}: {'OK' if not profile_errors else f'{len(profile_errors)} issue(s)'}")
    for error in profile_errors:
        print(f"  - {error}")

if any(errors.values()):
    raise SystemExit(1)
