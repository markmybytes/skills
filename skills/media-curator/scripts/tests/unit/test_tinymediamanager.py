"""Tests for the tinyMediaManager client."""

from __future__ import annotations

import io
import json
from unittest.mock import Mock

import pytest

from media_curator.services.tinymediamanager import (
    TMMClient,
    TMMConfig,
    TMMError,
    TMMStatus,
)


class _Response(io.BytesIO):
    """Minimal response context manager."""


def test_status_parses_system_response(monkeypatch: pytest.MonkeyPatch) -> None:
    client = TMMClient(TMMConfig("http://localhost:7878", "secret"))
    opener = Mock()
    opener.open.return_value = _Response(
        json.dumps(
            {
                "message": "OK",
                "data": {
                    "version": "5.3.5",
                    "state": "RUNNING",
                    "busy": False,
                    "queuedMainTasks": 0,
                },
            }
        ).encode()
    )
    monkeypatch.setattr(client, "_opener", opener)

    status = client.status()

    request = opener.open.call_args.args[0]
    assert request.get_header("Api-key") == "secret"
    assert status == TMMStatus("5.3.5", "RUNNING", False, 0)


def test_tv_sequence_uses_three_ordered_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    client = TMMClient(TMMConfig("http://localhost:7878", "secret"))
    opener = Mock()
    opener.open.side_effect = lambda *_args, **_kwargs: _Response(b'{"message":"OK"}')
    monkeypatch.setattr(client, "_opener", opener)

    client.run_tv_sequence("/library/Show")

    requests = [call.args[0] for call in opener.open.call_args_list]
    assert len(requests) == 3
    assert all(request.full_url.endswith("/api/tvshow") for request in requests)
    assert json.loads(requests[0].data)[0]["action"] == "update"
    assert json.loads(requests[0].data)[1]["action"] == "scrape"
    assert json.loads(requests[1].data)[0]["action"] == "readNfo"
    assert json.loads(requests[2].data)[0]["action"] == "rename"
    assert json.loads(requests[2].data)[1]["action"] == "writeNfo"


def test_status_without_data_raises() -> None:
    with pytest.raises(TMMError, match="no status data"):
        TMMStatus.from_dict({"message": "OK"})


def test_unsupported_module_rejected() -> None:
    client = TMMClient(TMMConfig("http://localhost:7878", "secret"))

    with pytest.raises(ValueError, match="Unsupported"):
        client.commands("invalid", [])
