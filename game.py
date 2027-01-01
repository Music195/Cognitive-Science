from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

ROWS = "ABCDE"
SIZE = 5
NUM_SUBS = 4
MAX_HP = 3

DIRS = {"N": (-1, 0), "S": (1, 0), "E": (0, 1), "W": (0, -1)}
DIR_JA = {"N": "北", "S": "南", "E": "東", "W": "西"}
_DIR_ALIASES = {
    "N": "N", "NORTH": "N", "北": "N",
    "S": "S", "SOUTH": "S", "南": "S",
    "E": "E", "EAST": "E", "東": "E",
    "W": "W", "WEST": "W", "西": "W",
}

MISS, WAVE, HIT, SUNK = "miss", "wave", "hit", "sunk"
RESULT_JA = {MISS: "ハズレ！", WAVE: "波高し！", HIT: "命中！", SUNK: "命中！撃沈！"}
_RESULT_ALIASES = {
    "M": MISS, "MISS": MISS, "ハズレ": MISS, "はずれ": MISS, "外れ": MISS,
    "W": WAVE, "WAVE": WAVE, "波高し": WAVE, "なみたかし": WAVE,
    "H": HIT, "HIT": HIT, "命中": HIT,
    "S": SUNK, "SUNK": SUNK, "撃沈": SUNK, "命中撃沈": SUNK,
}

Cell = tuple[int, int]


def in_board(cell: Cell) -> bool:
    r, c = cell
    return 0 <= r < SIZE and 0 <= c < SIZE


def all_cells() -> list[Cell]:
    return [(r, c) for r in range(SIZE) for c in range(SIZE)]


def cell_str(cell: Cell) -> str:
    r, c = cell
    return f"{ROWS[r]}-{c + 1}"


def _norm(s: str) -> str:
    return unicodedata.normalize("NFKC", s).strip().upper()


def parse_cell(s: str) -> Cell | None:
    t = re.sub(r"[\s\-_ー－‐・]", "", _norm(s))
    m = re.fullmatch(r"([A-E])([1-5])", t)
    if not m:
        return None
    return ROWS.index(m.group(1)), int(m.group(2)) - 1


def parse_dir(s: str) -> str | None:
    return _DIR_ALIASES.get(_norm(s))


def parse_result(s: str) -> str | None:
    t = re.sub(r"[\s!！・、]", "", _norm(s))
    return _RESULT_ALIASES.get(t)


def neighbors8(cell: Cell) -> list[Cell]:
    r, c = cell
    out = []
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if (dr or dc) and in_board((r + dr, c + dc)):
                out.append((r + dr, c + dc))
    return out


def step(cell: Cell, direction: str, n: int = 1) -> Cell:
    dr, dc = DIRS[direction]
    return cell[0] + dr * n, cell[1] + dc * n


@dataclass(frozen=True)
class Action:
    kind: str
    sub_id: int
    target: Cell | None = None
    direction: str | None = None
    distance: int = 0

    def announce(self) -> str:
        if self.kind == "attack":
            return f"『{cell_str(self.target)}に魚雷発射！』"
        return f"『潜水艦を{DIR_JA[self.direction]}に{self.distance}マス移動！』"


@dataclass
class Sub:
    id: int
    pos: Cell
    hp: int = MAX_HP

    @property
    def alive(self) -> bool:
        return self.hp > 0


class Fleet:

    def __init__(self, positions: list[Cell]):
        validate_placement(positions)
        self.subs = [Sub(i + 1, p) for i, p in enumerate(positions)]

    def alive_subs(self) -> list[Sub]:
        return [s for s in self.subs if s.alive]

    def get(self, sub_id: int) -> Sub:
        return next(s for s in self.subs if s.id == sub_id)

    def alive_at(self, cell: Cell) -> Sub | None:
        return next((s for s in self.subs if s.alive and s.pos == cell), None)

    def sunk_cells(self) -> set[Cell]:
        return {s.pos for s in self.subs if not s.alive}

    def total_hp(self) -> int:
        return sum(s.hp for s in self.subs)

    def defeated(self) -> bool:
        return not self.alive_subs()

    def receive_attack(self, cell: Cell) -> str:
        sub = self.alive_at(cell)
        if sub:
            sub.hp -= 1
            return SUNK if sub.hp == 0 else HIT
        if any(s.pos in neighbors8(cell) for s in self.alive_subs()):
            return WAVE
        return MISS

    def legal_attacks(self) -> list[Action]:
        acts = []
        for s in self.alive_subs():
            for t in neighbors8(s.pos):
                if not self.alive_at(t):
                    acts.append(Action("attack", s.id, target=t))
        return acts

    def attackable_cells(self) -> set[Cell]:
        return {a.target for a in self.legal_attacks()}

    def move_dest(self, sub: Sub, direction: str, n: int, blocked: set[Cell]) -> Cell | None:
        if not sub.alive or direction not in DIRS or n not in (1, 2):
            return None
        cur = sub.pos
        for _ in range(n):
            cur = step(cur, direction)
            if not in_board(cur) or cur in blocked:
                return None
        if self.alive_at(cur):
            return None
        return cur

    # Wrecks block both the path and destination.
    def legal_moves(self, blocked: set[Cell]) -> list[Action]:
        acts = []
        for s in self.alive_subs():
            for d in DIRS:
                for n in (1, 2):
                    if self.move_dest(s, d, n, blocked) is not None:
                        acts.append(Action("move", s.id, direction=d, distance=n))
        return acts

    def apply_move(self, action: Action, blocked: set[Cell]) -> None:
        sub = self.get(action.sub_id)
        dest = self.move_dest(sub, action.direction, action.distance, blocked)
        if dest is None:
            raise ValueError("不正な移動です")
        sub.pos = dest

    def copy(self) -> "Fleet":
        f = Fleet.__new__(Fleet)
        f.subs = [Sub(s.id, s.pos, s.hp) for s in self.subs]
        return f


def validate_placement(positions: list[Cell]) -> None:
    if len(positions) != NUM_SUBS:
        raise ValueError(f"潜水艦は {NUM_SUBS} 隻配置してください")
    if len(set(positions)) != NUM_SUBS:
        raise ValueError("同じマスには 1 隻しか配置できません")
    if not all(in_board(p) for p in positions):
        raise ValueError("盤面外の座標があります")


@dataclass
class Intel:
    my_attacks: list[tuple[int, Cell, str]] = field(default_factory=list)
    enemy_attacks: list[tuple[int, Cell, str]] = field(default_factory=list)
    enemy_moves: list[tuple[int, str, int]] = field(default_factory=list)
    enemy_sunk: set[Cell] = field(default_factory=set)
    enemy_hits: int = 0

    @property
    def enemy_alive(self) -> int:
        return NUM_SUBS - len(self.enemy_sunk)

    @property
    def enemy_hp(self) -> int:
        return NUM_SUBS * MAX_HP - self.enemy_hits

    def record_my_attack(self, turn: int, target: Cell, result: str) -> None:
        self.my_attacks.append((turn, target, result))
        if result in (HIT, SUNK):
            self.enemy_hits += 1
        if result == SUNK:
            self.enemy_sunk.add(target)

    def record_enemy_attack(self, turn: int, target: Cell, result: str) -> None:
        self.enemy_attacks.append((turn, target, result))

    def record_enemy_move(self, turn: int, direction: str, n: int) -> None:
        self.enemy_moves.append((turn, direction, n))


@dataclass
class View:
    turn: int
    my_fleet: Fleet
    intel: Intel

    @property
    def blocked(self) -> set[Cell]:
        return self.my_fleet.sunk_cells() | self.intel.enemy_sunk

    def legal_actions(self) -> list[Action]:
        return self.my_fleet.legal_attacks() + self.my_fleet.legal_moves(self.blocked)


def is_legal(action: Action, fleet: Fleet, blocked: set[Cell]) -> bool:
    sub = next((s for s in fleet.subs if s.id == action.sub_id), None)
    if sub is None or not sub.alive:
        return False
    if action.kind == "attack":
        return action.target in neighbors8(sub.pos) and not fleet.alive_at(action.target)
    if action.kind == "move":
        return fleet.move_dest(sub, action.direction, action.distance, blocked) is not None
    return False
