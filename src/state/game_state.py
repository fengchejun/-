from dataclasses import dataclass, field
from typing import Optional, List, Dict, Set

from ..game.actions import GamePhase, SubPhase, Faction, DeathCause, SpeechOrder
from .player_state import PlayerState
from .action_record import SpeechRecord, VoteRecord, NightRecord


@dataclass
class NightActions:
    werewolf_kill: Optional[int] = None
    guard_protect: Optional[int] = None
    seer_check: Optional[int] = None
    witch_antidote: bool = False
    witch_poison: Optional[int] = None


@dataclass
class GameState:
    phase: GamePhase = GamePhase.SETUP
    sub_phase: Optional[SubPhase] = None
    round_number: int = 0
    is_game_over: bool = False
    winner: Optional[Faction] = None

    players: List[PlayerState] = field(default_factory=list)

    alive_player_ids: Set[int] = field(default_factory=set)
    dead_player_ids: Dict[int, DeathCause] = field(default_factory=dict)

    conversation_log: List[SpeechRecord] = field(default_factory=list)
    sheriff_id: Optional[int] = None
    vote_history: List[VoteRecord] = field(default_factory=list)
    night_history: List[NightRecord] = field(default_factory=list)

    night_actions: NightActions = field(default_factory=NightActions)

    speech_order: SpeechOrder = SpeechOrder.CLOCKWISE
    current_speaker_index: int = 0

    human_player_id: Optional[int] = None

    def get_alive_players(self) -> List[PlayerState]:
        return [p for p in self.players if p.is_alive]

    def get_player(self, player_id: int) -> Optional[PlayerState]:
        for p in self.players:
            if p.player_id == player_id:
                return p
        return None

    def get_player_by_seat(self, seat: int) -> Optional[PlayerState]:
        for p in self.players:
            if p.seat_number == seat:
                return p
        return None

    def get_alive_count(self) -> int:
        return len(self.alive_player_ids)

    def get_alive_by_faction(self, faction: Faction) -> List[PlayerState]:
        return [p for p in self.players
                if p.is_alive and p.knowledge.own_faction == faction]

    def get_alive_werewolves(self) -> List[PlayerState]:
        return self.get_alive_by_faction(Faction.WEREWOLF)

    def get_alive_villagers(self) -> List[PlayerState]:
        return self.get_alive_by_faction(Faction.VILLAGER)

    def announce_death(self, player_id: int, cause: DeathCause):
        player = self.get_player(player_id)
        if player:
            player.die(cause)
        self.alive_player_ids.discard(player_id)
        self.dead_player_ids[player_id] = cause

    def all_werewolves_dead(self) -> bool:
        wolves = [p for p in self.players
                  if p.knowledge.own_faction == Faction.WEREWOLF]
        return all(not p.is_alive for p in wolves)

    def all_villagers_dead(self) -> bool:
        from ..roles.villager import Villager
        villagers = [p for p in self.players
                     if isinstance(p.role, Villager)]
        return all(not p.is_alive for p in villagers)

    def all_gods_dead(self) -> bool:
        from ..roles.villager import Villager
        from ..roles.werewolf import Werewolf
        gods = [p for p in self.players
                if not isinstance(p.role, Villager)
                and not isinstance(p.role, Werewolf)]
        return all(not p.is_alive for p in gods)

    def add_speech(self, speaker_id: int, content: str):
        self.conversation_log.append(SpeechRecord(
            speaker_id=speaker_id,
            content=content,
            round_number=self.round_number,
            phase=self.phase.value
        ))
