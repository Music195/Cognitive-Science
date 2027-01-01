# Submarine Sinking Game

We built this game for our Cognitive Science class. During a match, the program tracks your fleet, suggests a move or attack, and tells you how to respond when the other team fires. You can also run simulations to compare strategies.

## Getting started

You need Python 3.10 or later. The game uses only the Python standard library.

Open a terminal in the folder that contains `main.py` and run the following command to start a match.

```powershell
python main.py play
```

Run `python main.py` to open the main menu. You can type `q` at any prompt to quit.

## Setting up your fleet

1. Press **Enter** to use our team’s strategy (`myteam`). You can also choose `v2` to try the experimental version or `random` to play with random legal actions.
2. Check the starting positions. Press **Enter** to keep them, `r` to try another layout, or `m` to enter four different squares yourself. For example, type `A-1 B-3 D-2 E-5`.
3. Type `y` if your team goes first or `n` if the other team goes first.

Each team starts with four submarines on a 5 × 5 board. Each submarine has 3 HP. Rows run from A at the top to E at the bottom. Columns run from 1 on the left to 5 on the right.

## Playing a turn

On your turn, choose one submarine to move or attack. Press **Enter** to accept the suggestion or type `o` to choose your own action.

| Action | Example | What it does |
| --- | --- | --- |
| Attack | `a 2 C-3` | Submarine 2 fires at C-3. |
| Move | `m 1 E 2` | Submarine 1 moves two squares east. |

You can fire at any adjacent square, including diagonals, unless one of your submarines occupies it. You can move one or two squares north, south, east, or west. You can pass a friendly submarine but can’t stop on its square. Wrecks on either side block movement.

**Keep your submarine’s identity and position private.** When you attack, announce only the target square. When you move, announce only the direction and distance.

After you fire, enter the other team’s reply.

| Key | Reply | Meaning |
| --- | --- | --- |
| `m` | ハズレ | No submarine is on or next to the target. |
| `w` | 波高し | A submarine is next to the target and takes no damage. |
| `h` | 命中 | A submarine loses 1 HP. |
| `s` | 命中！撃沈！ | A submarine loses its last HP and sinks. |

On the other team’s turn, enter their announcement. Type `C-3` for an attack on C-3 or `東 2` for a move two squares east. If they fire, the program updates your fleet and displays the reply to give them.

## Reading the boards

The left board shows your fleet. A number in brackets shows a submarine’s remaining HP. An `x` marks a wreck and a dot marks an empty square.

The right board shows where you can fire and the results of earlier shots. The other team can move, so an earlier hit may no longer tell you where a submarine is.

| Mark | Meaning |
| --- | --- |
| `&` | Within firing range |
| `o` | Miss |
| `~` | Nearby submarine |
| `H` | Hit |
| `X` | Sunk |

The first team to sink all four opposing submarines wins. After 20 minutes, you can end the match and compare your remaining HP with the other team’s estimated HP.

## Changing our strategy

To change the starting positions for future games, open `strategy.py` and edit `GGWP_PLACEMENTS`. The program picks one layout at random for each game. To start in the four corners every time, use a single layout.

```python
GGWP_PLACEMENTS = {
    "Corners": ["A-1", "A-5", "E-1", "E-5"],
}
```

We open with a move when we go first. Whenever the other team moves, we also move if a legal move is available. If both teams follow this rule, they can keep moving until the time or turn limit. After a hit or a near miss, we try to locate the submarine that fired and return fire. If no target is within range, we move. After taking a hit and firing back, we move a different submarine as a decoy if the opponent moves and another submarine can move. A new attack takes priority.

The main decisions are in `MyTeamStrategy`.

| Method | What it controls |
| --- | --- |
| `place_fleet()` | Which layout to use |
| `choose_action()` | Whether to move or attack |
| `estimate_enemy()` | Which squares might hold the submarine that fired |
| `counterattack()` | Which target to fire at, giving priority to confirmed hits |
| `hide_move()` | Which legal move to make |
| `feint_pending()` | When to move another submarine as a decoy |

To try a change without altering the original strategy, override the relevant method in `MyV2Strategy`. Both versions use the rules in `game.py`. The match and simulation code is in `main.py`.

## Comparing strategies

Run 1,000 games against a random opponent with this command.

```powershell
python main.py sim 1000 myteam random
```

To compare your changes with the original strategy, run the following command.

```powershell
python main.py sim 1000 v2 myteam
```

The teams take turns going first. If both teams still have submarines after 400 turns, the team with more HP wins. Equal HP means a draw. The program prints the total wins for each team and the number of draws.
