"""Interrupteurs des défauts injectés (documentés dans reference/DEFECTS.md).

Par défaut, les 10 défauts sont actifs. `SUT_FIXES=D01,D04` corrige D01 et D04,
`SUT_FIXES=all` donne la version corrigée de référence.
"""
import os

ALL_DEFECTS = frozenset(f"D{i:02d}" for i in range(1, 11))


def _fixed_from_env() -> frozenset:
    raw = os.environ.get("SUT_FIXES", "").strip()
    if raw.lower() == "all":
        return ALL_DEFECTS
    return frozenset(x.strip().upper() for x in raw.split(",") if x.strip())


FIXED = _fixed_from_env()


def active(defect_id: str) -> bool:
    return defect_id not in FIXED
