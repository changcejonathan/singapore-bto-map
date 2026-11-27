"""The repo root for golden tests (they read committed outputs, never a temp copy)."""
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
