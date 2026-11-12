# Semestrální práce – FAQ

Tento dokument se průběžně aktualizuje na základě Vašich dotazů …

## Prezentace

V rámci odevzdávání semestrální práce je potřeba:

- Rozumět svému kódu (pokud je to již delší dobu, co jste práci programovali, připomeňte si ho).
- Mít nachystány skripty, které spustí předpřipravené scénáře (minimálně ty, které jsou požadované pro Váš typ úlohy, viz níže). Skript by vždy měl prezentovat správnou funkci a mělo by být přehledně zobrazeno (zalogováno), co se v systému děje.
- Mít skript, který demonstruje funkci se zpožděným node (alespoň 1000 ms).
- Připravte si náčrt topologie, na které budete Vaši práci prezentovat.
- Umět odpovědět na otázky, najít potřebné pasáže v kódu a vysvětlit je:
  - Kde dochází k nějakému rozhodnutí v rámci distribuovanéo algoritmu (pro ME např. kde dojde ke vstupu do kritické sekce) a na základě jakých podmínek.
  - Kde a jak se ošetřuje výpadek komunikace (uzel byl ukončen / zabit).
  - Kde mate ošetřenu synchronizaci vnitřních stavových proměnných (v rámci vícevláknového přístupu).
  - Jak Váš kód reaguje na změnu topologie (kde dojde k úpravě a jaké struktury se při tom mění).
- Stihnout prezentaci do zarezervovaného času. Myslete na kolegy, kteří jdou za Vámi.

## Obecné

Pro testování a odevzdání je potřeba mít implementován mechanismus pro opožďování zpráv (aby se dala simulovat pomalejší linka).

**Co testujeme a co je potřeba mít funkční:**

- Zpoždění zpráv (simulace pomalého komunikačního kanálu – nějaký sleep před posláním zprávy).

**REST API funkce:**

- `setDelay` - nastavení zpoždění komunikace (použití je, že v nastavím zpoždění při odesílání zprávy a poté pošlu zprávu, kterou chci opozdit; pak nastavím zpoždění zpět na 0)

## Topologie

Jednou z částí je tvorba a udržování konzistentní topologie. Je nutné si uvědomit, že topologie vyžadovaná pro implementaci jednoho algoritmu, nemusí být ta stejná, která je pak používaná pro funkci celého systému. Jedná se často o překryvnou/virtuální (overlay) topologii.

Je nutné mít vymyšlený mechanismus, který se postará o opravu topologie v případě výpadku 1 uzlu (v rámci testování semestrální práce nebude docházet k výpadkům více než jednoho uzlu zároveň).

### Časté topologie

- Kruh
- Úplný graf
- Strom
- Obecný graf

**Co testujeme a co je potřeba mít funkční:**

- Z plně funkčního systému (5+ uzlů), zkuste odebírat postupně jednotlivé uzly, až Vám zbyde jen jediný (po každém ustálení topologické konfigurace vyzkoušejte funkčnost). Poté zase postupně přidávejte uzly až jich budete mít 5 (po každém ustálení topologické konfigurace vyzkoušejte funkčnost).

**REST API funkce:**

- `join` - připojení uzlu do topologie
- `leave` - korektní odpojení uzlu z topologie (informuje ostatní o odpojení a korektně opustí/opraví topologii)
- `kill` - nekorektní odpojení (odstřižení komunikace - efekt úmrtí uzlu - implementováno by mělo být jako odpojení komunikačního rozhraní užívaného pro komunikaci mezi uzly)
- `revive` - oživení komunikace (obnovení komunikace s ostatními uzly - obnovení komunikace s ostatními uzly)

kill a revive se používá pro simulaci vypadnutí uzlu (API by mělo stále běžet a fungovat aby bylo možné po kill zavolat revive)

## Algoritmy

### Výlučný přístup

Cílem je kritická sekce a v ní nějaká aktivita (chat – poslání zprávy, sdílená proměnná – přístup k proměnné, …).

- Lamport
- Ricart – Agrawala
- Carvalho – Roucairol
- Suzuki – Kasami

**Co testujeme a co je potřeba mít funkční:**

- Zastavte jeden z uzlů v kritické sekci. Nechte zažádat další 3 uzly a zkontrolujte jak proběhnou následující vstupy do kritické sekce. Jsou uspořádané dle vzniku požadavku? Je to správně?
- Nastavte u jednoho z uzlů pomalejší odesílání zpráv a zkontrolujte funkci předchozího bodu.

**REST API funkce:**

- `enterCS` - vstoupí do kritické sekce (může být vázáno na potřebnou operaci vázající se k funkci práce - změň hodnotu proměnné, pošli zprávu, ...)
- `leaveCS` - opustí kritickou sekci (viz výše)

### Leader Election

Cílem je zvolení vůdce a následné využívání jeho služeb (chat – poslání zprávy, sdílená proměnná – přístup k proměnné, …).

- Basic heartbeat
- Chang – Roberts
- Hirschberg – Sinclair
- Peterson / Dolev – Klave – Rodeh

**Co testujeme a co je potřeba mít funkční:**

- Zahajte volby na 3 uzlech zároveň (nejspíš bude potřeba zpožďovat zprávy, aby se vám povedlo toho dosáhnout). Zkontrolujte funkčnost a správnost volby vůdce.

**REST API funkce:**

- `startElection` - funkce na spuštění voleb (i když to není indikováno z důvodu ztráty leadera)

### Termination Detection

V rámci přípravy na implementaci algoritmu je potřeba nachystat nějakou funkci (jiný algoritmus) u kterého budete testovat, jestli už skončil. Tento algoritmus by měl mít dobře implementovatelnou část, která dokáže rozdělit danou úlohu mezi více uzlu (optimalizační problémy – rozdělení prohledávaného stavového prostoru, …). Jako nejjednodušší volbu lze použít „distribuované čekání“ (vstupem je doba po kterou budou uzly dohromady čekat). V rámci distribuce práce je potřeba mít možnost vzniku cyklů (tzn. uzel přidělí práci jinému uzlu a ten ji přidělí dalšímu a ten zase zpátky prvnímu), také by měl být implementován mechanismu na získání další práce (uzel skončí a zeptá se souseda, jestli ještě nemá nějaký další blok práce).

- Dijkstra –Scholten
- Dijkstra – Feijen – Van Gasteren
- Misra
- Rana

**Co testujeme a co je potřeba mít funkční:**

- V rámci algoritmu pro distribuci práce vytvořte kružnici (uzel tranzitivně poskytuje práci sám sobě).
- Zkontrolujte implementaci dotazu na práci (uzel, když skončí, zeptá se nějakých x dalších uzlů (svých sousedů) jestli pro něj nemají práci) – pokud to v dané situaci dává smysl.

**REST API funkce:**

- `startWork` - úvodní impuls pro start výpočtu

### Consensus

Jako funkce stačí jen jednoduchá práce se sdílenou proměnnou.

- Raft

**Co testujeme a co je potřeba mít funkční:**

- U RAFTu zkuste nasimulovat problém z Fig. 8 z “the Raft paper” (viz https://raft.github.io/). Obecně zkontrolujte, kdy dochází k potvrzování záznamů od leadera.

**REST API funkce:**

- `get` / `set` - práce s proměnnou

### Deadlocks

V rámci přípravy na implementaci algoritmu je potřeba nachystat funkce, které dokáží ovládat nastavení požadavků (u zdrojů – předběžná žádost, žádost, přidělení, uvolnění; u komunikace – čekání na zprávu, příjem zprávy, změna aktivní/pasivní). Samotná žádost musí být prováděna uvnitř kritické sekce (takže součástí je implementace algoritmu kritické sekce, dle vašeho uvážení). Samotná funkce je detekce deadlocku. Když využíváte pro komunikaci některý z messaging systémů, lze jej použít jako koordinátora přístupu ke kritické sekci (jen je potřeba se dobře zamyslet nad tím, kdy uzel pozná, kdy může vstoupit do kritické sekce).

#### Lomet – global

Graf závislostí se dá chápat jako sdílená proměnná, kterou upravujete v rámci kritické sekce.

#### Lomet – local

Pro zjednodušení lze využít každý uzel jako vlastníka odpovídajícího zdroje (jen je pak potřeba vyřešit, co se stane, když uzel vypadne).

#### Chandy – Misra - Hass

**Co testujeme a co je potřeba mít funkční:**

- Postupné vytvoření cyklu v grafu závislostí (alespoň se 4 uzly).

**REST API funkce:**

- `preliminaryRequest` / `request` / `acquire` / `release` - ovládání přístupu ke zdroji
- `waitForMessage` / `receiveMessage` / `setActive` / `setPassive` - ovládání závislostí na zprávách
- `startDetection` - explicitní start detekce uváznutí (pokud není implementováno přímo v rámci ovládání přístupu ke zdroji).

### DHT

Jako funkce stačí jen základní operace nad hashovací tabulkou (put/get).

- Chord
- Kademlia

**Co testujeme a co je potřeba mít funkční:**

- Postupné ukládání hodnot a kontrola jejich distribuce na jednotlivé nody.

**REST API funkce:**

- `get` / `set` - práce s hashovací tabulku - úložiště (key, value)
