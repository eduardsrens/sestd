# Tic-Tac-Toe botu turnīrs (15 × 15, Swap2)

Noteikumi un bota specifikācija: [RULES.md](RULES.md).

Turnīrs atrod botus pēc ceļa `tic-tac-toe/<mape>/bot.py` un `tic-tac-toe/studenti/<mape>/bot.py`. Citas dziļākas mapes netiek pārbaudītas. Ja failā trūkst kādas
obligātās funkcijas, bots tiek izlaists, un konsolē parādās iemesls.

## Faili

| Fails | Nozīme |
|---|---|
| `tournament.py` | Turnīrs |
| `Test1` – `Test4` | Testa boti |

## Kur to izmanto praksē

Lēmumi pret pretinieku: gājienu pārlase, pozīcijas novērtēšana, minimax.

| Joma | Kā tas izpaužas |
|---|---|
| Šahs, dambrete, Go | tā pati gājienu koka meklēšana ar lielāku koku |
| Kiberdrošība | aizsardzības izvēle, paredzot uzbrucēja nākamo soli |
| Sarunas un izsoles | piedāvājuma izvēle, rēķinoties ar otras puses labāko atbildi |
| Cenu konkurence | cenas izvēle, paredzot konkurenta reakciju |
| Robotu sacensības | manevra izvēle pret aktīvu pretinieku |
| Godīga dalīšana | Swap2 ideja "viens dala, otrs izvēlas" mantas vai darbu sadalē |
