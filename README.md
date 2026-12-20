# 潜水艦撃沈ゲーム (Submarine Sinking Game)

A console program for the 認知科学 class's submarine game. It knows all the rules, places your fleet, suggests an action each turn, and gives you the correct reply to every enemy torpedo. You can also run thousands of games between strategies to test your team's heuristics.

> **Course rule:** using generative AI to design the **heuristics or the algorithm** is strictly prohibited (lecture slide 9).
> The included strategy only picks random legal moves. Your team writes its own strategy in `strategy.py`.

---

## 1. Requirements

- Python 3.10 or newer (no extra packages)
- Check the version with:

```powershell
python --version
```

## 2. Files

| File | What it is |
|---|---|
| `main.py` | **The file you run.** Match mode and self-play simulation. |
| `game.py` | The rules: board, coordinates, attacks, moves, replies, legal actions. |
| `strategy.py` | The "brain": fleet placement and action choice. **Your team edits this.** |
| `README.md` | This guide. |

## 3. Quick start

Open a terminal in the `submarine_game` folder:

```powershell
cd "G:\My Drive\GoodNotes\Calendar Event\認知科学\submarine_game"
```

Then run one of the following.

Show the menu:
```powershell
python main.py
```

Start a match against another team:
```powershell
python main.py play
```

Run 200 self-play games, `myteam` vs `random`:
```powershell
python main.py sim 200 myteam random
```

Type **`q`** at any prompt to quit.

---

## 4. Playing a match (`python main.py play`)

### Step 1: choose a strategy
Press Enter to use `myteam`, or type `random`.

### Step 2: placement
The program shows where it placed your 4 submarines (each HP 3).

- **Enter**: accept
- **`r`**: let the strategy place them again
- **`m`**: type them yourself, e.g. `A-1 B-3 D-2 E-5`

### Step 3: first or second
Decide by janken, then type **`y`** (we go first) or **`n`** (we go second).

### Step 4: turns
Each turn shows both boards, the turn number, and the elapsed time.

**On your turn**
1. The program suggests an action and the sentence to say, for example:
   ```
   ▶ 提案: 潜水艦3（D-3） → 相手に 『C-4に魚雷発射！』 と伝える
   ```
   Which sub acted is shown only to you. You never tell the enemy.
2. Press **Enter** to accept, or **`o`** to enter your own action (see §5).
3. Say the sentence to the other team.
4. If you attacked, type their reply:

   | Key | Reply |
   |---|---|
   | `m` | ハズレ！ (miss) |
   | `w` | 波高し！ (a sub is in one of the 8 squares around) |
   | `h` | 命中！ (hit) |
   | `s` | 命中！撃沈！ (hit and sunk) |

**On the enemy's turn**
1. Type what they announced:
   - attack: `C-3` (or `a C-3`)
   - move: `東 2` (or `m E 2`)
2. If they attacked, the program updates your HP and shows the reply to say:
   ```
   ◀ 相手に 『波高し！』 と応答する
   ```

### Step 5: end of game
- All enemy subs sunk: you win.
- All your subs sunk: game over.
- After **20 minutes** the program offers to stop and judge by remaining total HP (yours vs. the enemy's estimated HP).

---

## 5. Input formats

| What | Examples (all accepted) |
|---|---|
| Square | `C-3`, `C3`, `c3`, `Ｃ－３` |
| Direction | `北` `南` `東` `西`, or `N` `S` `E` `W` |
| Reply | `m` `w` `h` `s`, or `ハズレ` `波高し` `命中` `撃沈` |
| Enemy attack | `C-3`, `a C-3`, `攻撃 C-3` |
| Enemy move | `東 2`, `m E 2`, `移動 東 2` |
| Manual attack (override) | `a <sub number> <square>`, e.g. `a 2 C-3` |
| Manual move (override) | `m <sub number> <direction> <1 or 2>`, e.g. `m 1 東 2` |

The program refuses any manual action the rules don't allow and asks again.

## 6. Reading the boards

```
      1  2  3  4  5                 1  2  3  4  5
  A  [3] .  .  .  .           A   .  ･  .  .  .
  B   .  .  .  .  .           B   ･  ･  ･  .  .
  C   . [3] .  .  .           C   ･  .  ･  ~  .
  D   .  . [2] .  .           D   ･  ･  .  ･  ･
  E   .  .  .  .  x           E   .  H  ･  ･  .
```

- Rows **A–E** run north to south. Columns **1–5** run west to east.
- **Left board: your fleet**
  - `[3]` your sub and its HP
  - `x` your sunk sub
  - `.` empty
- **Right board: enemy sea** (your past shots)
  - `o` ハズレ
  - `~` 波高し
  - `H` 命中
  - `X` 撃沈
  - `･` squares you can fire at this turn
  - Enemy subs move, so old marks may be out of date.

---

## 7. Self-play simulation

```powershell
python main.py sim <games> <strategy A> <strategy B>
```

Example:
```powershell
python main.py sim 1000 myteam random
```

The program plays the games automatically, swapping who goes first each game, and prints the wins for each side. If a game passes 400 turns, it is decided by remaining HP. If a strategy ever returns an illegal action, the simulation stops with an error, which helps you find bugs in your strategy.

---

## 8. Writing your team's strategy

Edit `MyTeamStrategy` in `strategy.py`. You need to replace two methods:

```python
def place_fleet(self) -> list[Cell]:
    # return 4 different squares, e.g. [(0, 0), (1, 3), (3, 1), (4, 4)]

def choose_action(self, view: View) -> Action:
    # return one of view.legal_actions()
```

Squares are `(row, col)` starting at 0: `A-1 = (0, 0)`, `C-3 = (2, 2)`, `E-5 = (4, 4)`.

Three optional methods are called after events. Use them to update your guesses about where the enemy is:

| Method | Called when |
|---|---|
| `on_my_attack_result(view, target, result)` | the enemy replied to your torpedo |
| `on_enemy_attack(view, target, result)` | the enemy fired at you (`result` is your reply) |
| `on_enemy_move(view, direction, distance)` | the enemy announced a move |

**What `view` gives you**

| Field | Meaning |
|---|---|
| `view.turn` | current turn number |
| `view.my_fleet` | copy of your fleet: `.alive_subs()`, `.get(id)`, `.legal_attacks()`, … |
| `view.intel.my_attacks` | list of `(turn, square, result)` for your shots |
| `view.intel.enemy_attacks` | list of `(turn, square, result)` for enemy shots |
| `view.intel.enemy_moves` | list of `(turn, direction, distance)` |
| `view.intel.enemy_sunk` | squares of sunk enemy subs |
| `view.intel.enemy_alive` / `enemy_hp` | enemy subs left / estimated total HP |
| `view.blocked` | squares no sub may move onto or through |
| `view.legal_actions()` | every action allowed right now |

**Building actions**

```python
Action("attack", sub_id, target=(2, 2))              # fire at C-3
Action("move", sub_id, direction="E", distance=2)    # move east 2
```

`result` values are `MISS`, `WAVE`, `HIT` and `SUNK` (import them from `game`).

**Adding another strategy:** create a new class that inherits `Strategy`, then add it to `STRATEGIES` in `main.py`:

```python
STRATEGIES = {"myteam": MyTeamStrategy, "random": RandomStrategy, "v2": MyV2Strategy}
```

Then compare versions with `python main.py sim 1000 v2 myteam`.

---

## 9. Rules as implemented

- 5×5 board, 4 submarines with HP 3 each, one per square.
- Each turn, **one** sub either attacks or moves.
- **Attack:** any of the 8 squares around the firing sub, but not a square holding one of your own subs.
- **Move:** 1 or 2 squares north, south, east or west. A sub can't end on one of your own subs, and can't enter or pass through a sunk sub's square (yours or the enemy's).
- **Replies:** sub on the square gives 命中 (HP −1, 撃沈 at HP 0). Sub in the 8 squares around gives 波高し (no damage). Otherwise ハズレ.
- **Interpretations** (the spreadsheet doesn't say; change in `game.py` if your class rules differ):
  - A sub may pass over a square holding a living friendly sub. It just can't stop there.
  - A torpedo on a square holding a sunk sub counts as ハズレ (or 波高し if a living sub is next to it).
