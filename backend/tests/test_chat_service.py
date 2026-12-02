from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services import turn_service, upload_service
from app.services.llm.providers.types import UsageData


@pytest.mark.asyncio
async def test_handle_process_background_success(db):
    """Test that process_background calls LLM service and saves messages."""
    # Setup
    chat_id = 1
    user_message = "Hello AI"
    fake_response = "Hello Human"

    # Mock LLM Service — process_chat returns
    # (final_text, execution_log, total_usage, provider_name, model_name)
    with patch("app.services.llm.process_chat", new_callable=AsyncMock) as mock_process:
        mock_process.return_value = (
            fake_response,
            [],
            UsageData(),
            "google",
            "gemini-2.5-flash",
        )

        # Mock Queue
        mock_queue = AsyncMock()
        with patch(
            "app.services.llm.get_event_queue", new_callable=AsyncMock
        ) as mock_get_queue:
            mock_get_queue.return_value = mock_queue

            # The service opens its own `database.SessionLocal()`.

            with patch("app.core.database.SessionLocal") as mock_session_cls:
                mock_db_instance = MagicMock()
                mock_session_cls.return_value = mock_db_instance

                # Execute
                await turn_service.handle_process_background(chat_id, user_message)

                # Verify
                mock_process.assert_called_once()
                # Check that a message was added (mock_db_instance.add called)
                assert mock_db_instance.add.call_count >= 1
                mock_db_instance.commit.assert_called()

                # Verify Event emitted
                mock_get_queue.assert_called_with(chat_id)
                assert mock_queue.put.call_count >= 1
                args, _ = mock_queue.put.call_args
                event_data = args[0]
                assert event_data["event"] == "message_complete"


@pytest.mark.asyncio
async def test_handle_upload_background_success(db):
    """The upload runs import -> layout -> visualization over networkx-api's REST
    routes, never as MCP tools (ADR 0035), and updates the chat.
    """
    chat_id = 1
    initial_network_id = 100
    new_network_id = 101
    graphml = "<graph></graph>"

    with (
        patch(
            "app.services.network_service.import_graphml", new_callable=AsyncMock
        ) as mock_import,
        patch(
            "app.services.network_service.calculate_initial_layout",
            new_callable=AsyncMock,
        ) as mock_layout,
        patch(
            "app.services.network_service.build_visualization", new_callable=AsyncMock
        ) as mock_vis,
        patch(
            "app.services.llm.mcp_client.execute_tool", new_callable=AsyncMock
        ) as mock_exec,
        patch(
            "app.services.llm.context.build_data_overview", new_callable=AsyncMock
        ) as mock_overview,
        patch(
            "app.services.llm.get_event_queue", new_callable=AsyncMock
        ) as mock_get_queue,
        patch("app.core.database.SessionLocal") as mock_session_cls,
    ):
        mock_import.return_value = new_network_id
        mock_vis.return_value = {"network_id": new_network_id, "nodes": [], "links": []}
        mock_overview.return_value = ("", "")
        mock_queue = AsyncMock()
        mock_get_queue.return_value = mock_queue

        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        mock_chat = MagicMock()
        mock_chat.id = chat_id
        mock_chat.network_id = initial_network_id
        mock_db.query.return_value.filter.return_value.first.return_value = mock_chat

        await upload_service.handle_upload_background(
            chat_id, initial_network_id, graphml
        )

        mock_import.assert_awaited_once_with(initial_network_id, graphml)
        mock_layout.assert_awaited_once_with(new_network_id)
        mock_vis.assert_awaited_once_with(new_network_id)
        mock_exec.assert_not_called()

        assert mock_chat.network_id == new_network_id
        mock_db.commit.assert_called()
        events = [call[0][0]["event"] for call in mock_queue.put.call_args_list]
        assert "render_update" in events


@pytest.mark.asyncio
async def test_process_chat_failure_emits_agent_error(db):
    """A backend failure must not be sent as an SSE event named `error`:
    EventSource routes that name to onerror, which shows a lost connection.
    """
    import asyncio
    import json

    from app.services.llm import service

    queue = asyncio.Queue()
    with patch.object(service.events, "get_event_queue", AsyncMock(return_value=queue)):
        text, *_ = await service.process_chat(999999, "hi", db)

    event = queue.get_nowait()
    assert event["event"] == "agent_error"
    assert "Chat not found" in json.loads(event["data"])
    assert text.startswith(':::error{title="ValueError"}')
    assert "Chat not found" in text


def test_error_reply_separates_provider_message_from_raw_detail():
    """A provider error becomes a card: readable message up front, the
    response repr kept as folded detail rather than as the reply itself."""
    from app.services.llm import service

    class ClientError(Exception):
        def __init__(self):
            self.code = 404
            self.status = "NOT_FOUND"
            self.message = "Publisher model gemini-x was not found."
            super().__init__("404 NOT_FOUND. {'error': {'code': 404}}")

    reply = service._error_reply(ClientError())
    assert reply.startswith(':::error{title="ClientError 404 NOT_FOUND"}\n')
    assert "Publisher model gemini-x was not found." in reply
    assert "```text\n404 NOT_FOUND. {'error': {'code': 404}}\n```" in reply


def test_error_block_keeps_quotes_out_of_the_title_attribute():
    from app.services.llm import markup

    block = markup.error_block('Bad "name"\nhere', "summary")
    assert block.splitlines()[0] == ":::error{title=\"Bad 'name' here\"}"


_TOOL_LOG = [
    {
        "step_type": "tool_execution",
        "thought": "",
        "tool_calls": [{"name": "network_info", "args": {}, "status": "completed"}],
    }
]


def _run_turn(process_result, sessions, queue):
    from contextlib import ExitStack

    stack = ExitStack()
    stack.enter_context(
        patch(
            "app.services.llm.process_chat",
            new_callable=AsyncMock,
            return_value=process_result,
        )
    )
    stack.enter_context(
        patch(
            "app.services.llm.get_event_queue",
            new_callable=AsyncMock,
            return_value=queue,
        )
    )
    stack.enter_context(
        patch("app.core.database.SessionLocal", side_effect=list(sessions))
    )
    return stack


@pytest.mark.asyncio
async def test_reply_usage_and_tool_executions_commit_together():
    db = MagicMock()
    usage = UsageData(input_tokens=10, output_tokens=5)
    with (
        _run_turn(("Done", _TOOL_LOG, usage, "google", "m"), [db], AsyncMock()),
        patch.object(turn_service, "_maybe_autoname_chat", AsyncMock()),
    ):
        await turn_service.handle_process_background(1, "hi")

    db.commit.assert_called_once()
    added = [type(call.args[0]).__name__ for call in db.add.call_args_list]
    assert added == ["ChatMessage", "LlmUsage", "ToolExecution"]


@pytest.mark.asyncio
async def test_storage_failure_leaves_one_sanitized_failure_reply():
    turn_db = MagicMock()
    turn_db.commit.side_effect = RuntimeError("INSERT ... password=secret")
    failure_db = MagicMock()
    queue = AsyncMock()
    with _run_turn(
        ("Done", _TOOL_LOG, UsageData(), "google", "m"), [turn_db, failure_db], queue
    ):
        await turn_service.handle_process_background(1, "hi")

    turn_db.rollback.assert_called_once()
    failure_reply = failure_db.add.call_args.args[0]
    assert failure_reply.content.startswith(':::error{title="RuntimeError"}')
    assert "secret" not in failure_reply.content
    events = [call.args[0] for call in queue.put.call_args_list]
    assert [event["event"] for event in events] == ["agent_error", "message_complete"]
    assert all("secret" not in str(event["data"]) for event in events)


@pytest.mark.asyncio
async def test_autoname_failure_does_not_report_the_turn_as_failed():
    db = MagicMock()
    queue = AsyncMock()
    with (
        _run_turn(("Done", [], UsageData(), "google", "m"), [db], queue),
        patch.object(
            turn_service,
            "_maybe_autoname_chat",
            AsyncMock(side_effect=RuntimeError("title failed")),
        ),
        patch.object(turn_service, "_report_turn_failure", AsyncMock()) as report,
    ):
        await turn_service.handle_process_background(1, "hi")

    report.assert_not_called()
    db.close.assert_called_once()
    assert queue.put.call_args.args[0]["event"] == "message_complete"
