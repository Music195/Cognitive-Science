from __future__ import annotations

import random
import sys
import time

from game import (
    DIR_JA, HIT, MISS, NUM_SUBS, RESULT_JA, ROWS, SIZE, SUNK, WAVE,
    Action, Fleet, Intel, View, cell_str, is_legal, parse_cell, parse_dir,
    parse_result, validate_placement,
)
from strategy import MyTeamStrategy, MyV2Strategy, RandomStrategy

STRATEGIES = {"myteam": MyTeamStrategy, "v2": MyV2Strategy, "random": RandomStrategy}
TIME_LIMIT_SEC = 20 * 60

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")


def render_boards(fleet: Fleet, intel: Intel) -> str:
    marks = {}
    for _, t, res in intel.my_attacks:
        marks[t] = {MISS: " o ", WAVE: " ~ ", HIT: " H ", SUNK: " X "}[res]
    for t in intel.enemy_sunk:
        marks[t] = " X "
    attackable = fleet.attackable_cells()

    head = "     " + "".join(f" {c+1} " for c in range(SIZE))
    lines = ["  左: 自軍（[数字]=HP, x=撃沈）   右: 敵海域（o=ハズレ ~=波高し H=命中 X=撃沈 &=攻撃可）",
             head + "        " + head]
    for r in range(SIZE):
        left = ""
        for c in range(SIZE):
            sub = next((s for s in fleet.subs if s.pos == (r, c)), None)
            if sub is None:
                left += " . "
            elif sub.alive:
                left += f"[{sub.hp}]"
            else:
                left += " x "
        right = ""
        for c in range(SIZE):
            right += marks.get((r, c), " & " if (r, c) in attackable else " . ")
        lines.append(f"  {ROWS[r]}  {left}          {ROWS[r]}  {right}")

    lines.append(f"\n  自軍 {len(fleet.alive_subs())}隻  HP {fleet.total_hp()}"
                 f"        敵 {intel.enemy_alive}隻  HP {intel.enemy_hp}（推定）\n")
    return "\n".join(lines)


def sub_label(fleet: Fleet, sub_id: int) -> str:
    return f"潜水艦{sub_id}（{cell_str(fleet.get(sub_id).pos)}）"


def ask(prompt: str) -> str:
    try:
        s = input(prompt)
    except EOFError:
        raise SystemExit
    if s.strip().lower() in ("q", "quit", "exit"):
        raise SystemExit("終了しました。")
    return s.strip()


def ask_result() -> str:
    while True:
        r = parse_result(ask("  相手の応答は？\n  [m]ハズレ  [w]波高し  [h]命中  [s]命中撃沈 > "))
        if r:
            return r
        print("  ※ m / w / h / s で入力してください")


def parse_enemy_action(s: str) -> tuple | None:
    parts = s.replace("　", " ").split()
    if not parts:
        return None
    if parts[0].lower() in ("a", "攻撃", "attack"):
        parts = parts[1:]
    elif parts[0].lower() in ("m", "移動", "move"):
        parts = parts[1:]
    if len(parts) == 1 and (c := parse_cell(parts[0])):
        return ("attack", c)
    if len(parts) == 2 and (d := parse_dir(parts[0])) and parts[1] in ("1", "2", "１", "２"):
        return ("move", d, int(parts[1].translate(str.maketrans("１２", "12"))))
    return None


def ask_manual_action(fleet: Fleet, blocked: set) -> Action:
    print("  手動入力: 攻撃 = 'a 潜水艦番号 座標'（例 a 2 C-3） / 移動 = 'm 潜水艦番号 方角 マス数'（例 m 1 東 2）")
    for s in fleet.alive_subs():
        print(f"    潜水艦{s.id}: {cell_str(s.pos)} HP{s.hp}")
    while True:
        p = ask("  > ").replace("　", " ").split()
        act = None
        try:
            if len(p) == 3 and p[0].lower() == "a" and (c := parse_cell(p[2])):
                act = Action("attack", int(p[1]), target=c)
            elif len(p) == 4 and p[0].lower() == "m" and (d := parse_dir(p[2])):
                act = Action("move", int(p[1]), direction=d, distance=int(p[3]))
        except ValueError:
            act = None
        if act and is_legal(act, fleet, blocked):
            return act
        print("  ※ ルール上できない行動、または入力形式の誤りです")


def ask_placement() -> list:
    while True:
        s = ask(f"  {NUM_SUBS} 隻の位置を入力（例: A-1 B-3 D-2 E-5） > ")
        cells = [parse_cell(x) for x in s.replace(",", " ").split()]
        try:
            if None in cells:
                raise ValueError("座標の形式が正しくありません")
            validate_placement(cells)
            return cells
        except ValueError as e:
            print(f"  ※ {e}")


def choose_strategy() -> type:
    names = list(STRATEGIES)
    s = ask(f"戦略を選択 {names}（Enter={names[0]}） > ") or names[0]
    return STRATEGIES.get(s, STRATEGIES[names[0]])


def play() -> None:
    print("\n=== 潜水艦撃沈ゲーム 対戦モード ===\nいつでも q で終了")
    strat = choose_strategy()()

    while True:
        positions = strat.place_fleet()
        fleet = Fleet(positions)
        print("\nプログラムが決めた配置")
        print(render_boards(fleet, Intel()))
        c = ask("この配置でよいですか？\n[Enter]OK  [r]再配置  [m]手動で入力 > ").lower()
        if c == "":
            break
        if c == "m":
            fleet = Fleet(ask_placement())
            break

    intel = Intel()
    first = ask("自軍は先攻ですか？  [y]先攻  [n]後攻 > ").lower().startswith("y")
    start = time.time()
    warned = False
    turn = 1
    my_turn = first

    while True:
        elapsed = time.time() - start
        mm, ss = divmod(int(elapsed), 60)
        if elapsed >= TIME_LIMIT_SEC and not warned:
            warned = True
            print(f"\n⏰ 制限時間 20 分を過ぎました。 自軍HP {fleet.total_hp()} / 敵HP（推定）{intel.enemy_hp}")
            if ask("ここで終了しますか？ [y/N] > ").lower().startswith("y"):
                return judge_by_hp(fleet, intel)

        print(f"\n────────── ターン {turn}（{'自軍' if my_turn else '敵軍'}）  経過 {mm:02d}:{ss:02d}")
        print(render_boards(fleet, intel))
        view = View(turn, fleet.copy(), intel)

        if my_turn:
            action = strat.choose_action(view)
            if not is_legal(action, fleet, view.blocked):
                print("  ⚠ 戦略が不正な手を返しました。手動で入力してください。")
                action = ask_manual_action(fleet, view.blocked)
            else:
                print(f"\n  ▶ 提案: {sub_label(fleet, action.sub_id)} → 相手に伝える： {action.announce()}")
                if ask("  [Enter]採用  [o]変更 > ").lower() == "o":
                    action = ask_manual_action(fleet, view.blocked)
                    print(f"  ▶ 相手に伝える： {action.announce()}")

            if action.kind == "attack":
                result = ask_result()
                intel.record_my_attack(turn, action.target, result)
                strat.on_my_attack_result(View(turn, fleet.copy(), intel), action.target, result)
                print(f"  結果: {cell_str(action.target)} は {RESULT_JA[result]}")
                if intel.enemy_alive == 0:
                    print(render_boards(fleet, intel))
                    print("\n🎉 敵の潜水艦をすべて撃沈しました！ 自軍の勝利！")
                    return
            else:
                fleet.apply_move(action, view.blocked)
                print(f"  {sub_label(fleet, action.sub_id)} に移動しました")
        else:
            while True:
                ea = parse_enemy_action(ask("  敵の宣言を入力（攻撃: C-3, 移動: 東 2） > "))
                if ea:
                    break
                print("  ※ 例: 'C-3' または 'a C-3'（攻撃）,'東 2' または 'm E 2'（移動）")
            if ea[0] == "attack":
                target = ea[1]
                result = fleet.receive_attack(target)
                intel.record_enemy_attack(turn, target, result)
                print(f"\n  ◀ 相手に応答: 『{RESULT_JA[result]}』")
                strat.on_enemy_attack(View(turn, fleet.copy(), intel), target, result)
                if fleet.defeated():
                    print(render_boards(fleet, intel))
                    print("\n💥 自軍の潜水艦がすべて撃沈されました。ゲームオーバー（敗戦）")
                    return
            else:
                _, d, n = ea
                intel.record_enemy_move(turn, d, n)
                print(f"  敵が {DIR_JA[d]} に {n} マス移動")
                strat.on_enemy_move(View(turn, fleet.copy(), intel), d, n)

        my_turn = not my_turn
        turn += 1


def judge_by_hp(fleet: Fleet, intel: Intel) -> None:
    mine, theirs = fleet.total_hp(), intel.enemy_hp
    print(f"\n判定: 自軍HP {mine} 対 敵HP（推定）{theirs} → ", end="")
    print("自軍の勝利" if mine > theirs else "敵軍の勝利" if mine < theirs else "引き分け（相手のHP申告で確認）")


def simulate_game(cls_a: type, cls_b: type, rng: random.Random, max_turns: int = 400) -> str:
    strats = [cls_a(random.Random(rng.random())), cls_b(random.Random(rng.random()))]
    fleets = [Fleet(s.place_fleet()) for s in strats]
    intels = [Intel(), Intel()]
    for turn in range(1, max_turns + 1):
        me, op = (turn - 1) % 2, turn % 2
        view = View(turn, fleets[me].copy(), intels[me])
        act = strats[me].choose_action(view)
        if not is_legal(act, fleets[me], view.blocked):
            raise RuntimeError(f"{strats[me].name} が不正な手を返しました：{act}")
        if act.kind == "attack":
            res = fleets[op].receive_attack(act.target)
            intels[me].record_my_attack(turn, act.target, res)
            intels[op].record_enemy_attack(turn, act.target, res)
            strats[me].on_my_attack_result(View(turn, fleets[me].copy(), intels[me]), act.target, res)
            strats[op].on_enemy_attack(View(turn, fleets[op].copy(), intels[op]), act.target, res)
            if fleets[op].defeated():
                return "AB"[me]
        else:
            fleets[me].apply_move(act, view.blocked)
            intels[op].record_enemy_move(turn, act.direction, act.distance)
            strats[op].on_enemy_move(View(turn, fleets[op].copy(), intels[op]), act.direction, act.distance)
    a, b = fleets[0].total_hp(), fleets[1].total_hp()
    return "A" if a > b else "B" if b > a else "draw"


def simulate(n: int = 100, a: str = "myteam", b: str = "random", seed: int | None = None) -> None:
    rng = random.Random(seed)
    tally = {"A": 0, "B": 0, "draw": 0}
    for i in range(n):
        if i % 2 == 0:
            tally[simulate_game(STRATEGIES[a], STRATEGIES[b], rng)] += 1
        else:
            r = simulate_game(STRATEGIES[b], STRATEGIES[a], rng)
            tally[{"A": "B", "B": "A", "draw": "draw"}[r]] += 1
    print(f"\n自己対戦 {n} 試合: {a} {tally['A']}勝 / {b} {tally['B']}勝 / 引き分け {tally['draw']}")


def main() -> None:
    args = sys.argv[1:]
    if args and args[0] == "play":
        return play()
    if args and args[0] == "sim":
        n = int(args[1]) if len(args) > 1 else 100
        a = args[2] if len(args) > 2 else "myteam"
        b = args[3] if len(args) > 3 else "random"
        return simulate(n, a, b)
    print("=== 潜水艦撃沈ゲーム ===\n 1. 対戦（相手チームと）\n 2. 自己対戦シミュレーション")
    c = ask("番号 > ")
    if c == "2":
        n = ask("試合数（Enter=100） > ")
        simulate(int(n) if n.isdigit() else 100)
    else:
        play()


if __name__ == "__main__":
    try:
        main()
    except (SystemExit, KeyboardInterrupt) as e:
        if isinstance(e, SystemExit) and e.code not in (None, 0):
            print(e.code)
