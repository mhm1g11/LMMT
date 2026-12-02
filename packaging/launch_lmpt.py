"""Frozen desktop entry point; source users still run python -m lmmt."""
from lmmt.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
