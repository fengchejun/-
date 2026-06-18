from abc import ABC, abstractmethod
from typing import Optional

from ..game.actions import Faction, ActionType, GamePhase, SubPhase


class Role(ABC):
    @property
    @abstractmethod
    def faction(self) -> Faction:
        ...

    @property
    @abstractmethod
    def role_name(self) -> str:
        ...

    @property
    @abstractmethod
    def display_name(self) -> str:
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        ...

    @property
    def can_act_at_night(self) -> bool:
        return False

    @property
    def night_action_type(self) -> Optional[ActionType]:
        return None

    @property
    def night_sub_phases(self) -> list[SubPhase]:
        return []

    @property
    def has_day_ability(self) -> bool:
        return False

    def validate_action(self, target_id: int, state: "GameState", knowledge: "PlayerKnowledge") -> bool:
        return True

    def __repr__(self):
        return self.display_name
