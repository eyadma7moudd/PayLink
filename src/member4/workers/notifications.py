"""RabbitMQ consumer process for payment outcome notifications."""
import asyncio
import json
import os
import aio_pika
from src.db.session import SessionLocal
from src.member4.services.notifications import NotificationService
from src.member4.services.notification_persistence import process_payment_notification
from src.member4.services.provider_adapters import configured_senders
from src.member4.services.rabbitmq import QUEUE_NAME

async def main():
    connection = await aio_pika.connect_robust(os.getenv("RABBITMQ_URL", "amqp://guest:guest@rabbitmq/"))
    async with connection:
        channel = await connection.channel()
        await channel.set_qos(prefetch_count=10)
        queue = await channel.declare_queue(QUEUE_NAME, durable=True)
        async with queue.iterator() as messages:
            async for message in messages:
                async with message.process(requeue=True):
                    event = json.loads(message.body)
                    db = SessionLocal()
                    try:
                        service = NotificationService(configured_senders())
                        process_payment_notification(db, event, service)
                    finally:
                        db.close()

if __name__ == "__main__":
    asyncio.run(main())
