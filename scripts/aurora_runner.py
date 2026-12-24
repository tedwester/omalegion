#!/usr/bin/env python3
"""Background entry point for Aurora Sync (avoids double-importing legion)."""

from legion.aurora import run

if __name__ == "__main__":
    run()
