"""Support ``python -m news_from_ai`` with the same command dispatcher."""

from news_from_ai.dispatch import main

if __name__ == "__main__":
    raise SystemExit(main())
