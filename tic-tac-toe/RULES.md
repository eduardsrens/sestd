# 5-rindu Tic-Tac-Toe — noteikumi un specifikācija

## 1. Uzdevums

Uzraksti botu, kas spēlē 5-rindu Tic-Tac-Toe (Gomoku) uz `15 × 15` laukuma. Boti sacenšas turnīrā savā starpā
un ar testa botiem, un pret katru botu var uzspēlēt arī pats (`tournament.py` vai `singleplayer.py`).

Bots var būt vienkāršs vai gudrs. Ieteicamā secība:

1. Bots, kas uzliek figūru jebkurā brīvā rūtiņā (pārbaudi, ka turnīrs to ielādē).
2. Ja var uzvarēt ar vienu gājienu, uzvar. Ja pretinieks var uzvarēt ar nākamo gājienu, bloķē.
3. Novērtē rūtiņas: cik savu un pretinieka figūru ir 5 rūtiņu līnijās caur šo rūtiņu.
4. Skaties vairākus gājienus uz priekšu (minimax, alfa-beta).

## 2. Spēles noteikumi

* **Laukums:** `15 × 15` rūtiņas (indeksi `0` līdz `14`).
* **Simboli:** `"_"` — tukša rūtiņa, `"X"` — pirmais spēlētājs, `"O"` — otrais spēlētājs.
* **Gājieni:** `X` sāk, tad spēlētāji iet pēc kārtas, katrs uzliek vienu figūru brīvā rūtiņā.
* **Uzvara:** uzvar tas, pēc kura gājiena uz laukuma ir vismaz **5 vienādi simboli pēc kārtas** horizontāli,
  vertikāli vai pa diagonāli.
* **Neizšķirts:** visas `225` rūtiņas ir aizpildītas, un nevienam nav 5 pēc kārtas.

Pirmajam gājienam ir priekšrocība, tāpēc turnīrā katrs pāris spēlē 2 partijas: vienu reizi sāk viens, otru reizi
otrs.

---

## 3. Iesniegšana

Ar Pull Request iesniedz mapi `tic-tac-toe/<vards_uzvards>/` ar failu `bot.py`. Turnīrs meklē
`tic-tac-toe/<mape>/bot.py` un `tic-tac-toe/studenti/<mape>/bot.py`; dziļākas mapes ne.

Mapē drīkst būt arī savs grafiskais interfeiss (piemēram, `gui.py`), kas importē funkcijas no `bot.py`.

### Ierobežojumi

* `bot.py` nedrīkst saturēt `input()`.
* Importējot moduli, nekas nedrīkst palaisties: viss palaišanas kods zem `if __name__ == "__main__":`.
* `get_move` nedrīkst mainīt saņemto `board` (ja vajag, strādā ar kopiju).
* Viens gājiens drīkst aizņemt ne vairāk kā `1.0` sekundi.
* Turnīrs katru partiju palaiž botu no jauna atsevišķā procesā. Importam ir 10 sekundes, un tās netiek ieskaitītas
  gājiena laikā. Atmiņa no iepriekšējās partijas nesaglabājas.
* Tikai Python standarta bibliotēka.

### Punkti turnīrā

* Ja bots pārsniedz laiku, izmet kļūdu vai atgriež nelegālu gājienu, tas **uzreiz zaudē partiju**
  (tehniskais zaudējums).
* Uzvara — 1 punkts, neizšķirts — 0,5, zaudējums — 0.
* Vienādu punktu gadījumā augstāk ir bots ar vairāk uzvarām, pēc tam — ar mazāk tehniskajiem zaudējumiem.

---

## 4. Kas jābūt failā `bot.py`

### `BOT_NAME`

```python
BOT_NAME = "Mana bota vārds"
```

Nosaukums, ko rāda turnīra tabulā.

### `get_move(board, player)`

Turnīrs to izsauc katrā gājienā.

* **Ieeja:**
  * `board: list[list[str]]` — `15 × 15` saraksts ar `"_"`, `"X"`, `"O"`; `board[rinda][kolonna]`.
  * `player: str` — `"X"` vai `"O"`, ar ko šajā partijā spēlē tavs bots.
* **Izeja:** `tuple[int, int]` — brīvas rūtiņas koordinātas `(rinda, kolonna)`, `0 <= rinda, kolonna <= 14`.

### Vienkāršākais derīgais bots

```python
import random

BOT_NAME = "Nejaušais"


def get_move(board, player):
    free = [(r, c) for r in range(15) for c in range(15) if board[r][c] == "_"]
    return random.choice(free)
```

---

## 5. Kā palaist

```
python tic-tac-toe/tournament.py         # logs: turnīrs un spēle pret botu
python tic-tac-toe/tournament.py --cli   # turnīrs terminālī
python tic-tac-toe/singleplayer.py    # spēlē pats pret jebkuru botu
```

Testa boti `Test1`–`Test4` ir dažāda spēka pretinieki (sk. [README.md](README.md)).
python "tic-tac-toe/kb25207 Kitija/gui.py"