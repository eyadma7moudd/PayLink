"""Durable RabbitMQ publisher for payment finalization events."""
import json
import os

QUEUE_NAME = "paylink.payment.finalized.v1"

async def publish_payment_finalized(event: dict) -> None:
    try:
        import aio_pika
    except ImportError as exc:
        raise RuntimeError("aio-pika is required for RabbitMQ publishing; install requirements.member4.txt") from exc
    status = event.get("status")
    if status not in {"Completed", "Failed"}:
        raise ValueError("Only Completed or Failed payment events may be published")
    required = {"event_id", "payment_reference", "status", "recipients"}
    missing = required - event.keys()
    if missing:
        raise ValueError(f"Missing event fields: {', '.join(sorted(missing))}")
    connection = await aio_pika.connect_robust(os.getenv("RABBITMQ_URL", "amqp://guest:guest@rabbitmq/"))
    async with connection:
        channel = await connection.channel(publisher_confirms=True)
        queue = await channel.declare_queue(QUEUE_NAME, durable=True)
        await channel.default_exchange.publish(
            aio_pika.Message(body=json.dumps(event).encode(), delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                             content_type="application/json", message_id=str(event["event_id"])),
            routing_key=queue.name,
        )
