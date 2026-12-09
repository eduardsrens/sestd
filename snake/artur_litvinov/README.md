# Čūska, kas mācās — Artur Litvinov

Q-learning čūska: Q tabula (vārdnīca), ko aģents iemācās pats, saņemot atalgojumu. Aģentā nav ceļa meklēšanas un nav
ar roku rakstītas stratēģijas: `act()` tikai izvēlas darbību ar lielāko iemācīto Q vērtību.

**Vizuālā atskaite: [report/report.html](report/report.html)** (attēli 1–5).

## Palaišana

Viss strādā tikai ar Python standarta bibliotēku (arī `tkinter`); `numpy` un `matplotlib` nav vajadzīgi.

```bash
python live.py      # animēta mācīšanās: laukums, līkne, ε, labākais rezultāts, ātrums, karte
python train.py     # visi eksperimenti (~6 min, paralēli) → q_table.json + report/results.json
python report.py    # report/report.html + SVG attēli
python ../tournament.py
```

| Fails | Nozīme |
|---|---|
| `agent.py` | turnīra aģents: `AGENT_NAME`, `act(view)`, pazīmes `state_key()`; tabulu ielādē no `q_table.json` |
| `qlearn.py` | Q-learning kodols (ε izvēle, atjaunošana, spēle, nāves iemesli), ko lieto `train.py`, `live.py`, `report.py` |
| `train.py` | pilnais treniņš un eksperimenti, saglabā `q_table.json` |
| `live.py` | animēta mācīšanās (tkinter) |
| `report.py` | atskaite `report/report.html` |
| `karte.txt` | sava karte („istabas”: 4 stūra sienas un centrālais bloks), treniņā netiek izmantota |

**Reproducējamība.** ε izvēlēm un nejaušajam aģentam `seed=42`. Treniņa spēles lieto sēklas 1000+, validācija
3000–3009, nāves statistika 5000–5099. Turnīra sēklas 42–61 lieto tikai gala novērtējumam.

## Stāvoklis (pazīmes)

| Režīms | Pazīmes | Stāvokļu |
|---|---|---|
| `basic` | 11 `basic_features` bitu: 3 briesmas, 4 virzieni, 4 ābola puses | ≤ 2048 |
| `relative` | 3 briesmas + ābols attiecībā pret galvas virzienu (priekšā / līmenī / aiz × pa kreisi / taisni / pa labi) | ≤ 72 |
| `full` | `relative` + 3 strupceļa biti: vai pēc gājiena taisni / pa labi / pa kreisi sasniedzamo brīvo šūnu ir mazāk nekā čūskas garums | ≤ 576 |

Strupceļa pazīme ir noteikumos minētā „vai aiz stūra ir strupceļš”. Tā tikai saskaita vietu aiz gājiena (līdz čūskas
garumam), nesaka, kurp iet pie ābola, un nekad neizvēlas darbību. Darbības vērtību aģents iemācās pats.

## Eksperimenti

6000 treniņa spēles katram, α = 0,1. Tabula ir labākais kontrolpunkts pēc validācijas (ik pēc 250 spēlēm, 10 spēles katrā
treniņa kartē, sēklas 3000+). Novērtējums: 20 spēles katrā kartē, sēklas 42–61, vidējie āboli.

| | Eksperiments (katrs pievieno vienu izmaiņu) | karte_1 | karte_2 | karte_3 | sava karte | **Vid. 3 kartēs** |
|---|---|---:|---:|---:|---:|---:|
| R | Nejaušais aģents | 0,0 | 0,1 | 0,0 | 0,0 | **0,0** |
| E1 | Bāzes: `basic_features`, tikai karte_1, ε = 0,1, γ = 0,9 | 21,8 | 15,8 | 7,2 | 4,4 | **15,0** |
| E2 | + ε samazināšana 1 → 0,01 (×0,995 pēc spēles) | 23,4 | 8,8 | 5,5 | 7,8 | **12,6** |
| E3 | + relatīvās pazīmes | 29,1 | 21,9 | 4,9 | 2,9 | **18,6** |
| E4 | + strupceļa pazīmes | 55,3 | 28,9 | 8,1 | 13,1 | **30,8** |
| E5 | + treniņš visās 3 kartēs pēc kārtas | 52,5 | 51,7 | 45,5 | 26,9 | **49,9** |
| E6 | + γ = 0,95 → **`q_table.json`** | 56,5 | 52,0 | 42,9 | 26,0 | **50,4** |
| E7 | + atalgojuma veidošana treniņā (±0,1 par tuvošanos / attālināšanos ābolam) | 52,5 | 49,5 | 36,4 | 6,0 | **46,1** |

Turnīrs (`python tournament.py`): **Artur Litvinov Q — 56,5 / 52,0 / 42,9, vidēji 50,4**; nejaušais — 0,0.
Lēnākais gājiens ap 0,7 ms (limits ir 50 ms).

## Secinājumi

1. **Bāzes aģents** kartē karte_1 apēd 21,8 ābolus, nejaušais — 0. Atsauces punkts ir pārspēts.
2. **Sienas.** Tas pats aģents krīt līdz 15,8 (karte_2) un 7,2 (karte_3). Iemesls ir redzams atskaites 4. attēlā:
   kartēs ar sienām bāzes aģents 38–45 % spēļu mirst **riņķojot**. Stāvoklis ar 11 bitiem neredz sienu, kamēr tā nav
   tieši blakus, un ābola virziena biti velk čūsku pret sienu. Kad ābols ir aiz sienas, čūska iesprūst ciklā, līdz
   mirst badā. Turklāt treniņā tikai kartē karte_1 tā nekad nav redzējusi iekšēju sienu.
3. **Uzlabojumi** (izmēģināti 5):
   - ε samazināšana (E2) karte_1 nedaudz uzlaboja, bet citās kartēs pasliktināja, jo pārspecializējas;
   - relatīvās pazīmes (E3) samazina stāvokļu skaitu no 239 līdz 64 un ļauj vienu pieredzi lietot visos virzienos;
   - strupceļa pazīmes (E4) dod lielāko lēcienu kartē karte_1 (29 → 55), jo garā čūska vairs neielien slēgtā cilpā;
   - treniņš visās kartēs (E5) karte_3 rezultātu paceļ no 8 līdz 45: čūska iemācās apiet sienas;
   - γ = 0,95 (E6) nedaudz uzlabo vidējo; **atalgojuma veidošana (E7) kaitēja**, jo čūska iemācās turēties pie
     ābola virziena pat tad, kad tas ved strupceļā (sava karte 26 → 6).
4. **Nestabilitāte.** Q-learning ar fiksētu α nekonverģē uz vienu tabulu. Pēdējās tabulas rezultāts svārstās par
   ±10 āboliem, tāpēc tabulu izvēlas pēc validācijas spēlēm (kontrolpunkts), nevis pēc turnīra spēlēm.
5. **Pārnese.** Savā kartē, kas treniņā netika izmantota, E6 apēd 26,0 ābolus (bāzes aģents — 4,4). Pazīmes ir
   lokālas un relatīvas, tāpēc zināšanas pārnesas. Tomēr tur riņķošana ir 26 % nāvju: šaurās ejas starp „istabām”
   ir jauna situācija.
6. **Labākais aģents** galvenokārt mirst savā ķermenī (71–89 %), kad tas ir garš. Nākamais solis būtu pazīme par
   astes virzienu vai DQN ar plašāku skatu.

## Atbildes aizstāvēšanai

1. **Formula** `Q(s,a) ← Q(s,a) + α·(r + γ·max Q(s',a') − Q(s,a))`:
   - `Q(s,a)` ir pašreizējais novērtējums;
   - `α` ir mācīšanās ātrums, cik stipri jaunā pieredze pārraksta veco;
   - `r` ir tūlītējais atalgojums;
   - `γ` ir nākotnes svars;
   - `max Q(s',a')` ir labākā vērtība nākamajā stāvoklī;
   - iekavās ir TD kļūda, starpība starp mērķi un esošo novērtējumu. Ja spēle beidzas, nākotnes daļa ir 0.
2. **ε = 0:** čūska vienmēr dara to, ko tagad uzskata par labāko, un neizmēģina citas darbības. Tā var iesprūst
   pirmajā „pietiekami labajā” ieradumā (piemēram, iet taisni). **ε = 1:** čūska kustas tikai nejauši. Q tabula
   gan tiek aizpildīta, bet spēle ir kā nejaušajam aģentam (~0 ābolu), jo iemācītais netiek lietots.
3. **Sienas:** skat. 2. secinājumu. Ar 11 bitiem siena ir redzama tikai vienu soli uz priekšu, un stāvoklis
   „ābols labajā pusē” ir viens un tas pats gan ar sienu starp, gan bez tās. Tabula nevar atšķirt šīs situācijas.
4. **Viss laukums kā stāvoklis:** 16×16 lauks, kur katra šūna var būt tukša, ķermenis vai ābols, dod astronomisku
   stāvokļu skaitu (~3²⁵⁶). Gandrīz katrs stāvoklis būtu redzēts tikai vienreiz vai nekad, tabula neietilptu atmiņā,
   un nav vispārināšanas starp līdzīgiem stāvokļiem. Tāpēc vajag kompaktas pazīmes vai neironu tīklu (DQN).
5. **BFS** katrā gājienā izrēķina ceļu pēc dotajiem noteikumiem: tas neko nemācās, bet ir precīzs un
   „zina” visu karti. **Mācošā čūska** neko nerēķina uz priekšu: tā atceras pieredzi (Q vērtības) un pēc tās
   izvēlas darbību. Tā var kļūdīties, bet to pašu algoritmu var izmantot citās vidēs bez jauna koda.
