"""Transport boundary. Only the in-memory simulator is implemented."""

from abc import ABC, abstractmethod
from typing import Optional


def command_for(device_id: Optional[int], enabled: bool) -> str:
    target = "ALL" if device_id is None else f"DEV{device_id}"
    return target + ("_ON" if enabled else "_OFF")


class Communication(ABC):
    @abstractmethod
    def send(self, command: str) -> None:
        """Apply in the simulator or raise. Never block the Qt thread.

        For serial/network hardware use a worker and a pending/acknowledged
        state machine in the controller. Sending bytes alone is not an ACK.
        """


class Simulation(Communication):
    def __init__(self):
        self.last_command = None

    def send(self, command):
        self.last_command = command
