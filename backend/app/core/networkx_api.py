"""Where networkx-api is reached, for both its MCP endpoint and its REST routes."""

import os

# networkx-api serves on port 8001; see networkx-api/Dockerfile.
NETWORKX_API_URL = os.getenv("NETWORKX_API_URL") or "http://networkx-api:8001"
