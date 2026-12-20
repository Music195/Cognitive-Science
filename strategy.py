"""戦略（ヒューリスティクス）を書くファイル (Strategy / heuristics)

== What this file does (English) ==
This is the "brain" of the program: it decides WHERE to place the fleet and
WHAT to do each turn. The rules themselves live in game.py.

  Strategy        The template every strategy follows. It has 5 methods:
                    place_fleet()          -> return 4 starting squares
                    choose_action(view)    -> return this turn's Action
                    on_my_attack_result()  -> called after your torpedo's reply
                    on_enemy_attack()      -> called after the enemy fires at you
                    on_enemy_move()        -> called after the enemy announces a move
                  The last three are where you update your guesses about where
                  the enemy is (e.g. after 波高し or after a hit sub moves away).
  RandomStrategy  A dummy that picks random legal actions. Use it as an opponent
                  in self-play to check that your own strategy is better.
  MyTeamStrategy  Team GGWP's strategy, implemented from the team's own plan
                  (lecture/Submarine Game Plan(1).pptx, slides ①〜⑥). Parts the
                  plan hasn't decided yet are marked TODO（未決定） and act randomly.
                  (The course forbids using generative AI to design the
                  heuristics/algorithm, so decide those parts yourselves.)
  MyV2Strategy    A copy of MyTeamStrategy to experiment with ("v2").

To add another strategy: write a new class that inherits Strategy, then add it
to the STRATEGIES dictionary in main.py.

★ ここはチームで考えたヒューリスティクス／アルゴリズムを実装する場所です。
  授業の方針により、ヒューリスティクスの検討とアルゴリズムの構築に生成 AI を
  使うことは禁止されています。RandomStrategy は「ルール上合法な手をランダムに
  選ぶだけ」の動作確認用のダミーです。

自分の戦略を作るには Strategy を継承したクラスを作り、main.py の
STRATEGIES に登録してください。各メソッドに渡される View には
  view.turn          現在のターン番号
  view.my_fleet      自軍艦隊（コピー）。.alive_subs() / .legal_attacks() など
  view.intel         敵の情報。my_attacks / enemy_attacks / enemy_moves /
                     enemy_sunk / enemy_alive / enemy_hp
  view.blocked       移動できないマス（撃沈艦のマス）
  view.legal_actions()  今とれる合法手の一覧
が入っています。
"""
from __future__ import annotations

import random

from game import (Action, Cell, View, all_cells, neighbors8, parse_cell,  # helpers from game.py
                  NUM_SUBS,                      # NUM_SUBS = 4 in game.py
                  MISS, WAVE, HIT, SUNK)         # torpedo results: ハズレ / 波高し / 命中 / 撃沈


class Strategy:
    name = "base"

    def __init__(self, rng: random.Random | None = None):
        """rng = random number generator. Pass one with a fixed seed to get repeatable games."""
        self.rng = rng or random.Random()

    # ---- 冬休みの作業 1: 自軍の潜水艦の初期配置
    def place_fleet(self) -> list[Cell]:
        """4 隻の初期位置を返す。"""
        raise NotImplementedError

    # ---- 冬休みの作業 2・3: 自分のターンの行動（攻撃 or 移動）
    def choose_action(self, view: View) -> Action:
        """view.legal_actions() の中から 1 つ返す。"""
        raise NotImplementedError

    # ---- 結果の通知（索敵・推定の更新に使う）
    def on_my_attack_result(self, view: View, target: Cell, result: str) -> None:
        """自軍の魚雷の結果（ハズレ/波高し/命中/撃沈）を受け取る。"""

    def on_enemy_attack(self, view: View, target: Cell, result: str) -> None:
        """敵の魚雷攻撃と、それに対する自軍の応答を受け取る。"""

    def on_enemy_move(self, view: View, direction: str, distance: int) -> None:
        """敵の移動宣言（方角・マス数）を受け取る。"""


class RandomStrategy(Strategy):
    """動作確認用のダミー: 合法手からランダムに選ぶだけ（ヒューリスティクスなし）。"""
    name = "random"

    def place_fleet(self) -> list[Cell]:
        """Pick 4 different squares at random."""
        return self.rng.sample(all_cells(), NUM_SUBS)

    def choose_action(self, view: View) -> Action:
        """Pick any legal action at random (attack or move)."""
        return self.rng.choice(view.legal_actions())


# ① 初期配置: 4隻を2隻ずつに分け、同じ側の両端（角付近）に配置する。中央は避ける。
#   (from the team slide "Submarine Game Plan", slide ①)
GGWP_PLACEMENTS = {
    "左側": ["A-1", "A-2", "D-1", "E-1"],
    "右側": ["A-5", "B-5", "E-4", "E-5"],
    "上側": ["A-1", "A-2", "A-5", "B-5"],
    "下側": ["D-1", "E-1", "E-4", "E-5"],
}


class MyTeamStrategy(Strategy):
    """チーム「GGWP」の戦術（lecture/Submarine Game Plan(1).pptx をそのまま実装）

    Each rule below is labelled with the slide it comes from (①〜⑥).
    Situations the plan does not cover yet are marked "TODO（未決定）" and fall
    back to a random legal action, so the team can decide them later.

    自分のターンの判断順:
      1. 先攻の初手 → 移動（③⑤⑥: 自軍の位置を隠す）
      2. 直前の敵の攻撃への応答（④）
           命中/撃沈 → 敵の位置を推定して反撃（次のターンに別の潜水艦で陽動移動）
           波高し    → 敵の位置を推定し、攻撃可能な潜水艦で反撃
           はずれ    → 潜水艦を移動させ、自軍の位置を隠す
      3. 命中後の陽動（④: 反撃の次のターンに、被弾していない潜水艦を移動）
      4. それ以外 → TODO（未決定）
    """
    name = "myteam"

    # ---------------------------------------------------------------- ① 配置
    def place_fleet(self) -> list[Cell]:
        """① Pick one of the 4 team placements (左側/右側/上側/下側) at random,
        so the enemy can't predict which side we use."""
        self.side = self.rng.choice(list(GGWP_PLACEMENTS))
        return [parse_cell(s) for s in GGWP_PLACEMENTS[self.side]]

    # ---------------------------------------------------------------- ⑥ メタ・ヒューリスティクス
    def phase(self, view: View) -> str:
        """⑥ Game phase: "early" / "mid" / "late".
        TODO（未決定）: the plan says the mid/late criteria are still under discussion,
        so every turn is treated as "early" (hide our position) for now."""
        return "early"

    # ---------------------------------------------------------------- 行動選択
    def choose_action(self, view: View) -> Action:
        """Decide this turn's action following the team plan (order described in the class comment)."""
        actions = view.legal_actions()
        attacks = [a for a in actions if a.kind == "attack"]
        moves = [a for a in actions if a.kind == "move"]

        # 1. ③⑤⑥ 先攻なら初手は攻撃せず移動
        if view.turn == 1 and moves:
            return self.hide_move(view, moves)

        # 2. ④ 直前（1ターン前）の敵の攻撃に応答する
        last = self.enemy_attack_at(view, view.turn - 1)
        if last:
            target, reply = last
            if reply in (HIT, SUNK, WAVE):          # 命中 / 波高し → 反撃
                act = self.counterattack(view, target, attacks)
                if act:
                    return act
                # TODO（未決定）: 推定位置に届く潜水艦がいない場合 → 今は移動して隠れる
                return self.hide_move(view, moves) if moves else self.rng.choice(actions)
            if moves:                                # はずれ → 移動して位置を隠す
                return self.hide_move(view, moves)

        # 3. ④ 命中された後の陽動: 反撃した次のターンに「別の」潜水艦を移動
        hit_sub = self.feint_pending(view)
        if hit_sub is not None:
            others = [m for m in moves if m.sub_id != hit_sub]
            if others:
                return self.hide_move(view, others)

        # 4. TODO（未決定）: 敵が移動した直後など、計画に書かれていない場面
        return self.rng.choice(actions)

    # ---------------------------------------------------------------- ② 索敵（敵の位置の推定）
    def estimate_enemy(self, view: View, enemy_target: Cell) -> tuple[set[Cell], set[Cell]]:
        """② Estimate where the enemy sub that just fired at `enemy_target` is.

        * The enemy can only fire at the 8 squares around its own sub, so the
          firing sub is in one of the 8 squares around `enemy_target`.
        * Our own torpedo results since the enemy last moved (slide ②):
            はずれ → no enemy on that square or its 8 neighbours (remove them)
            命中   → an enemy is on that square (confirmed)
        Returns (candidate squares, confirmed squares).
        """
        since = max((t for t, _, _ in view.intel.enemy_moves), default=0)
        recent = [(sq, res) for t, sq, res in view.intel.my_attacks if t > since]

        cands = set(neighbors8(enemy_target)) - view.blocked
        narrowed = set(cands)
        for sq, res in recent:
            if res == MISS:
                narrowed -= {sq, *neighbors8(sq)}
        if narrowed:              # if old evidence rules out everything, ignore it
            cands = narrowed
        confirmed = {sq for sq, res in recent if res == HIT}
        return cands, confirmed

    def counterattack(self, view: View, enemy_target: Cell, attacks: list[Action]) -> Action | None:
        """④ 反撃: fire at an estimated enemy square that one of our subs can reach
        (攻撃する潜水艦と攻撃地点は、敵の推定位置と自軍の攻撃範囲をもとに決定).
        Confirmed squares (命中) are preferred. Returns None if no sub can reach."""
        cands, confirmed = self.estimate_enemy(view, enemy_target)
        reachable = [a for a in attacks if a.target in cands]
        best = [a for a in reachable if a.target in confirmed]
        # TODO（未決定）: 候補が複数あるとき、どのマス・どの潜水艦を選ぶか（今はランダム）
        if best:
            return self.rng.choice(best)
        return self.rng.choice(reachable) if reachable else None

    # ---------------------------------------------------------------- ⑤ 移動（隠蔽と陽動）
    def hide_move(self, view: View, moves: list[Action]) -> Action:
        """⑤ Move to hide our position / as a feint. Only the direction and number of
        squares are announced, never which sub moved.
        TODO（未決定）: which sub, which direction and how many squares (今はランダム)."""
        return self.rng.choice(moves)

    # ---------------------------------------------------------------- 履歴の確認用
    def enemy_attack_at(self, view: View, turn: int) -> tuple[Cell, str] | None:
        """The enemy's torpedo on `turn` as (target, our reply), or None if they didn't attack then."""
        for t, sq, res in view.intel.enemy_attacks:
            if t == turn:
                return sq, res
        return None

    def feint_pending(self, view: View) -> int | None:
        """④ If we were hit 3 turns ago and counterattacked on our last turn, return the
        number of the sub that was hit (so a DIFFERENT sub makes the feint move).
        Returns -1 if the hit sub has since sunk (any sub may move), None if no feint is due."""
        hit = self.enemy_attack_at(view, view.turn - 3)
        countered = any(t == view.turn - 2 for t, _, _ in view.intel.my_attacks)
        if not hit or hit[1] not in (HIT, SUNK) or not countered:
            return None
        sub = view.my_fleet.alive_at(hit[0])
        return sub.id if sub else -1


class MyV2Strategy(MyTeamStrategy):
    """Version 2 of the team strategy (チーム戦略 第2版).

    Inherits MyTeamStrategy, so anything you don't override here behaves exactly
    like "myteam". Override only the parts you want to try differently, then
    compare the two with:  python main.py sim 1000 v2 myteam
    Select it in a match by typing "v2" at the strategy prompt.
    """
    name = "v2"

    def __init__(self, rng: random.Random | None = None):
        """Set up this strategy's own memory. Called once at the start of every game."""
        super().__init__(rng)
        self.memory: dict = {}   # TODO: store anything you want to remember between turns

    def place_fleet(self) -> list[Cell]:
        """Return 4 different starting squares as (row, col). TODO: v2 placement rule."""
        return super().place_fleet()          # for now: same as myteam

    def choose_action(self, view: View) -> Action:
        """Return one action from view.legal_actions(). TODO: v2 action rule."""
        actions = view.legal_actions()
        attacks = [a for a in actions if a.kind == "attack"]   # a.sub_id, a.target
        moves = [a for a in actions if a.kind == "move"]       # a.sub_id, a.direction, a.distance
        return super().choose_action(view)    # for now: same as myteam

    def on_my_attack_result(self, view: View, target: Cell, result: str) -> None:
        """Called after the enemy replies to our torpedo. result is MISS / WAVE / HIT / SUNK."""
        # TODO: update self.memory

    def on_enemy_attack(self, view: View, target: Cell, result: str) -> None:
        """Called after the enemy fires at `target`; result is the reply we gave."""
        # TODO: update self.memory

    def on_enemy_move(self, view: View, direction: str, distance: int) -> None:
        """Called after the enemy announces a move, e.g. 東 2 -> direction "E", distance 2."""
        # TODO: update self.memory
