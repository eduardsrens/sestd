# Ceļa zīmju atpazīšana (GTSRB) — Artur Litvinov

Pašu būvēts konvolūcijas neironu tīkls (PyTorch, trenēts no nulles), kas atpazīst 43 Vācijas ceļa zīmju klases.

**Testa kopā: accuracy 98,06 %, macro F1 0,9658** (mērķis ≥ 95 % ir sasniegts).

**Vizuālā atskaite: [report/report.html](report/report.html)** (1.–10. attēls).

## Palaišana

```bash
pip install torch pandas pillow matplotlib scikit-learn
python signs/artur_litvinov/live.py       # A. grafiskā vide: ātrs treniņš tiešraidē (~1,5 min)
python signs/artur_litvinov/train.py      # B. visi eksperimenti ar visiem datiem → model.pt (~75 min uz CPU)
python signs/artur_litvinov/evaluate.py   #    gala vērtējums testa kopā → report/report.html (~1 min)
```

Dati pirmajā reizē tiek lejupielādēti ar `signs/load_data.py`. Samazinātos attēlus kešo mapē
`signs/data/gtsrb/_cache/`, tāpēc nākamās palaišanas ir ātrākas. Ja `train.py` tiek pārtraukts, ar `--resume` var
turpināt no pēdējā pabeigtā eksperimenta.

| Fails | Nozīme |
|---|---|
| `common.py` | kopīgais kods: attēlu sagatavošana (Roi, 32×32, normalizācija), augmentācija, `SignCNN`, treniņa cikls |
| `live.py` | logs, kas atjaunojas treniņa laikā: loss un validācijas precizitātes līknes, epoha, 9 validācijas zīmes ar minējumu un pārliecību (zaļš vai sarkans rāmītis). Izmanto katru 8. treniņa attēlu (`train_df.iloc[::8]`) un 8 epohas. Testa kopu neizmanto |
| `train.py` | eksperimenti E1–E7 ar visiem treniņa datiem. Saglabā `model.pt` (labākais pēc validācijas, repozitorijā nav) un `report/training.json`, bet `report/training_curves.png` pārzīmē katras epohas beigās |
| `evaluate.py` | testa kopa (tikai šeit), visi grafiki un `report/report.html`, `report/results.json` |

**Reproducējamība.** Visur lietots `seed=42`: `split_train_val` dala pa sērijām, `torch.manual_seed` nosaka modeļa
inicializāciju, un viens `torch.Generator` nosaka sajaukšanu un augmentāciju. Testa kopa netiek ielādēta ne `live.py`,
ne `train.py`.

## Modelis un sagatavošana

- Zīmi izgriež pēc `Roi` rāmīša un samazina līdz 32×32. Tad to normalizē ar treniņa kopas vidējo un standartnovirzi
  katrā krāsu kanālā.
- Izvēlētais modelis E6 ir `Conv(32)→BN→ReLU→Pool → Conv(64)→BN→ReLU→Pool → Conv(128)→BN→ReLU→Pool → FC(128) → 43`.
  Dropout ir 0,2 pēc konvolūcijām un 0,4 pirms izejas, kopā 361 515 parametri.
- Treniņš: Adam (lr = 0,001), partija 128, 15 epohas. Saglabā epohu ar labāko validācijas precizitāti.
- Augmentācija ir tikai treniņā: pagrieziens ±12°, mērogs ±10 %, nobīde ±10 %, slīpums, spilgtums un kontrasts.
  **Bez spoguļošanas**, jo „pa labi” kļūtu par „pa kreisi” un cipari būtu spoguļoti.

## Eksperimenti (validācijas kopa, 7830 attēli, dalīti pa sērijām)

Katrs eksperiments pievieno vienu izmaiņu iepriekšējam.

| | Eksperiments | Labākā epoha | Pārmācīšanās no | Val. precizitāte |
|---|---|---:|---:|---:|
| E1 | Bāzes CNN: 2 Conv2D (32, 64), 32×32, viss attēls | 15 | 8. epohas | 93,55 % |
| E2 | + Roi izgriešana (zīme bez fona) | 15 | — | 95,86 % |
| E3 | + BatchNorm | 15 | — | 96,28 % |
| E4 | + Dropout (0,2 / 0,4) | 13 | 13. epohas (neliela) | 96,90 % |
| E5 | + augmentācija (bez spoguļošanas) | 15 | — | 97,13 % |
| **E6** | **+ dziļāks tīkls: 3 Conv2D slāņi (32, 64, 128) ← izvēlēts** | 13 | — | **98,42 %** |
| E7 | + klašu svari zaudējumu funkcijā | 15 | — | 97,92 % |

`live.py` ātrais paraugs (katrs 8. attēls, 8 epohas) sasniedz ~89 % validācijā. Tas ir tikai pārbaudei, ka modelis
mācās, un tabulā nav iekļauts.

**Secinājumi.**
1. **Bāzes modelis pārmācās.** Pēc 8. epohas validācijas loss aug (0,38 → 0,48), kamēr treniņa loss krīt līdz ~0,003,
   un treniņa precizitāte ir 99,9 %. Skat. atskaites 4. att.
2. **Roi izgriešana** (+2,3 pp) noņem fonu, tāpēc 32×32 attēlā vairāk pikseļu paliek pašai zīmei.
3. **BatchNorm un Dropout** (+0,4 un +0,6 pp) stabilizē treniņu un mazina pārmācīšanos.
4. **Augmentācija** (+0,2 pp) papildus mazina pārmācīšanos: treniņa precizitāte augmentētajiem attēliem ir tikai ~91 %, un
   validācijas loss vairs neaug.
5. **Dziļāks tīkls** deva lielāko lēcienu (+1,3 pp) un ir pat mazāks par bāzes modeli (361 tūkst. pret 549 tūkst.
   parametru). Trešais pooling slānis samazina pilnībā savienotā slāņa ieeju no 64·8·8 līdz 128·4·4.
6. **Klašu svari kaitēja** (−0,5 pp accuracy validācijā). Retās klases tiek „pārspīlētas”, un modelis biežāk min tās
   arī tur, kur nevajag. Tāpēc izvēlēts E6, nevis E7.

## Gala rezultāts testa kopā (12 630 attēli)

| Modelis | Accuracy | Macro F1 | Kļūdas |
|---|---:|---:|---:|
| E6 | **98,06 %** | **0,9658** | 245 |

Validācijā bija 98,42 %, testā 98,06 %, tātad validācijas kopa (dalīta pa sērijām) labi paredzēja rezultātu.

**Biežāk jauktās „dvīņu zīmes”** (skat. 7. att.):

| Zīmes | Kļūdas | Kāpēc |
|---|---:|---|
| Apdzīt aizliegts ↔ Apdzīšanas aizlieguma beigas | 23 | tas pats divu auto simbols; „beigu” zīme ir tikai pelēka un pārsvītrota, un tumšā kadrā sarkanā krāsa pazūd |
| 80 km/h ↔ 120 km/h | 21 | tas pats sarkanais aplis; „8” un „12” 32×32 attēlā atšķiras ar dažiem pikseļiem |
| Citas briesmas ↔ Gājēji | 17 | sarkans trijstūris ar vertikālu melnu simbolu vidū |
| 60 km/h ↔ 80 km/h, 50 km/h ↔ 80 km/h | 11, 10 | cipari 6, 5 un 8 ir līdzīgi |

Lielākais kļūdu pāris **Gājēji → 30 km/h (30 kļūdas)** nav vizuāli līdzīgs. Tie ir 30 lieli (150–260 px), asi vienas
fiziskas zīmes kadri testa kopā. Klasē „Gājēji” ir tikai 210 treniņa attēli (~7 sērijas), un modelis šo konkrēto zīmi
nav iemācījies vispārināt. Tāpēc „Gājēji” F1 ir tikai 0,55, lai gan kopējā accuracy ir 98 % (skat. 8. att.).

## Kļūdu analīze: 3 pārliecinātākās kļūdas (skat. 10. att.)

1. **#2054: Citas briesmas → Luksofors (100 %).** Attēls ir tikai 30×30 px ar stiprām krāsu bārkstīm (hromatiskā
   aberācija). Melnā izsaukuma zīme ir kļuvusi sarkani zaļi zila, un vertikāla līnija ar krāsainiem plankumiem ir tieši
   tas, kā izskatās luksofora simbols. Abas ir brīdinājuma zīmes ar sarkanu trijstūri.
2. **#2076: Pa labi → Taisni vai pa labi (99,9 %).** 34×32 px, pārgaismots zils aplis. Izplūdušā izliektā bulta
   „pa labi” atgādina bultu „taisni vai pa labi”, kurai ir vertikāls stumbrs un zars pa labi. Attēla augšā redzama
   arī citas zīmes mala.
3. **#2494: 50 km/h → 30 km/h (99,9 %).** Ļoti tumšs attēls (vidējais spilgtums 47 no 255). „5” un „3” augšdaļas
   32×32 px attēlā atšķiras dažos pikseļos, un tumsā sarkanais aplis un cipars saplūst ar fonu.

Kopīgais iemesls: softmax pārliecība nav „drošības” mērs. Modelis nezina, ka attēls ir slikts, un arī kļūdai var dot
~100 %.

## Atbildes aizstāvēšanai

1. **Konvolūcijas slānis.** Pa attēlu tiek bīdīts mazs filtrs (3×3×3 svari), un katrā vietā tiek aprēķināta tā
   „līdzība” ar lokālo apgabalu. Rezultāts ir *feature map*. Pirmā slāņa filtri ir vienkārši malu un krāsu detektori:
   9. att. redzams, ka STOP zīmei daži filtri izceļ vertikālās vai horizontālās burtu malas, citi astoņstūra kontūru,
   un daži reaģē uz gaišajiem burtiem pret sarkano fonu. Dziļākie slāņi tos kombinē sarežģītākās formās.
2. **Pārmācīšanās.** Bāzes modelim (E1) tā sākās pēc 8. epohas: validācijas loss sāka augt, kamēr treniņa loss krita.
   To mazināju ar Dropout, BatchNorm un augmentāciju, kā arī saglabāju epohu ar labāko validācijas rezultātu
   (*early stopping*). E6 validācijas loss neaug līdz 15. epohai.
3. **Dalīšana pa sērijām.** Katra zīme ir nofotografēta ~30 reizes pēc kārtas. Nejauši dalot pa attēliem, gandrīz
   identiski kadri nonāktu gan treniņā, gan validācijā. Tad validācija mērītu atmiņu, nevis vispārināšanu, un rezultāts
   būtu maldīgi augsts.
4. **Biežāk jauktās zīmes:** ātruma ierobežojumi (atšķiras tikai cipars), zīme un tās „beigu” versija, kā arī
   brīdinājuma trijstūri ar līdzīgu simbolu. Iemesls ir tā pati forma un krāsa, bet atšķirīgā detaļa 32×32 attēlā ir
   dažus pikseļus liela.
5. **Kāpēc ar accuracy nepietiek.** Lielākā klase ir ~11 reizes lielāka par mazāko. Accuracy ir 98,06 %, bet klasei
   „Gājēji” F1 ir tikai 0,55. Accuracy to gandrīz neredz, jo tie ir 60 no 12 630 testa attēliem. Macro F1 katrai
   klasei dod vienādu svaru, tāpēc tas ir zemāks (0,9658) un parāda vājās klases.
