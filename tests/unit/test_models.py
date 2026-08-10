from app.domain.models import StageCommand


def test_command_aliases_and_idempotency_key() -> None:
    command = StageCommand.model_validate(
        {
            "eventId": "7dc5db8e-b5ff-4a01-b9e3-54d16093211a",
            "eventType": "media.stage.execute",
            "eventVersion": 1,
            "occurredAt": "2026-01-01T00:00:00Z",
            "correlationId": "ebcf409e-57cd-403c-a535-f48481f536b4",
            "projectId": "6ab184f1-5f5a-49e1-a3ad-f6895789c53f",
            "jobId": "f7bc0ded-f257-461c-b544-ed569c89c742",
            "attempt": 1,
            "payload": {"stage": "PROBE_MEDIA", "inputs": [], "config": {}},
        }
    )
    assert command.idempotency_key == "f7bc0ded-f257-461c-b544-ed569c89c742:PROBE_MEDIA:1"
