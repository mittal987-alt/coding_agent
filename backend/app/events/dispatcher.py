from __future__ import annotations

from app.events.models import WorkflowEvent


class EventDispatcher:

    def __init__(self):

        self.subscribers = []

    def subscribe(self, callback):

        self.subscribers.append(callback)

    async def publish(

        self,

        event: WorkflowEvent,

    ):

        for subscriber in self.subscribers:

            await subscriber(event)