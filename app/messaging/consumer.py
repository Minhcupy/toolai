from __future__ import annotations

import logging

import pika
from pydantic import ValidationError

from app.config import Settings
from app.domain import StageCommand, StageEvent
from app.domain.errors import StageError
from app.runner import StageRunner

logger = logging.getLogger(__name__)


class WorkerConsumer:
    def __init__(self, settings: Settings, runner: StageRunner) -> None:
        self.settings = settings
        self.runner = runner

    def run(self) -> None:
        connection = pika.BlockingConnection(pika.URLParameters(self.settings.rabbitmq_url))
        channel = connection.channel()
        channel.confirm_delivery()
        channel.basic_qos(prefetch_count=1)

        def callback(
            ch: pika.adapters.blocking_connection.BlockingChannel, method, properties, body: bytes
        ) -> None:
            command: StageCommand | None = None
            try:
                command = StageCommand.model_validate_json(body)
                self._publish(channel, StageEvent.from_command(command, "started", progress=0))
                artifacts = self.runner.execute(command)
                self._publish(
                    channel, StageEvent.from_command(command, "completed", progress=100, artifacts=artifacts)
                )
                ch.basic_ack(method.delivery_tag)
            except ValidationError:
                logger.exception("Invalid stage command")
                ch.basic_reject(method.delivery_tag, requeue=False)
            except StageError as error:
                logger.exception("Stage failed", extra={"error_code": error.code})
                if command is not None:
                    self._publish(
                        channel,
                        StageEvent.from_command(
                            command,
                            "failed",
                            errorCode=error.code,
                            retryable=error.retryable,
                            message=str(error),
                        ),
                    )
                    ch.basic_ack(method.delivery_tag)
                else:
                    ch.basic_reject(method.delivery_tag, requeue=False)
            except Exception:
                logger.exception("Unexpected worker failure")
                ch.basic_nack(method.delivery_tag, requeue=True)

        channel.basic_consume(
            queue=self.settings.rabbitmq_command_queue, on_message_callback=callback, auto_ack=False
        )
        logger.info("Worker is consuming", extra={"queue": self.settings.rabbitmq_command_queue})
        try:
            channel.start_consuming()
        finally:
            connection.close()

    def _publish(self, channel, event: StageEvent) -> None:
        state = event.event_type.rsplit(".", maxsplit=1)[-1]
        routing_key = f"stage.{state}.{event.payload.stage.lower()}"
        channel.basic_publish(
            exchange=self.settings.rabbitmq_event_exchange,
            routing_key=routing_key,
            body=event.model_dump_json(by_alias=True),
            properties=pika.BasicProperties(
                content_type="application/json", delivery_mode=2, message_id=str(event.event_id)
            ),
            mandatory=True,
        )
