# Sestdienas kursa projekti

## Iesniegtie darbi

Atjaunots 2026-12-12. **X** — darba faili ir repozitorijā, **–** — nav iesniegts, tukša rūtiņa — darbs vēl nav uzdots.
Tabula rāda tikai to, vai darbs ir iesniegts, nevis tā vērtējumu.
Piezīmēs zem tabulas norādīti arī liekie faili un tas, kas vēl jāizlabo.

| Students | Game of Life | Labirints | Tic-Tac-Toe | Blackjack | IMDB | Ceļa zīmes | Čūska |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| [Anastasija](https://github.com/anasteti4ka) | X | X | X | – |  |  |  |
| [Artur](https://github.com/firuzmax) | – | X ¹ | X | X | X |  | X |
| [Arturs](https://github.com/Arturs28) | X | X | X ⁵ | X ¹⁰ |  |  |  |
| [Atinava](https://github.com/Atinava) | X | X | – | – |  |  |  |
| [Elizabete](https://github.com/Elizabeeeth55) | X | – | X | X |  |  |  |
| [Jānis](https://github.com/Janis9012) | X ² | X | X ⁶ | X |  |  |  |
| [Kitija](https://github.com/kb17182) | – | – | X ⁷ | – |  |  |  |
| [Marta](https://github.com/medinika33-blip) | X | X | X | X ¹¹ |  |  |  |
| [Odrija](https://github.com/Odijs123) | X ¹² | – | X ⁸ | X |  |  |  |
| [Oskars](https://github.com/pullaoskars) | X ³ | X | X ⁹ | X |  |  |  |
| [Vadims](https://github.com/vadimsnesteruks-spec) | X | X | X ⁴ | X |  |  |  |

¹ Darbs ir `pacman_game.html`. Liekie faili: `maze_15x25_Untitled-1.txt` (kartes kopija bez nosaukuma) un `pacman_game_check.js`.

² Lieks fails: `hello.py` (cits mēģinājums).

³ Lieks fails: `game of life` (tukšs, bez paplašinājuma).

⁴ Turnīra programmas idejas (katrs bots atsevišķā procesā, spēle un turnīrs vienā logā, spēļu pārskatīšana) pārņemtas oficiālajā `tic-tac-toe/tournament.py`. Lieks fails: `Tic tac Toe` (tukšs, bez paplašinājuma).

⁵ Bots ir `ar_test1.py`, un `bot.py` to ielādē. `BOT_NAME` nav teksta konstante, tāpēc turnīrā redzams mapes nosaukums.

⁶ Fails `start_tournament.bat` bija ārpus savas mapes un palaida izņemto `main.py`, tāpēc izņemts.

⁷ Ir savs grafiskais interfeiss `gui.py`. Gājiens dažreiz aizņem līdz 0,98 s, kas ir tuvu 1 s robežai. Rinda, kas bija pievienota kopīgajam `RULES.md`, izņemta.

⁸ Lieks fails: `main.py` (vecā turnīra kopija). Odrija pārveidoja arī kopīgā `singleplayer.py` izskatu (krāsu tēma „Modernā”), un izmaiņa ir atstāta.

⁹ Ir arī pārlūkā spēlējama versija (`index.html`, `game.js`, `style.css`). Lieks tukšs fails repozitorija saknē `oskars tic tac` izņemts.

¹⁰ Bota apraksts no kopīgā `blackjack/README.md` pārcelts uz `blackjack/arturs_rudzitis/README.md`. Lieks fails: `ar_jack.py` (tukšs).

¹¹ Viens lēmums dažreiz aizņem līdz 0,4 s, kas ir tuvu 0,5 s robežai.

¹² Simulācijas loģika atdalīta no saskarnes (`life_model.py`), un tai ir testi (`test_life_model.py`); ir arī divu spēlētāju režīms. Faili pārņemti no PR #47 bez `.gitignore` izmaiņas.

Ja tavs darbs ir gatavs, bet tabulā nav atzīmēts, iesūti to ar Pull Request.

## Darbi

- **Game of Life** — Konveja šūnu simulācija ar grafisko saskarni un paša izdomātiem papildinājumiem. [Noteikumi](game-of-life/RULES.md) · [Apraksts](game-of-life/README.md)
- **Labirints** — programma, kas nolasa labirintu no teksta faila, atrod un parāda ceļu no sākuma līdz mērķim. [Noteikumi](maze/RULES.md) · [Apraksts](maze/README.md)
- **Blackjack** — botu turnīrs: katrs bots izvēlas likmi un gājienus pret dīleri no kopīgas kurpes; uzvar bots ar lielāko žetonu skaitu. [Noteikumi](blackjack/RULES.md) · [Apraksts](blackjack/README.md)
- **Tic-Tac-Toe** — bots 15 × 15 laukumam: uzvar 5 simboli pēc kārtas; boti sacenšas turnīrā, pret katru var uzspēlēt arī pats. [Noteikumi](tic-tac-toe/RULES.md) · [Apraksts](tic-tac-toe/README.md)
- **Čūska, kas mācās** — čūska ar Q-learning pati iemācās ķert ābolus un izvairīties no sienām. [Noteikumi](snake/RULES.md) · [Apraksts](snake/README.md)
