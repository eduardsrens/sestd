# IMDB sentimenta klasifikators

Programma pēc angliskas filmas atsauksmes teksta nosaka, vai tā ir pozitīva (`1`) vai negatīva (`0`).
Gala modelis: **TF-IDF (vārdi + vārdu pāri) + loģistiskā regresija**, **accuracy 90.6 %, F1 90.6 %** uz
25 000 testa atsauksmēm.

## Palaišana

```bash
pip install datasets scikit-learn matplotlib seaborn pandas pyarrow
python imdb/artur_litvinov/sentiment.py                # visi soļi + grafiskā atskaite (~6 min)
python imdb/artur_litvinov/sentiment.py --interactive  # ieraksti savu atsauksmi, redzi prognozi un %
python imdb/artur_litvinov/sentiment.py --show         # grafikus parāda arī uz ekrāna
```

Pirmajā palaišanā `load_data.py` lejupielādē datus failā `imdb/data/imdb.parquet` (Git to ignorē).
Pilnā palaišana saglabā gala modeli failā `model.joblib` (arī to Git ignorē), lai `--interactive`
nebūtu atkal jātrenē.

## Faili

| Fails | Saturs |
|---|---|
| `sentiment.py` | visa programma: attīrīšana, eksperimenti, kļūdu analīze, grafiki |
| `report/1_top_words.png` | 15 pozitīvākie (zaļā) un 15 negatīvākie (sarkanā) vārdi / frāzes |
| `report/2_confusion_matrix.png` | kļūdu matrica 2×2 |
| `report/3_experiments.png` | accuracy un F1 visām versijām |
| `report/4_confidence_histogram.png` | pārliecības histogramma: pareizās un kļūdainās prognozes |
| `report/5_roc_pr.png` | ROC un Precision-Recall līknes |
| `report/6_length_effect.png` | precizitāte pēc atsauksmes garuma |
| `report/7_text_xray.html` | teksta "rentgens": katrs vārds iekrāsots pēc svara |
| `report/results.md` | eksperimentu tabula |
| `report/errors.md` | 3 kļūdas ar vislielāko pārliecību un vārdi, kas tās izraisīja |

## Darba gaita

**1. Attīrīšana.** `clean_text()` atkodē HTML entītijas (`&amp;`), aizstāj tagus (`<br /><br />`) ar
atstarpi, pārvērš tekstu mazajos burtos un saspiež atstarpes. Programma izdrukā 4 nejaušus ierakstus
pirms un pēc attīrīšanas.

**2. Bāzes modelis.** `TfidfVectorizer(ngram_range=(1,1), max_features=5000)` + `LogisticRegression`:
accuracy 88.3 %.

**3. Eksperimenti** (visi mērīti uz testa kopas):

| # | Eksperiments | Accuracy | F1 | Pazīmes |
|---|---|---|---|---|
| 1 | Baseline: 1-grammas, 5k | 0.8828 | 0.8830 | 5 000 |
| 2 | + bigrammas (1-2), 5k | 0.8888 | 0.8895 | 5 000 |
| 3 | vārdnīca 20k | **0.8950** | 0.8954 | 20 000 |
| 4 | vārdnīca 50k | 0.8945 | 0.8949 | 50 000 |
| 5 | `min_df=2`, bez limita | 0.8912 | 0.8917 | 436 587 |
| 6 | `stop_words="english"` | 0.8798 | 0.8801 | 308 399 |
| 7 | stop-vārdi, bet noliegumi atstāti | 0.8850 | 0.8850 | 326 431 |
| 8 | Multinomial Naive Bayes | 0.8674 | 0.8634 | 436 587 |
| 9 | LinearSVC | 0.9021 | 0.9020 | 436 587 |
| 10 | **Tuned LR**: `sublinear_tf`, `max_df=0.9`, C=10 | **0.9060** | **0.9062** | 436 582 |

Secinājumi:
- **Bigrammas** palīdz (+0.6 pp): modelis atšķir `not good` no `good`, `the worst` ir spēcīgāks
  signāls nekā `worst` viens pats.
- **Vārdnīcas izmērs**: no 5k uz 20k ieguvums ir +0.6 pp; 50k un vairāk vairs nedod labumu, jo
  jaunās pazīmes ir reti vārdu pāri, un pie vienādas regularizācijas tie vairāk rada troksni nekā
  informāciju. Lielajai vārdnīcai vajag vājāku regularizāciju (lielāku C), ko dara 10. versija.
- **Stop-vārdi kaitē**: standarta saraksts izmet `not`, `no`, `never`, `nothing`, `but`, `very`.
  Tieši tie ir sentimenta nesēji (`nothing` ir starp 15 negatīvākajiem vārdiem), tāpēc precizitāte
  krīt līdz 88.0 %. Ja noliegumus sarakstā atstāj, kritums ir mazāks (88.5 %), bet joprojām sliktāk nekā
  bez stop-vārdu izmešanas.
- **Algoritmi**: Naive Bayes (86.7 %) pieņem, ka vārdi ir neatkarīgi, un slikti tiek galā ar simtiem
  tūkstošu korelētu bigrammu. Lineārie modeļi (LinearSVC, LR) ir par 3.5–4 pp labāki.
- **Tuned modelis**: `sublinear_tf=True` (1 + log(tf)) neļauj vārdam, kas atkārtots 10 reizes, svērt
  10 reizes vairāk; `max_df=0.9` izmet vārdus, kas ir gandrīz visur; C izvēlēts ar validāciju
  **tikai uz treniņa kopas** (20 % atdalīti), testa kopa izvēlē netika izmantota.

**4. Interaktīvā pārbaude.** `predict_review(model, text)` atgriež klasi un pārliecību no
`predict_proba`. Demonstrācija:

| Atsauksme | Prognoze |
|---|---|
| This movie was absolutely wonderful, the acting was brilliant! | pozitīva, 93.8 % |
| Not good at all. A boring waste of two hours. | negatīva, 100 % |
| I expected it to be terrible, but it was actually not bad. | **negatīva, 96.6 %** (kļūda) |

Trešais piemērs rāda modeļa robežu: `terrible` un `bad` ir starp spēcīgākajiem negatīvajiem vārdiem,
bet `not bad` kā pozitīva frāze treniņa datos parādās par reti, lai atsvērtu abus.

## Kļūdu analīze: 3 kļūdas ar vislielāko pārliecību

1. **#6245 — patiesā: negatīva, prognoze: pozitīva (99.7 %).** Atsauksmes lielākā daļa slavē *citas*
   filmas un aktierus (`wonderful` Eastern Promises, `powerful` loma filmā The Wrestler, `incredible`
   performances filmā Unfaithful, `enjoyable`). Paša autora vērtējums ir beigās: "worth a 3-4 dollar
   rental … **6/20**/2009" — tas ir vērtējums 6 no 20, bet vārdu maiss ciparus neredz, un tas nesaprot,
   uz kuru filmu attiecas kurš slavējošais vārds.
2. **#4118 — patiesā: negatīva, prognoze: pozitīva (99.6 %).** "One of the best kung fu movies in the
   history of cinema … a great actor … a masterpiece!" Teksts ir viennozīmīgi pozitīvs. Visticamāk,
   tā ir **datu kopas marķējuma kļūda** (vai sarkasms, kuru nav iespējams atpazīt pat cilvēkam).
   Modelis rīkojas pareizi attiecībā uz tekstu.
3. **#12061 — patiesā: negatīva, prognoze: pozitīva (99.6 %).** "Pure genius … brilliant … my
   favorite. I give it **9.5/10**." Autors pats dod 9.5/10, tātad arī šis ir **marķējuma troksnis**
   datu kopā, nevis modeļa vājums.

Secinājums: modeļa visdrošākās kļūdas daļēji ir pašu datu kļūdas. Īstās modeļa vājās vietas ir
atsauksmes, kas salīdzina ar citām filmām, skaitliski vērtējumi tekstā un noliegtas negatīvas
frāzes (`not bad`).

## Papildu vizualizāciju novērojumi

- **Pārliecības histogramma**: no 2 350 kļūdām 1 369 (58 %) ir "šaubīgajā" zonā 0.3–0.7, bet 195 kļūdas
  modelis pieļauj ar pārliecību virs 90 % (skat. iepriekš).
- **ROC / PR līknes**: ROC AUC = 0.967, Average Precision = 0.965, tātad klases ir labi atdalāmas
  dažādiem sliekšņiem.
- **Garums**: precizitāte ir gandrīz vienāda visos garumos (89.8–92.2 %). Ļoti īsas (<100 vārdi) un
  ļoti garas (800+) atsauksmes biežāk ir pozitīvas (~54 %); vidēja garuma atsauksmes biežāk ir
  negatīvas.

## Atbildes uz aizstāvēšanas jautājumiem

**1. Kā teksts kodā tiek pārvērsts skaitļos?**
`TfidfVectorizer` sadala tekstu vārdos (un vārdu pāros), katram tokenam vārdnīcā piešķir kolonnas numuru,
un katra atsauksme kļūst par retu vektoru ar ~436 000 kolonnām. Vērtība kolonnā ir
`tf × idf`: *tf* — cik reizes vārds ir šajā atsauksmē (ar `sublinear_tf`: 1 + log(tf)), *idf* —
log(dokumentu skaits / dokumenti ar šo vārdu), tātad bieži vārdi (`the`, `movie`) saņem mazu svaru.
Vektors tiek normalizēts (L2). Loģistiskā regresija katram tokenam iemācās svaru
(`1_top_words.png`); prognoze ir `sigmoid(Σ svars × tfidf + b)`, t. i., varbūtība, ka atsauksme ir pozitīva.

**2. Kāpēc konkrētais parametrs uzlaboja vai pasliktināja precizitāti?**
`ngram_range=(1,2)` pievieno kontekstu (`not good`, `the worst`, `waste of`), tāpēc precizitāte aug.
`max_features` līdz ~20k atstāj tikai biežākos un informatīvākos tokenus; lielāka vārdnīca pievieno
retas frāzes, kas pie stingras regularizācijas vairs nepalīdz. `stop_words="english"` pasliktina, jo
izmet noliegumus un pastiprinātājus. `sublinear_tf` un lielāks C palīdz, jo modelis var izmantot daudzas
vājas pazīmes, un garas atsauksmes ar atkārtotiem vārdiem nedominē.

**3. Kāpēc modelis kļūdījās dažos piemēros?**
Modelis ir "vārdu maiss": tas saskaita vārdu svarus, bet nesaprot, uz ko tie attiecas (slavē citas
filmas, #6245), neredz skaitļus (`6/20`, `9.5/10`), un neatpazīst sarkasmu. Daļa kļūdu ir nepareizi
marķētas atsauksmes datu kopā (#4118, #12061).
