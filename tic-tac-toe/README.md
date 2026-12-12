# Tic-Tac-Toe botu turnīrs (15 × 15)

Noteikumi un bota specifikācija: [RULES.md](RULES.md).

Turnīrs atrod botus pēc ceļa `tic-tac-toe/<mape>/bot.py` un `tic-tac-toe/studenti/<mape>/bot.py`. Citas dziļākas mapes netiek pārbaudītas. Ja failā trūkst kādas
obligātās funkcijas, bots tiek izlaists, un konsolē parādās iemesls.

## Faili

| Fails | Nozīme |
|---|---|
| `main.py` | Turnīrs: `python main.py` ar logu, `python main.py --cli` konsolē |
| `tournament.py` | Turnīrs ar Swap2 atklātni (kā citās grupās): `python tournament.py`, `--cli` konsolē. Botam vajag arī `swap2_propose`, `swap2_respond`, `swap2_final_choice`, citādi tas tiek izlaists |
| `singleplayer.py` | Spēle pret jebkuru turnīra botu: tu esi X un sāc pirmais; iekrāso pretinieka trijniekus un četriniekus |
| `Test1` | Testa bots „IQ 1”: vājākais; uzvar vai bloķē piecinieku, citādi nejauša rūtiņa blakus akmeņiem |
| `Test2` | Testa bots „GreedyAI 2”: uzvar vai bloķē piecinieku, citādi labākā rūtiņa pēc savām līnijām (bez pārlases) |
| `Test3` | Testa bots „Iterative Negamax”: negamax ar alfa-beta un iteratīvu padziļināšanu |
| `Test4` | Testa bots „Peteris v1”: stiprākais (draudu meklēšana, PVS, transpozīciju tabula) |

Testa boti ir sakārtoti pēc spēka: sāc ar `Test1` un mēģini pakāpeniski uzvarēt arvien stiprākus. Testa botos ir arī
Swap2 funkcijas no citu grupu turnīra. Tās izmanto tikai `tournament.py`; vērtēšanai un `main.py` pietiek ar `get_move`.

## Kur to izmanto praksē

Lēmumi pret pretinieku: gājienu pārlase, pozīcijas novērtēšana, minimax.

| Joma | Kā tas izpaužas |
|---|---|
| Šahs, dambrete, Go | tā pati gājienu koka meklēšana ar lielāku koku |
| Kiberdrošība | aizsardzības izvēle, paredzot uzbrucēja nākamo soli |
| Sarunas un izsoles | piedāvājuma izvēle, rēķinoties ar otras puses labāko atbildi |
| Cenu konkurence | cenas izvēle, paredzot konkurenta reakciju |
| Robotu sacensības | manevra izvēle pret aktīvu pretinieku |
