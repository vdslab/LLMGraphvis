"""GET /chat/{id}: what the graph view receives when it opens a chat."""

import pytest

from app.api.v1.endpoints.auth import get_current_user
from app.main import app
from app.services import network_service
from common import models


def _create_chat(db, with_node: bool):
    user = models.User(username="get-chat-user", hashed_password="not-used")
    network = models.Network(name="Fresh Network")
    db.add_all([user, network])
    db.flush()
    if with_node:
        db.add(models.Node(network_id=network.id, node_id="n0", label="n0"))
    chat = models.Chat(name="Fresh", user_id=user.id, network_id=network.id)
    db.add(chat)
    db.commit()
    db.refresh(chat)
    app.dependency_overrides[get_current_user] = lambda: user
    return chat


@pytest.fixture
def drawing_requests(monkeypatch):
    """Network ids drawn over REST. An MCP drawing tool returns only a receipt."""
    requests = []

    async def build_visualization(network_id, with_quality=True):
        requests.append(network_id)
        return {"nodes": [], "links": []}

    monkeypatch.setattr(network_service, "build_visualization", build_visualization)
    return requests


@pytest.mark.asyncio
async def test_chat_before_upload_has_no_network_and_asks_nothing(
    async_client, db, drawing_requests
):
    chat = _create_chat(db, with_node=False)

    response = await async_client.get(f"/chat/{chat.id}")

    assert response.status_code == 200
    assert response.json()["network"] is None
    assert drawing_requests == []


@pytest.mark.asyncio
async def test_chat_with_data_but_no_saved_state_is_generated(
    async_client, db, drawing_requests
):
    chat = _create_chat(db, with_node=True)

    response = await async_client.get(f"/chat/{chat.id}")

    assert response.status_code == 200
    assert response.json()["network"] == {"nodes": [], "links": []}
    assert drawing_requests == [chat.network_id]


@pytest.mark.asyncio
async def test_chat_whose_drawing_fails_still_opens(async_client, db, monkeypatch):
    chat = _create_chat(db, with_node=True)

    async def failing(network_id, with_quality=True):
        raise network_service.NetworkPipelineError("networkx-api unreachable")

    monkeypatch.setattr(network_service, "build_visualization", failing)

    response = await async_client.get(f"/chat/{chat.id}")

    assert response.status_code == 200
    assert response.json()["network"] is None
