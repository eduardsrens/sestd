# Game of Life — Odrija M.

Konveja šūnu automāts ar Tkinter saskarni. Programma izmanto tikai Python standarta bibliotēku; papildu pakotnes nav vajadzīgas.

## Palaišana

No repozitorija saknes mapes:

```powershell
python game-of-life\odrija_m\game_of_life.py
```

## Vadība

- **Sākt / Pauze** — palaist vai apturēt automātisku simulāciju.
- **Viens solis** — izpildīt vienu paaudzi; ja simulācija darbojas, tā vispirms tiek apturēta.
- **Notīrīt** — dzēst šūnas un atiestatīt paaudžu skaitu.
- **Nejaušs laukums** — aizpildīt šūnas pēc izvēlētā blīvuma.
- **Simulācijas ātrums** — iestatīt pauzi starp paaudzēm no 20 līdz 1000 ms.
- **Noteikumi** — ievadīt dzimšanas un izdzīvošanas noteikumus, piemēram, `B3/S23` vai `B36/S23`.
- **Zīmēšana** — ar kreiso peles pogu (arī velkot) pievienot šūnas; ar labo pogu dzēst.
- **Figūras** — izvēlēties planieri, pulsāru vai Gosper planieru lielgabalu un noklikšķināt uz laukuma, lai to ievietotu.
- **Saglabāt / Ielādēt** — saglabāt vai atvērt laukumu JSON failā; tiek saglabāti noteikumi, paaudze, šūnu vecums un spēlētāju režīms.
- **Divu spēlētāju režīms** — izvēlēties zilo vai oranžo spēlētāju un zīmēt tā šūnas. Pēc 200 paaudzēm uzvar spēlētājs ar vairāk šūnām; ja kaimiņiem ir vienāds krāsu skaits, jaundzimušās krāsu nosaka nejauši.

Laukums pēc noklusējuma ir 100 × 100 šūnas. Malas ir savienotas: šūnas kaimiņi turpinās pāri pretējai malai. Dzīvās šūnas ar vecumu kļūst tumšākas, saglabājot spēlētāja krāsu.

## Simulācijas loģika un testi

Aprēķini ir nodalīti no Tkinter saskarnes failā `life_model.py`. Katrā paaudzē visi kaimiņu skaiti tiek noteikti no iepriekšējā stāvokļa, un tad vienlaikus izveido jauno stāvokli. Noklusējuma noteikumi ir `B3/S23`.

Palaižot testus no repozitorija saknes:

```powershell
python -m unittest discover -s game-of-life\odrija_m -p "test_*.py"
```

Testi pārbauda stabilu bloku, mirgotāju, planiera pārvietošanos pāri laukuma malai, noteikumu parsēšanu, divu spēlētāju krāsu vairākumu, saglabāšanu/ielādi, gatavās figūras un 100 × 100 laukuma paaudzes aprēķinu.
