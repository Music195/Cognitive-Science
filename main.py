"""潜水艦撃沈ゲーム — 対戦用コンソール / 自己対戦シミュレータ (Match console / simulator)

== What this file does  ==
This is the file you run. It connects the rules (game.py) and the strategy
(strategy.py) to the keyboard and screen.

  render_boards()   Draws two boards side by side: left = your fleet with HP,
                    right = the enemy sea with your past shot results
                    (o miss, ~ 波高し, H hit, X sunk, ･ squares you can attack now).
  ask...() helpers  Read and check what you type (replies, enemy announcements,
                    manual actions, manual placement). Typing q quits anytime.
  play()            Match mode against another team:
                      1. the strategy places your fleet (you can redo or enter it yourself)
                      2. choose first/second (decided by janken)
                      3. YOUR turn: the program suggests an action and the exact
                         sentence to say; press Enter to accept or o to change it,
                         then type the enemy's reply (m/w/h/s) if you attacked
                      4. ENEMY turn: type what they said ("C-3" attack / "東 2" move);
                         the program tells you what to reply
                      5. repeats until one side is all sunk; after 20 minutes it
                         offers to end and judge by total HP (judge_by_hp())
  simulate_game()   Plays one full game between two strategies with no human,
                    acting as referee (used to test strategies).
  simulate()        Plays many games, swapping who goes first, and prints wins.
  main()            Reads the command line ("play" / "sim N A B") or shows a menu.
  STRATEGIES        The list of strategies you can choose by name.

使い方:
    python main.py            メニューを表示
    python main.py play       相手チームとの対戦（相手の宣言を入力する）
    python main.py sim 100    戦略同士の自己対戦を 100 回行い勝率を表示
"""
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

STRATEGIES = {"myteam": MyTeamStrategy, "v2": MyV2Strategy, "random": RandomStrategy} # to select the strategy
TIME_LIMIT_SEC = 20 * 60  # use to the time limit for a match

if hasattr(sys.stdout, "reconfigure"): # Check whether  sys.stdout has reconfigure method
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")


# ================================================================ 表示
def render_boards(fleet: Fleet, intel: Intel) -> str:
    """左: 自軍（HP）  右: 敵海域（自軍の攻撃結果の記録）"""
    marks = {}      # Store the symbol to show at each board cell.
    for _, t, res in intel.my_attacks:          # 新しい結果で上書き(t = target, res = result)
        marks[t] = {MISS: " o ", WAVE: " ~ ", HIT: " H ", SUNK: " X "}[res] # Choose the symbol based on the result of the attack
    for t in intel.enemy_sunk:
        marks[t] = " X "
    attackable = fleet.attackable_cells()

    head = "     " + "".join(f" {c+1} " for c in range(SIZE)) # Create the header row with column numbers
    lines = ["  左: 自軍（[数字]=HP, x=撃沈）   右: 敵海域（o=ハズレ ~=波高し H=命中 X=撃沈 ･=攻撃可）",
             head + "        " + head] # Add the header row for both boards
    for r in range(SIZE):
        left = ""
        for c in range(SIZE):
            # fleet.subs is a list of Sub objects with an id, position, and HP.
            # Find the one at this cell, or None if no submarine is there.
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
    
    lines.append(f"\n  自軍 残り{len(fleet.alive_subs())}隻 HP計{fleet.total_hp()}"
                 f"        敵 残り{intel.enemy_alive}隻 HP計{intel.enemy_hp}（推定）\n")
    return "\n".join(lines)


def sub_label(fleet: Fleet, sub_id: int) -> str:
    """Text like "潜水艦2（C-3）" for showing which of our subs acts (never said to the enemy)."""
    return f"潜水艦{sub_id}（{cell_str(fleet.get(sub_id).pos)}）"


# ================================================================ 入力ヘルパー
def ask(prompt: str) -> str:
    """Read one line from the keyboard. Typing q / quit / exit ends the program."""
    try:
        s = input(prompt)
    except EOFError:
        raise SystemExit
    if s.strip().lower() in ("q", "quit", "exit"):
        raise SystemExit("終了しました。")
    return s.strip()


def ask_result() -> str:
    """Ask what the enemy replied to our torpedo, until a valid answer (m/w/h/s) is typed."""
    while True:
        r = parse_result(ask("  相手の応答は？ [m]ハズレ [w]波高し [h]命中 [s]命中撃沈 > "))
        if r:
            return r
        print("  ※ m / w / h / s で入力してください")


def parse_enemy_action(s: str) -> tuple | None:
    """'a C-3' / '攻撃 C3' / 'C3' → ('attack', cell)   'm 東 2' / '東 2' → ('move', dir, n)"""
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
    """Let the user type an action by hand (overriding the suggestion). Repeats until it is legal."""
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
    """Let the user type the 4 starting squares by hand. Repeats until valid."""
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
    """Ask which strategy to use (from STRATEGIES). Enter picks the first one."""
    names = list(STRATEGIES)
    s = ask(f"戦略を選択 {names}（Enter={names[0]}） > ") or names[0] # ask to choose strategy and default to the first one if Enter is pressed
    return STRATEGIES.get(s, STRATEGIES[names[0]]) # return the chosen strategy class, default to the first one if not found


# ================================================================ 対戦モード
def play() -> None:
    """Match mode against another team. Steps:
      1. place the fleet (strategy's choice, redo, or typed by hand)
      2. ask whether we go first
      3. loop: on our turn suggest an action and record the reply;
         on the enemy turn read their announcement and give our reply
      4. stop when one side is all sunk; after 20 min offer a judgement by HP"""
    print("\n=== 潜水艦撃沈ゲーム 対戦モード ===  （いつでも q で終了）")
    strat = choose_strategy()()

    # --- 配置
    while True:
        positions = strat.place_fleet()
        fleet = Fleet(positions)
        print("\nプログラムが決めた配置:")
        print(render_boards(fleet, Intel()))
        c = ask("この配置でよいですか？ [Enter]OK [r]再配置 [m]手動で入力 > ").lower()
        if c == "":
            break
        if c == "m":
            fleet = Fleet(ask_placement())
            break

    intel = Intel()
    first = ask("自軍は先攻ですか？ [y]先攻 [n]後攻 > ").lower().startswith("y")
    start = time.time()
    warned = False
    turn = 1
    my_turn = first

    while True:
        elapsed = time.time() - start # Calculate passed time in seconds
        mm, ss = divmod(int(elapsed), 60) # divmod returns quotient and remainder, so mm is minutes and ss is seconds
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
                print(f"\n  ▶ 提案: {sub_label(fleet, action.sub_id)} → 相手に {action.announce()} と伝える")
                if ask("  [Enter]採用 [o]変更 > ").lower() == "o":
                    action = ask_manual_action(fleet, view.blocked)
                    print(f"  ▶ 相手に {action.announce()} と伝える")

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
                ea = parse_enemy_action(ask("  敵の宣言を入力（攻撃: 'C-3' / 移動: '東 2'） > "))
                if ea:
                    break
                print("  ※ 例: 'C-3' または 'a C-3'（攻撃）、'東 2' または 'm E 2'（移動）")
            if ea[0] == "attack":
                target = ea[1]
                result = fleet.receive_attack(target)
                intel.record_enemy_attack(turn, target, result)
                print(f"\n  ◀ 相手に 『{RESULT_JA[result]}』 と応答する")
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
    """Time-limit judgement: the side with more total HP left wins."""
    mine, theirs = fleet.total_hp(), intel.enemy_hp
    print(f"\n判定: 自軍HP {mine} 対 敵HP（推定）{theirs} → ", end="")
    print("自軍の勝利" if mine > theirs else "敵軍の勝利" if mine < theirs else "引き分け（相手のHP申告で確認）")


# ================================================================ 自己対戦シミュレーション
def simulate_game(cls_a: type, cls_b: type, rng: random.Random, max_turns: int = 400) -> str:
    """1 試合を行い 'A' / 'B' / 'draw' を返す。A が先攻。"""
    strats = [cls_a(random.Random(rng.random())), cls_b(random.Random(rng.random()))]
    fleets = [Fleet(s.place_fleet()) for s in strats]
    intels = [Intel(), Intel()]
    for turn in range(1, max_turns + 1):
        me, op = (turn - 1) % 2, turn % 2
        view = View(turn, fleets[me].copy(), intels[me])
        act = strats[me].choose_action(view)
        if not is_legal(act, fleets[me], view.blocked):
            raise RuntimeError(f"{strats[me].name} が不正な手を返しました: {act}")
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
    """Play n games between strategies a and b, alternating who goes first, and print the wins."""
    rng = random.Random(seed)
    tally = {"A": 0, "B": 0, "draw": 0}
    for i in range(n):
        # 先攻・後攻を入れ替えながら対戦
        if i % 2 == 0:
            tally[simulate_game(STRATEGIES[a], STRATEGIES[b], rng)] += 1
        else:
            r = simulate_game(STRATEGIES[b], STRATEGIES[a], rng)
            tally[{"A": "B", "B": "A", "draw": "draw"}[r]] += 1
    print(f"\n自己対戦 {n} 試合: {a} {tally['A']}勝 / {b} {tally['B']}勝 / 引き分け {tally['draw']}")


# ================================================================
def main() -> None:
    """Entry point: "play" -> match, "sim N A B" -> simulation, nothing -> menu."""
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
