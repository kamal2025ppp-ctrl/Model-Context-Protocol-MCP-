"""Trusted, local entry point; supports Sentinel's isolated Python (-I) launcher."""

import sys
from pathlib import Path

# Only the reviewed sibling package is added; no environment-dependent import path.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from tool_server.server import create_server
from tool_server.store import Store

if __name__ == "__main__":
    create_server(Store()).run(transport="stdio")
