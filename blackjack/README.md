# Blackjack botu turnīrs

Vizuālā turnīra programma ir `tournament.py`. Tā pati atrod visus `bot.py` failus blackjack apakšmapēs. Katram botam jānodrošina
`place_bet(bankroll, history, decks_remaining)` un
`decide_action(hand, dealer_upcard, history, can_double, can_split)` funkcijas,
kā aprakstīts [RULES.md](RULES.md).

Iestatiet partiju skaitu, sākuma žetonus (programmā — čipus), kavu skaitu, kavas jaukšanas slieksni
un automātiskā režīma pauzi. Likmes robežas nav maināmas: saskaņā ar noteikumiem
likmei jābūt no 10 līdz `min(200, bankroll)` žetoniem. Spiediet **Jauns turnīrs**, lai
sāktu manuāli ar pogu **Nākamā partija**, vai **Sākt auto**, lai turpinātu
partijas automātiski. Atzīme **Automātisks dīleris** liek dīlerim vilkt līdz
17 punktiem; ja tā nav atzīmēta, dīleri vada lietotājs ar pogām.

Turnīra notikumu vēsturē var meklēt tekstu, nešķirojot lielos un mazos burtus.
Spiediet **Ctrl+F**, ievadiet meklējamo tekstu un izmantojiet **Iepr.**/**Tālāk**,
lai pārvietotos starp atrastajiem rezultātiem.

Uzvar bots ar lielāko žetonu skaitu pēc norādītā partiju skaita.
Ja bots neatbild 0,5 sekundēs, turnīrs to vairs negaida, ieraksta kļūdu notikumos un
piemēro minimālo likmi vai `STAND`.

## Arturs Rudzitis bots

`arturs_rudzitis/bot.py` izvēlas darbības ar ierobežota dziļuma dinamisko programmēšanu,
atjaunojot kāršu sastāvu pēc katra izvilkuma, un nosaka likmi pēc Hi-Lo patiesā skaita.
Meklēšanas dziļums ierobežots, lai ievērotu 0,5 sekunžu lēmuma limitu.

## Ātrais turnīrs terminālī

`tournament_cli.py` izspēlē turnīru bez loga un pauzēm pēc tiem pašiem noteikumiem (izmanto `tournament.py`
spēles kodu). Ik pēc 2 sekundēm izdrukā partijas numuru un līderus, uzreiz paziņo par izstāšanos un botu kļūdām.
Beigās tabula ar žetoniem, kļūdām un lēnākā izsaukuma laiku.

```bash
python tournament_cli.py                   # 1 turnīrs, 100 partijas
python tournament_cli.py --turniri 20      # 20 turnīri: uzvaras, vidējie žetoni, vidējā vieta
python tournament_cli.py --seed 1          # atkārtojams rezultāts
python tournament_cli.py --lidz-pedejam    # spēlē, līdz paliek viens bots
python tournament_cli.py --help            # visi iestatījumi
```

## Montekarlo metode

### Ideja

Dažreiz varbūtību precīzi aprēķināt ir grūti: pārāk daudz iespēju, kā var nokrist kārtis. Tad var rīkoties kā
cilvēks pie galda, tikai ļoti ātri: **izspēlēt situāciju nejauši tūkstošiem reižu un saskaitīt rezultātus**.

Piemērs: tev ir 16, dīlerim atvērta 6. Cik bieži dīleris pārsniegs 21? Precīzi to var aprēķināt ar kombinatoriku,
bet vieglāk ir 10 000 reižu nejauši izdalīt dīlerim kārtis no atlikušās kurpes un saskaitīt, cik reizes summa
pārsniedza 21. Ja tas notika 4 200 reizes, varbūtība ir ap 42 %.

Nosaukums cēlies no Montekarlo kazino Monako. Metodi 1946. gadā Losalamosā izmantoja Staņislavs Ulams un Džons
fon Neimans: neitronu kustību atomreaktorā aprēķināt precīzi nevarēja, bet simulēt ar datoru varēja. Ulams ideju
ieguva, mēģinot saprast, cik bieži izdodas pasjanss.

### Cik reižu jāsimulē?

Rezultāts ir tikai novērtējums. Kļūda samazinās kā **1 / √N**, kur N ir simulāciju skaits:

| Simulācijas | Aptuvenā kļūda (ja varbūtība ap 50 %) |
|---:|---:|
| 100 | ± 10 procentpunkti |
| 1 000 | ± 3 procentpunkti |
| 10 000 | ± 1 procentpunkts |
| 1 000 000 | ± 0,1 procentpunkts |

Lai kļūda būtu 10 reizes mazāka, vajag 100 reizes vairāk simulāciju. Tāpēc jāizvēlas kompromiss starp precizitāti
un laiku: turnīrā lēmumam ir tikai 0,5 sekundes.

### Kā to izmantot botā

`decide_action` saņem `history` — visas jau redzētās kārtis. Tātad bots zina, **kuras kārtis vēl var būt kurpē**:
4 kavas mīnus redzētās. Ja kurpē palikuši daudzi desmitnieki, dīleris biežāk pārsniedz 21, un labākais lēmums var
mainīties. Montekarlo bots katram iespējamajam gājienam (`STAND`, `HIT`) izspēlē partiju līdz beigām daudzas reizes
un izvēlas gājienu ar lielāko vidējo rezultātu (sagaidāmo vērtību).

```python
import random
from collections import Counter

RANKS = "23456789TJQKA"


def points(rank):
    if rank == "A":
        return 11
    if rank in "TJQK":
        return 10
    return int(rank)


def hand_value(ranks):
    total = sum(points(r) for r in ranks)
    aces = ranks.count("A")
    while total > 21 and aces:      # dūzis 11 → 1, ja pārsniegts 21
        total -= 10
        aces -= 1
    return total


def remaining_shoe(history, decks=4):
    """Kārtis, kas vēl var būt kurpē: visas kārtis mīnus jau redzētās."""
    left = Counter({r: 4 * decks for r in RANKS})
    for card in history:
        left[card[:-1]] -= 1
    return [r for r, n in left.items() for _ in range(n)]


def play_out(my_ranks, dealer_rank, shoe, hit):
    """Viena nejauša izspēle: +1 uzvara, 0 neizšķirts, −1 zaudējums."""
    cards = random.sample(shoe, 12)  # nejaušas kārtis BEZ atlikšanas, kā īstā kurpē
    me = list(my_ranks)
    if hit:                          # vienkāršojums: pēc HIT vairs nevelk
        me.append(cards.pop())
        if hand_value(me) > 21:
            return -1
    dealer = [dealer_rank, cards.pop()]   # dīlera aizklātā kārts
    while hand_value(dealer) < 17:
        dealer.append(cards.pop())
    d, m = hand_value(dealer), hand_value(me)
    if d > 21 or m > d:
        return 1
    return 0 if m == d else -1


def estimate(hand, dealer_upcard, history, hit, n=2000):
    """Vidējais rezultāts n izspēlēs = sagaidāmās vērtības novērtējums."""
    shoe = remaining_shoe(history)
    my_ranks = [c[:-1] for c in hand]
    return sum(play_out(my_ranks, dealer_upcard[:-1], shoe, hit) for _ in range(n)) / n
```

Rezultāti ar 2 000 izspēlēm katram gājienam (kopā ap 0,02 s):

| Tava roka | Dīleris | `STAND` | `HIT` | Labāk |
|---|---|---:|---:|---|
| 10 + 6 = 16 | 6 | −0,13 | −0,43 | stāvēt: dīleris ar 6 bieži pārsniedz 21 |
| 10 + 6 = 16 | 10 | −0,62 | −0,60 | gandrīz vienādi: abi slikti |
| 10 + 2 = 12 | 4 | −0,19 | −0,25 | stāvēt |
| 9 + 2 = 11 | 10 | −0,58 | +0,02 | vilkt: nevar pārsniegt 21 |

Tie sakrīt ar blackjack pamatstratēģiju, bet bots tos atrada pats, neviens tabulu neievadīja. Ja kurpē paliek neparasti
daudz desmitnieku vai mazo kāršu, rezultāti mainās, un bots to ņem vērā.

### Biežākās kļūdas

- **Velk no pilnas kavas.** Jāvelk no atlikušās kurpes (`history` atņemts), citādi zūd visa priekšrocība.
- **Velk ar atlikšanu** (`random.choice` katru reizi). Īstā kurpē viena kārts nevar iznākt divreiz; lieto `random.sample`.
- **Pārāk daudz simulāciju.** 0,5 s limits ir uz lēmumu. Mēri laiku (`time.perf_counter()`) un apstājies laikus;
  lēnākā datorā tas pats kods var būt 2–3 reizes lēnāks.
- **Salīdzina ar pārāk maz simulācijām.** Ja pie 200 simulācijām `STAND` ir −0,20 un `HIT` −0,22, atšķirība 0,02 ir
  daudz mazāka par novērtējuma kļūdu (ap ± 0,13), tātad tā var būt nejauša. Vajag vairāk simulāciju.
- **Aizmirst `DOUBLE` un `SPLIT`.** Tos var simulēt tāpat: `DOUBLE` — viena kārts un divkārša likme, `SPLIT` — divas
  rokas.

## Kur to izmanto praksē

Montekarlo metodi lieto visur, kur iznākums atkarīgs no nejaušības un precīza formula ir pārāk sarežģīta.

| Joma | Ko simulē |
|---|---|
| Ieguldījumi | tūkstošiem iespējamu tirgus scenāriju: cik liels var būt zaudējums sliktākajā 1 % gadījumu |
| Apdrošināšana | vētras, plūdi, ugunsgrēki: cik lieli kopējie zaudējumi var būt gadā un cik naudas jātur rezervē |
| Projektu termiņi | katram uzdevumam ilgums ar nenoteiktību: kāda ir varbūtība pabeigt līdz termiņam |
| Krājumu plānošana | nejaušs pieprasījums: cik preces pasūtīt, lai tās nebeigtos un nepaliktu pāri |
| Laika prognoze | desmitiem nedaudz atšķirīgu modeļa palaidienu: no tiem nāk „lietus varbūtība 70 %” |
| Medicīna | jaunu zāļu izmēģinājumi: cik pacientu vajag, lai efekts būtu ticams |
| Spēļu mākslīgais intelekts | AlphaGo un šaha programmas izspēlē daudzas nejaušas partijas, lai novērtētu gājienu (Monte Carlo Tree Search) |
| Fizika un inženierija | daļiņu kustība, siltuma vadīšana, gaismas atstarošanās datorgrafikā (*ray tracing*) |

Kopīgais: nevis atrast vienu „pareizo” atbildi, bet izspēlēt daudz iespējamu nākotņu un skatīties, kā tās sadalās.
Blackjack bots dara tieši to pašu, tikai ar kārtīm.
