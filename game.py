"""潜水艦撃沈ゲーム — ルールエンジン (Rules engine)

== What this file does (English) ==
This file contains ONLY the rules of the game. It never decides what to do;
it only knows what is allowed and what happens. main.py and strategy.py use it.

Contents, top to bottom:
  1. Constants   ROWS / SIZE / NUM_SUBS / MAX_HP, the 4 directions (N/S/E/W),
                 and the 4 possible replies to a torpedo: MISS, WAVE (波高し),
                 HIT (命中), SUNK (命中！撃沈！).
  2. Coordinate helpers
                 A square is stored as (row, col), both starting at 0.
                 "A-1" = (0, 0), "C-3" = (2, 2), "E-5" = (4, 4). Row A is north.
                 cell_str() turns (2, 2) into "C-3"; parse_cell() does the reverse
                 and accepts "c3", "C-3", full-width "Ｃ－３", etc.
                 parse_dir() / parse_result() read directions and replies typed in
                 English or Japanese. neighbors8() gives the 8 squares around a square.
  3. Action      One turn's action: either an attack on a target square, or a
                 move of one sub in a direction by 1-2 squares. announce() makes
                 the sentence to say out loud, e.g. 『C-3に魚雷発射！』.
  4. Sub / Fleet Your own 4 submarines with their true positions and HP.
                 receive_attack() applies an enemy torpedo and returns the reply.
                 legal_attacks() / legal_moves() list every action the rules allow.
                 apply_move() actually moves a sub.
  5. Intel       What you know about the enemy: history of your shots and their
                 results, enemy shots, enemy move announcements, which enemy subs
                 are sunk (and where), and the enemy's estimated total HP.
  6. View        A bundle (turn number + copy of your fleet + Intel) handed to a
                 strategy so it can decide. blocked = squares nobody may move onto.
  7. is_legal()  Checks whether a given action is allowed right now.

盤面: 5x5。縦 A〜E（A が北）、横 1〜5（1 が西）。座標は "C-3" の形式。
ルールは「潜水艦撃沈ゲームの説明.xlsx」に準拠:
  * 自軍の潜水艦 4 隻、各 HP 3、1 マスに 1 隻
  * 1 ターンに 1 隻だけが「攻撃」か「移動」のどちらかを行う
  * 攻撃: 発射する潜水艦の周囲 8 マスのどれか 1 マス（自軍の潜水艦がいるマスは不可）
  * 移動: 東西南北のどれか 1 方向に 1〜2 マス。自軍の潜水艦がいるマスへは不可。
          撃沈された潜水艦（HP 0）のマスへの移動・通過は不可（敵味方とも）
  * 被攻撃時の応答: そのマスにいる → 命中（HP-1、0 になれば 命中！撃沈！）
                    周囲 8 マスにいる → 波高し / それ以外 → ハズレ
"""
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

Cell = tuple[int, int]  # (row, col)、どちらも 0 始まり


# ---------------------------------------------------------------- 座標ユーティリティ
def in_board(cell: Cell) -> bool:
    """True if the square is inside the 5x5 board."""
    r, c = cell
    return 0 <= r < SIZE and 0 <= c < SIZE


def all_cells() -> list[Cell]:
    """Every square on the board, from A-1 to E-5 (25 squares)."""
    return [(r, c) for r in range(SIZE) for c in range(SIZE)]


def cell_str(cell: Cell) -> str:
    """Turn (row, col) into the spoken form, e.g. (2, 2) -> "C-3"."""
    r, c = cell
    return f"{ROWS[r]}-{c + 1}"


def _norm(s: str) -> str:
    """Tidy typed text: full-width -> half-width, trim spaces, upper-case."""
    return unicodedata.normalize("NFKC", s).strip().upper()


def parse_cell(s: str) -> Cell | None:
    """"C-3" / "c3" / "Ｃ－３" などを (2, 2) に変換する。不正なら None。"""
    t = re.sub(r"[\s\-_ー－‐・]", "", _norm(s))
    m = re.fullmatch(r"([A-E])([1-5])", t)
    if not m:
        return None
    return ROWS.index(m.group(1)), int(m.group(2)) - 1


def parse_dir(s: str) -> str | None:
    """Read a direction typed as N/S/E/W, North..., or 北/南/東/西. Returns "N"/"S"/"E"/"W" or None."""
    return _DIR_ALIASES.get(_norm(s))


def parse_result(s: str) -> str | None:
    """Read a torpedo reply typed as m/w/h/s or ハズレ/波高し/命中/撃沈. Returns MISS/WAVE/HIT/SUNK or None."""
    t = re.sub(r"[\s!！・、]", "", _norm(s))
    return _RESULT_ALIASES.get(t)


def neighbors8(cell: Cell) -> list[Cell]:
    """The (up to) 8 squares around a square: the torpedo range, and the 波高し range."""
    r, c = cell
    out = []
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if (dr or dc) and in_board((r + dr, c + dc)):
                out.append((r + dr, c + dc))
    return out


def step(cell: Cell, direction: str, n: int = 1) -> Cell:
    """The square n steps away in a direction. May be off the board; check with in_board()."""
    dr, dc = DIRS[direction]
    return cell[0] + dr * n, cell[1] + dc * n


# ---------------------------------------------------------------- 行動
@dataclass(frozen=True)
class Action:
    kind: str                 # "attack" | "move"
    sub_id: int               # 行動する自軍潜水艦の番号（相手には伝えない）
    target: Cell | None = None   # attack のとき
    direction: str | None = None  # move のとき N/S/E/W
    distance: int = 0             # move のとき 1 or 2

    def announce(self) -> str:
        """相手に口頭で伝える文言。"""
        if self.kind == "attack":
            return f"『{cell_str(self.target)}に魚雷発射！』"
        return f"『潜水艦を{DIR_JA[self.direction]}に{self.distance}マス移動！』"


# ---------------------------------------------------------------- 艦隊
@dataclass
class Sub:
    id: int
    pos: Cell
    hp: int = MAX_HP

    @property
    def alive(self) -> bool:
        """True while HP is 1 or more. A sub with HP 0 is sunk and can't act."""
        return self.hp > 0


class Fleet:
    """自軍の艦隊（真の位置と HP を持つ）。"""

    def __init__(self, positions: list[Cell]):
        """Create the fleet from 4 starting squares. Subs are numbered 1-4 in that order."""
        validate_placement(positions)
        self.subs = [Sub(i + 1, p) for i, p in enumerate(positions)]

    # --- 参照
    def alive_subs(self) -> list[Sub]:
        """Subs that are not sunk."""
        return [s for s in self.subs if s.alive]

    def get(self, sub_id: int) -> Sub:
        """The sub with this number (1-4)."""
        return next(s for s in self.subs if s.id == sub_id)

    def alive_at(self, cell: Cell) -> Sub | None:
        """The living sub on this square, or None."""
        return next((s for s in self.subs if s.alive and s.pos == cell), None)

    def sunk_cells(self) -> set[Cell]:
        """Squares where our sunk subs lie (nobody may move onto or through them)."""
        return {s.pos for s in self.subs if not s.alive}

    def total_hp(self) -> int:
        """Sum of HP of all our subs (used for the time-limit judgement)."""
        return sum(s.hp for s in self.subs)

    def defeated(self) -> bool:
        """True when every sub is sunk (game over, we lose)."""
        return not self.alive_subs()

    # --- 被攻撃
    def receive_attack(self, cell: Cell) -> str:
        """Apply an enemy torpedo on a square and return our reply:
        sub there -> HP-1, HIT (or SUNK if HP reaches 0)
        sub in the 8 squares around -> WAVE (波高し), no damage
        otherwise -> MISS"""
        sub = self.alive_at(cell)
        if sub:
            sub.hp -= 1
            return SUNK if sub.hp == 0 else HIT
        if any(s.pos in neighbors8(cell) for s in self.alive_subs()):
            return WAVE
        return MISS

    # --- 合法手
    def legal_attacks(self) -> list[Action]:
        """Every legal attack: for each living sub, each neighbour square without one of our own subs."""
        acts = []
        for s in self.alive_subs():
            for t in neighbors8(s.pos):
                if not self.alive_at(t):
                    acts.append(Action("attack", s.id, target=t))
        return acts

    def attackable_cells(self) -> set[Cell]:
        """All squares we could fire at this turn (any sub)."""
        return {a.target for a in self.legal_attacks()}

    def move_dest(self, sub: Sub, direction: str, n: int, blocked: set[Cell]) -> Cell | None:
        """移動先を返す。不可なら None。blocked = 撃沈艦のマス（自軍＋判明している敵軍）。"""
        if not sub.alive or n not in (1, 2):
            return None
        cur = sub.pos
        for _ in range(n):
            cur = step(cur, direction)
            if not in_board(cur) or cur in blocked:
                return None
        if self.alive_at(cur):
            return None
        return cur

    def legal_moves(self, blocked: set[Cell]) -> list[Action]:
        """Every legal move: each living sub x 4 directions x 1 or 2 squares, if move_dest() allows it."""
        acts = []
        for s in self.alive_subs():
            for d in DIRS:
                for n in (1, 2):
                    if self.move_dest(s, d, n, blocked) is not None:
                        acts.append(Action("move", s.id, direction=d, distance=n))
        return acts

    def apply_move(self, action: Action, blocked: set[Cell]) -> None:
        """Move a sub for real. Raises ValueError if the move breaks the rules."""
        sub = self.get(action.sub_id)
        dest = self.move_dest(sub, action.direction, action.distance, blocked)
        if dest is None:
            raise ValueError("不正な移動です")
        sub.pos = dest

    def copy(self) -> "Fleet":
        """An independent copy, so a strategy can experiment without changing the real fleet."""
        f = Fleet.__new__(Fleet)
        f.subs = [Sub(s.id, s.pos, s.hp) for s in self.subs]
        return f


def validate_placement(positions: list[Cell]) -> None:
    """Check a starting placement: exactly 4 squares, all different, all on the board. Raises ValueError if not."""
    if len(positions) != NUM_SUBS:
        raise ValueError(f"潜水艦は {NUM_SUBS} 隻配置してください")
    if len(set(positions)) != NUM_SUBS: # remove duplicates and check length again
        raise ValueError("同じマスには 1 隻しか配置できません")
    if not all(in_board(p) for p in positions): # check if all positions are on the board
        raise ValueError("盤面外の座標があります")


# ---------------------------------------------------------------- 情報（相手について分かっていること）
@dataclass
class Intel:
    """自軍から見た、対戦の記録と敵について判明している情報。"""
    my_attacks: list[tuple[int, Cell, str]] = field(default_factory=list)      # (turn, target, result)
    enemy_attacks: list[tuple[int, Cell, str]] = field(default_factory=list)   # (turn, target, result)
    enemy_moves: list[tuple[int, str, int]] = field(default_factory=list)      # (turn, direction, distance)
    enemy_sunk: set[Cell] = field(default_factory=set)
    enemy_hits: int = 0   # 敵に与えた命中数（撃沈を含む）

    @property
    def enemy_alive(self) -> int:
        """How many enemy subs are still alive (4 minus the ones we sank)."""
        return NUM_SUBS - len(self.enemy_sunk)

    @property
    def enemy_hp(self) -> int:
        """Estimated enemy total HP: 12 minus the number of our hits."""
        return NUM_SUBS * MAX_HP - self.enemy_hits

    def record_my_attack(self, turn: int, target: Cell, result: str) -> None:
        """Remember our torpedo and its reply; count hits and note where an enemy sub sank."""
        self.my_attacks.append((turn, target, result))
        if result in (HIT, SUNK):
            self.enemy_hits += 1
        if result == SUNK:
            self.enemy_sunk.add(target)

    def record_enemy_attack(self, turn: int, target: Cell, result: str) -> None:
        """Remember an enemy torpedo on us and the reply we gave."""
        self.enemy_attacks.append((turn, target, result))

    def record_enemy_move(self, turn: int, direction: str, n: int) -> None:
        """Remember an enemy move announcement (direction and number of squares)."""
        self.enemy_moves.append((turn, direction, n))


@dataclass
class View:
    """戦略に渡す情報。my_fleet はコピーなので書き換えても本体に影響しない。"""
    turn: int
    my_fleet: Fleet
    intel: Intel

    @property
    def blocked(self) -> set[Cell]:
        """Squares no sub may move onto or through: our sunk subs + known sunk enemy subs."""
        return self.my_fleet.sunk_cells() | self.intel.enemy_sunk

    def legal_actions(self) -> list[Action]:
        """Every action we may take this turn (all legal attacks + all legal moves)."""
        return self.my_fleet.legal_attacks() + self.my_fleet.legal_moves(self.blocked)


def is_legal(action: Action, fleet: Fleet, blocked: set[Cell]) -> bool:
    """True if this action is allowed right now: the sub is alive, an attack hits one of
    its 8 neighbours (not a square with our own sub), or a move is possible."""
    sub = next((s for s in fleet.subs if s.id == action.sub_id), None)
    if sub is None or not sub.alive:
        return False
    if action.kind == "attack":
        return action.target in neighbors8(sub.pos) and not fleet.alive_at(action.target)
    if action.kind == "move":
        return fleet.move_dest(sub, action.direction, action.distance, blocked) is not None
    return False
