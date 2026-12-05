"""Single writer, stable (time, insertion sequence) event ordering."""
import heapq
from collections.abc import Callable


class EventLoop:
    def __init__(self) -> None:
        self.now = 0
        self._sequence = 0
        self._queue: list[tuple[int, int, Callable[[], None]]] = []
        self.executed = 0

    def schedule(self, when: int, callback: Callable[[], None]) -> None:
        if type(when) is not int or when < self.now:
            raise ValueError("cannot schedule in the past")
        self._sequence += 1
        heapq.heappush(self._queue, (when, self._sequence, callback))

    def run(self, until: int | None = None) -> None:
        if until is not None and (type(until) is not int or until < self.now):
            raise ValueError("clock cannot move backwards")
        while self._queue and (until is None or self._queue[0][0] <= until):
            self.now, _, callback = heapq.heappop(self._queue)
            callback()
            self.executed += 1
        if until is not None:
            self.now = until
