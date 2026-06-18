from enum import Enum, auto


class GamePhase(Enum):
    SETUP = "setup"
    NIGHT = "night"
    DAWN = "dawn"
    SHERIFF_ELECTION = "sheriff_election"
    DAY_SPEECH = "day_speech"
    DAY_VOTE = "day_vote"
    LAST_WORDS = "last_words"
    GAME_OVER = "game_over"


class SubPhase(Enum):
    WEREWOLF_DISCUSS = "werewolf_discuss"
    WEREWOLF_VOTE = "werewolf_vote"
    GUARD_PROTECT = "guard_protect"
    SEER_CHECK = "seer_check"
    WITCH_ANTIDOTE = "witch_antidote"
    WITCH_POISON = "witch_poison"
    HUNTER_CONFIRM = "hunter_confirm"
    DEATH_ANNOUNCEMENT = "death_announcement"
    SHERIFF_CANDIDATE_DECLARE = "sheriff_candidate_declare"
    SHERIFF_CANDIDATE_SPEECH = "sheriff_candidate_speech"
    SHERIFF_CANDIDATE_WITHDRAW = "sheriff_candidate_withdraw"
    SHERIFF_VOTE = "sheriff_vote"
    SPEECH = "speech"
    VOTING = "voting"
    TIE_PK_SPEECH = "tie_pk_speech"
    TIE_PK_VOTE = "tie_pk_vote"


class Faction(Enum):
    WEREWOLF = "werewolf"
    VILLAGER = "villager"


class ActionType(Enum):
    KILL = "kill"
    CHECK = "check"
    PROTECT = "protect"
    ANTIDOTE = "antidote"
    POISON = "poison"
    SHOOT = "shoot"
    SELF_EXPLODE = "self_explode"
    SPEECH = "speech"
    VOTE = "vote"
    ABSTAIN = "abstain"


class DeathCause(Enum):
    WEREWOLF_KILL = "werewolf_kill"
    SELF_EXPLODE = "self_explode"  # 狼人自爆
    POISON = "poison"
    VOTE = "vote"
    GUARD_WITCH_CONFLICT = "guard_witch_conflict"  # 奶穿


class SpeechOrder(Enum):
    CLOCKWISE = "clockwise"
    COUNTERCLOCKWISE = "counterclockwise"
