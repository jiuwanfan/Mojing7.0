import asyncio
from typing import Any


class EventBus:
    def __init__(self):
        self.listeners: set[asyncio.Queue] = set()

    def subscribe(self) -> asyncio.Queue:
        listener: asyncio.Queue = asyncio.Queue()
        self.listeners.add(listener)
        return listener

    def unsubscribe(self, listener: asyncio.Queue) -> None:
        self.listeners.discard(listener)

    async def publish(self, event: dict[str, Any]) -> None:
        for listener in list(self.listeners):
            await listener.put(event)
