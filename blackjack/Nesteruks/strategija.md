# Blackjack bota «Nesteruks» stratēģija

Bota mērķis ir palielināt izredzes iegūt pirmo vietu pēc turnīra pēdējās partijas. Gājieniem tas salīdzina sagaidāmo peļņu, bet likmes lielumā ņem vērā arī pašreizējo žetonu atlikumu.

## Likmes izvēle

No pilnas kurpes bots atņem visas jau redzētās kārtis un nosaka atlikušo kāršu īpatsvaru pēc vērtības. Dūžiem, desmit vērtajām kārtīm un pārējām vērtībām ir atšķirīgi svari. Svarus ieguva, bota spēles modelī nedaudz mainot katras vērtības īpatsvaru un aprēķinot, kā mainās sagaidāmā peļņa. Tā var atšķirt, piemēram, kurpi ar daudz pieciniekiem no kurpes ar daudz divniekiem.

Pie 1000 žetoniem bots mērķē uz 20 žetonu likmi, ja aprēķinātā sagaidāmā peļņa ir zem −0,4 % no likmes. Pie −0,4 % vai vairāk tas var likt līdz 200 žetoniem. Lielāka likme dod iespēju straujāk vairot žetonus, taču palielina arī izstāšanās risku.

Kad atlikums pārsniedz 1200 žetonus, bots pakāpeniski samazina likmi, lai aizsargātu uzkrāto. Pie maza atlikuma tas ierobežo likmi līdz aptuveni trešdaļai no pieejamajiem žetoniem, ievērojot 10 žetonu minimālo likmi. Šie sliekšņi ir pieskaņoti turnīram ar noklusējuma 1000 sākuma žetoniem.

## Gājiena izvēle

Bots no neredzēto kāršu sastāva aprēķina dīlera iespējamo rezultātu varbūtības. Dīleris velk līdz vismaz 17 punktiem un apstājas arī pie 17, ja dūzis tiek skaitīts kā 11. Dīlera blackjack ir atsevišķs iznākums, kas pārspēj, piemēram, 21 punktu pēc rokas dalīšanas.

- **STAND.** Bots novērtē pašreizējo punktu summu pret dīlera iespējamiem rezultātiem.
- **HIT.** Bots izskata visas iespējamās nākamās kārtis un katrai iegūtajai rokai atkārtoti izvērtē, vai vilkt vēl vai apstāties.
- **DOUBLE.** Bots izskata katru iespējamo papildu kārti un rēķina rezultātu ar divkāršu likmi.
- **SPLIT.** Bots saskaita abu roku sagaidāmo peļņu un ņem vērā, vai pēc dalīšanas pietiek žetonu dubultošanai. Dalītiem dūžiem katrai rokai pievieno tikai vienu kārti.

Bots izvēlas atļauto gājienu ar lielāko sagaidāmo rezultātu. Piemēram, ar 16 punktiem pret dīlera 6 tas apstājas, ja vilkšana vidēji zaudētu vairāk par apstāšanos. Varbūtības pārrēķina, kad turnīrs botam prasa nākamo gājienu. Viena aprēķina ietvaros izmanto nemainīgu neredzēto kāršu sadalījumu, tāpēc modelis ir aptuvens.
