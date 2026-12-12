# KartuSkaititajs — stratēģijas pārskats

## Mērķis un saskarne

Bots spēlē kopīgā četru kavu kurpē un pielāgo gan likmi, gan gājienu redzētajām kārtīm. Turnīra programma izmanto `BOT_NAME`, `place_bet(...)` un `decide_action(...)` no [bot.py](./bot.py). Funkcijas neizvada žurnālus un ārējas bibliotēkas neizmanto.

## Likmju izvēle: Hi-Lo

No `history` skaita tekošo Hi-Lo skaitli:

- kārtis 2–6: `+1`;
- 7–9: `0`;
- desmitnieki un dūži: `−1`.

Patieso skaitli iegūst, tekošo skaitli dalot ar atlikušajām kavām. Negatīvā vai vāji pozitīvā skaitā bots liek 10 žetonus; likme pakāpeniski pieaug, sasniedzot 200 pie patiesā skaitļa `+4` vai vairāk. Likme vienmēr tiek ierobežota ar bankrolu un turnīra maksimālo likmi.

Turnīra API neatklāj kopējo atlikušo partiju skaitu vai pretinieku žetonu atlikumus, tāpēc bots neuzmin turnīra beigu posmu un nepalielina likmes tikai pēc izsaukumu skaita. Tas kāpina likmi pēc kurpes sastāva novērtējuma.

## Gājienu izvēle: sagaidāmā vērtība

`history` izmanto, lai atjaunotu atlikušo kāršu vērtību sadalījumu. Desmitniekus, kalpus, dāmas un karaļus stratēģija apvieno vienā 10 punktu kategorijā. Dinamiskā programmēšana novērtē:

- **STAND** — salīdzina spēlētāja punktus ar dīlera iespējamo rezultātu;
- **HIT** — aprēķina turpmāko vilkšanu sagaidāmo vērtību, ieskaitot bust risku;
- **DOUBLE** — viena kārts un divkārša iespējamā peļņa vai zaudējums, tikai ja to atļauj `can_double`;
- **SPLIT** — novērtē abas rokas; dūžiem pieņem tikai vienu papildu kārti un neparedz atkārtotu dalīšanu. Pēc dalīšanas dubultošanas ieguvumu neieskaita, jo API neatklāj, vai tam pietiks atlikušā bankrolla.

Izvēlas atļauto darbību ar lielāko novērtēto atdevi. Dīlera sadalījumā ir iekļauts iespējamais blackjack un noteikums stāvēt uz soft 17. Tas ir svarīgi, jo turnīrā dīlera aizklātā kārts nav `history` līdz spēlētāju gājienu beigām un pirms tiem blackjack netiek pārbaudīts.

Aprēķins izmanto atlikušās kurpes vērtību varbūtības kā aptuveni nemainīgas katrā nākamajā vilcienā. Tas ir ātrāks par daudzu nejaušu partiju simulēšanu, bet nav pilnīgi precīzs bez atlikšanas modelis.

Ja aprēķinā rodas neparedzēta kļūda, `decide_action` izmanto pamatstratēģijas rezerves izvēli; `place_bet` atgriež minimālo likmi. Gājiena izvēle nepārsniedz darbību, ko atļauj `can_double`/`can_split`.

## Pārbaudes

Iebūvētais simulators palaiž atkārtojamus 100 partiju turnīrus pret botu, kas velk līdz 17, un vienkāršu pamatstratēģijas botu:

```powershell
python blackjack\odrija_m\bot.py --turniri 100 --seed 20261212
```

Ar šo sēklu 100 turnīros KartuSkaititajs uzvarēja 76, vienkāršais bots 6, bet pamatstratēģijas bots 18 turnīrus. Vidējais žetonu skaits bija attiecīgi 1664,2, 1092,3 un 1162,1. KartuSkaititajs bankrotēja 1% turnīru; lēnākais izmērītais izsaukums bija 2,33 ms.

Pārbaudīju arī pašu turnīra dzinēju pret repozitorijā esošajiem botiem (`--turniri 30 --partijas 100 --seed 20261212`). KartuSkaititajs uzvarēja 7 no 30 turnīriem, vidēji finišēja ar 921,2 žetoniem un 2,2 vietā; bankrotēja 5 turnīros. Lēnākais izsaukums bija 1,1 ms, un bota kļūdas netika reģistrētas.

Rezultāti ir atkarīgi no nejaušās kāršu secības un konkurentiem; simulāciju uzvaru biežums negarantē tādu pašu rezultātu citā turnīrā.
