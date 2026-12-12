# Blackjack bota «Nesteruks» stratēģija

Bots pirms katras partijas nosaka likmi ar Hi-Lo kāršu skaitīšanu. Kad kārtis ir izdalītas, tas ar Montekarlo simulācijām novērtē atļautos gājienus un izvēlas to, kam ir lielākā vidējā peļņa.

## Kā bots nosaka likmi

Bots saskaita visas pašreizējā kurpē jau redzētās kārtis. Par katru 2–6 tas pieskaita vienu punktu, par katru desmitnieku, kalpu, dāmu, karali vai dūzi atņem vienu punktu, bet 7–9 skaitījumu nemaina.

Iegūto skaitījumu bots dala ar aptuveno atlikušo kavu skaitu. Piemēram, ja skaitījums ir +8 un atlikušas četras kavas, koriģētais skaitījums ir +2. Pamatlikme ir 20 žetoni, un par katru pilnu pozitīvo punktu bots tai pievieno 40 žetonus. Šajā piemērā mērķa likme ir 100 žetonu. Likme ir robežās no 10 līdz 200 žetoniem. Ja žetonu ir maz, bots samazina likmi, lai, kad iespējams, pietiktu arī dubultošanai vai dalīšanai.

## Kā bots izvēlas gājienu

Bots no pilnas kurpes atņem visas jau redzētās kārtis un līdz 1024 reizēm nejauši izspēlē situāciju ar atlikušajām kārtīm. Katrā simulācijā tas kārtis velk bez atlikšanas un visus atļautos gājienus salīdzina pret vienu un to pašu simulēto dīlera rezultātu. Dīleris velk, līdz sasniedz vismaz 17 punktus. Tas apstājas arī pie 17, ja dūzis tiek skaitīts kā 11.

- `STAND` saglabā pašreizējo punktu summu.
- `HIT` pievieno vienu kārti. Ja roka vēl jāturpina spēlēt, simulācijā bots pēc pamatstratēģijas izlemj, vai vilkt vēl kādu kārti.
- `DOUBLE` pievieno tieši vienu kārti, un rezultātu vērtē ar divkāršu likmi.
- `SPLIT` izveido divas rokas un saskaita abu roku peļņu vai zaudējumus. Dalītiem dūžiem katrai rokai pievieno tikai vienu kārti.

Rezultātus bots salīdzina sākotnējās likmes vienībās. Piemēram, ja ar 16 punktiem pret dīlera 6 simulācijās `STAND` vidēji zaudētu 0,15 likmes un `HIT` zaudētu 0,40 likmes, bots izvēlētos `STAND`, jo paredzamais zaudējums ir mazāks.

Simulācijām bots atvēl aptuveni 150 ms no turnīrā atļautajām 500 ms. Ja izdodas pabeigt mazāk nekā 64 simulācijas, bots izvēlas starp `HIT` un `STAND` pēc pamatstratēģijas.
