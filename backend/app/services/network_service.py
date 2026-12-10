"""networkx-api's REST routes, for what does not belong on the MCP tool surface.

Exporting and initialising an upload are the user's actions, not the agent's
(ADR 0035), and a drawing's node and link rows outgrow the MCP transport, so
they travel here too (ADR 0045).
"""

import httpx

from app.core.networkx_api import NETWORKX_API_URL

# A large network's GraphML is built row by row on networkx-api.
EXPORT_TIMEOUT_SECONDS = 120.0


class NetworkNotFoundError(LookupError):
    """networkx-api has no network with the requested id."""


class NetworkExportError(RuntimeError):
    """networkx-api could not be reached or failed to build the GraphML."""


def _networkx_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=NETWORKX_API_URL, timeout=EXPORT_TIMEOUT_SECONDS)


async def export_graphml(network_id: int) -> str:
    """The network as a GraphML document, from networkx-api's REST export.

    Export is not an MCP tool: it is a user action, not something the agent
    does, so it stays off the model's tool surface.
    """
    try:
        async with _networkx_client() as client:
            response = await client.get(f"/api/v1/networks/{network_id}/export")
    except httpx.HTTPError as exc:
        raise NetworkExportError(f"networkx-api unreachable: {exc}") from exc

    if response.status_code == 404:
        raise NetworkNotFoundError(f"Network {network_id} not found")
    if response.status_code != 200:
        raise NetworkExportError(
            f"networkx-api export failed ({response.status_code}): "
            f"{response.text[:500]}"
        )
    graphml = response.json().get("graphml")
    if not isinstance(graphml, str):
        raise NetworkExportError("networkx-api export returned no GraphML")
    return graphml


# --- Upload pipeline -----------------------------------------------------------
# Initialising an uploaded file is a user action too, so it goes over REST like
# export (ADR 0035). MCP capped the request at 4 MiB, below the 50MB upload cap.

# Parsing and saving a file near the upload cap.
IMPORT_TIMEOUT_SECONDS = 300.0
# The first layout of a large network (ADR 0033 keeps it to tens of seconds).
LAYOUT_TIMEOUT_SECONDS = 600.0
VISUALIZATION_TIMEOUT_SECONDS = 120.0


class NetworkPipelineError(RuntimeError):
    """A step of initialising an uploaded network failed on networkx-api."""


async def _call(method: str, path: str, timeout: float, **kwargs) -> dict:
    try:
        async with _networkx_client() as client:
            response = await client.request(method, path, timeout=timeout, **kwargs)
    except httpx.TimeoutException as exc:
        raise NetworkPipelineError(
            f"networkx-api did not answer {path} within {timeout:g} seconds"
        ) from exc
    except httpx.HTTPError as exc:
        raise NetworkPipelineError(f"networkx-api unreachable: {exc}") from exc

    if response.status_code != 200:
        try:
            detail = response.json().get("detail")
        except ValueError:
            detail = None
        raise NetworkPipelineError(
            f"networkx-api {path} failed ({response.status_code}): "
            f"{str(detail or response.text)[:500]}"
        )
    return response.json()


async def import_graphml(network_id: int, graphml: str) -> int:
    """Save `graphml` and return the network id it was saved under."""
    result = await _call(
        "POST",
        f"/api/v1/networks/{network_id}/import",
        IMPORT_TIMEOUT_SECONDS,
        content=graphml.encode("utf-8"),
        headers={"Content-Type": "application/xml; charset=utf-8"},
    )
    final_id = result.get("network_id")
    if not isinstance(final_id, int):
        raise NetworkPipelineError("networkx-api import returned no network_id")
    return final_id


async def calculate_initial_layout(network_id: int) -> str:
    """Compute the layout the app picks for a fresh upload; returns its name.

    ForceAtlas2, or spring where ForceAtlas2 would not settle (ADR 0047).
    """
    response = await _call(
        "POST",
        f"/api/v1/networks/{network_id}/layout/initial",
        LAYOUT_TIMEOUT_SECONDS,
    )
    return response["layout"]


PREVIEW_TIMEOUT_SECONDS = 30.0


async def layout_preview(network_id: int, layout: str) -> dict:
    """Thumbnail positions of one layout, saved nowhere (ADR 0055)."""
    return await _call(
        "GET",
        f"/api/v1/networks/{network_id}/layout-preview",
        PREVIEW_TIMEOUT_SECONDS,
        params={"layout": layout},
    )


async def view_snapshot(network_id: int) -> dict:
    """The network's display state: styles, layout and coordinates (ADR 0028)."""
    return await _call(
        "GET", f"/api/v1/networks/{network_id}/view-snapshot", PREVIEW_TIMEOUT_SECONDS
    )


async def restore_view_snapshot(network_id: int, snapshot: dict) -> dict:
    """Write a recorded display state back; nothing is drawn (ADR 0028)."""
    return await _call(
        "POST",
        f"/api/v1/networks/{network_id}/view-snapshot",
        PREVIEW_TIMEOUT_SECONDS,
        json=snapshot,
    )


async def build_visualization(network_id: int, with_quality: bool = True) -> dict:
    """The network as drawn from its saved style, node and link rows included.

    The one way those rows reach the backend (ADR 0045). `with_quality=False`
    skips `layout_quality` for a caller that holds it from a tool's receipt.
    """
    return await _call(
        "GET",
        f"/api/v1/networks/{network_id}/visualization",
        VISUALIZATION_TIMEOUT_SECONDS,
        params={"quality": "true" if with_quality else "false"},
    )
