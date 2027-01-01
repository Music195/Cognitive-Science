from __future__ import annotations

import random

from game import (Action, Cell, View, all_cells, neighbors8, parse_cell,
                  NUM_SUBS,
                  MISS, WAVE, HIT, SUNK)


class Strategy:
    name = "base"

    def __init__(self, rng: random.Random | None = None):
        self.rng = rng or random.Random()

    def place_fleet(self) -> list[Cell]:
        raise NotImplementedError

    def choose_action(self, view: View) -> Action:
        raise NotImplementedError

    def on_my_attack_result(self, view: View, target: Cell, result: str) -> None:
        pass

    def on_enemy_attack(self, view: View, target: Cell, result: str) -> None:
        pass

    def on_enemy_move(self, view: View, direction: str, distance: int) -> None:
        pass


class RandomStrategy(Strategy):
    name = "random"

    def place_fleet(self) -> list[Cell]:
        return self.rng.sample(all_cells(), NUM_SUBS)

    def choose_action(self, view: View) -> Action:
        return self.rng.choice(view.legal_actions())


# Starting positions. One layout is chosen per game.
GGWP_PLACEMENTS = {
    "左側": ["A-1", "A-2", "D-1", "E-1"],
    "右側": ["A-5", "B-5", "E-4", "E-5"],
    "上側": ["A-1", "A-2", "A-5", "B-5"],
    "下側": ["D-1", "E-1", "E-4", "E-5"],
}


class MyTeamStrategy(Strategy):
    name = "myteam"

    def place_fleet(self) -> list[Cell]:
        self.side = self.rng.choice(list(GGWP_PLACEMENTS))
        return [parse_cell(s) for s in GGWP_PLACEMENTS[self.side]]

    def phase(self, view: View) -> str:
        return "early"

    def choose_action(self, view: View) -> Action:
        actions = view.legal_actions()
        attacks = [a for a in actions if a.kind == "attack"]
        moves = [a for a in actions if a.kind == "move"]

        if view.turn == 1 and moves:
            return self.hide_move(view, moves)

        last = self.enemy_attack_at(view, view.turn - 1)
        if last:
            target, reply = last
            if reply in (HIT, SUNK, WAVE):
                act = self.counterattack(view, target, attacks)
                if act:
                    return act
                return self.hide_move(view, moves) if moves else self.rng.choice(actions)
            if moves:
                return self.hide_move(view, moves)

        enemy_moves = view.intel.enemy_moves
        if moves and enemy_moves and enemy_moves[-1][0] == view.turn - 1:
            hit_sub = self.feint_pending(view)
            if hit_sub is not None:
                others = [m for m in moves if m.sub_id != hit_sub]
                if others:
                    return self.hide_move(view, others)
            return self.hide_move(view, moves)

        return self.rng.choice(actions)

    def estimate_enemy(self, view: View, enemy_target: Cell) -> tuple[set[Cell], set[Cell]]:
        # Discard old sightings after an enemy move.
        since = max((t for t, _, _ in view.intel.enemy_moves), default=0)
        recent = [(sq, res) for t, sq, res in view.intel.my_attacks if t > since]

        cands = set(neighbors8(enemy_target)) - view.blocked
        narrowed = set(cands)
        for sq, res in recent:
            if res == MISS:
                narrowed -= {sq, *neighbors8(sq)}
        if narrowed:
            cands = narrowed
        confirmed = {sq for sq, res in recent if res == HIT and sq not in view.blocked}
        return cands, confirmed

    def counterattack(self, view: View, enemy_target: Cell, attacks: list[Action]) -> Action | None:
        cands, confirmed = self.estimate_enemy(view, enemy_target)
        reachable = [a for a in attacks if a.target in cands]
        best = [a for a in reachable if a.target in confirmed]
        if best:
            return self.rng.choice(best)
        return self.rng.choice(reachable) if reachable else None

    def hide_move(self, view: View, moves: list[Action]) -> Action:
        return self.rng.choice(moves)

    def enemy_attack_at(self, view: View, turn: int) -> tuple[Cell, str] | None:
        for t, sq, res in view.intel.enemy_attacks:
            if t == turn:
                return sq, res
        return None

    def feint_pending(self, view: View) -> int | None:
        # A feint uses a different submarine after a counterattack.
        hit = self.enemy_attack_at(view, view.turn - 3)
        countered = any(t == view.turn - 2 for t, _, _ in view.intel.my_attacks)
        if not hit or hit[1] not in (HIT, SUNK) or not countered:
            return None
        sub = view.my_fleet.alive_at(hit[0])
        return sub.id if sub else -1


class MyV2Strategy(MyTeamStrategy):
    name = "v2"

    def __init__(self, rng: random.Random | None = None):
        super().__init__(rng)
        self.memory: dict = {}

    def place_fleet(self) -> list[Cell]:
        return super().place_fleet()

    def choose_action(self, view: View) -> Action:
        actions = view.legal_actions()
        attacks = [a for a in actions if a.kind == "attack"]
        moves = [a for a in actions if a.kind == "move"]
        return super().choose_action(view)

    def on_my_attack_result(self, view: View, target: Cell, result: str) -> None:
        pass

    def on_enemy_attack(self, view: View, target: Cell, result: str) -> None:
        pass

    def on_enemy_move(self, view: View, direction: str, distance: int) -> None:
        pass
