# Zadání semestrální práce (originální text z Moodle)

> Doslovná kopie zadání předmětu. Neupravovat – změny a výklad patří do `requirements.md`.
> Poslední úprava na Moodle: neděle 18. ledna 2026, 21:54.

## Společné požadavky

- Programy musí podporovat interaktivní i dávkové řízení (např. přidání a odebrání procesu).
- Je vhodné implementovat nějakou základní verzi CLI (není povinné, pokud je možné využívat API).
- Je nutné implementovat REST API, pomocí kterého lze následně ovládat celý node (operace join, leave, kill, ...)
- Kromě správnosti algoritmu se zaměřte i na prezentaci výsledků.
  - Cílem je aby bylo poznat co Váš program právě dělá.
  - Srozumitelné výpisy logujte na konzoli i do souboru/ů.
  - Výpisy budou opatřeny časovým razítkem logického času.
- Každý uzel bude mít jednoznačnou identifikaci.
  - Doporučená je kombinace IP adresy a portu.
- Je doporučeno mít implementovanou možnost zpožďovat odeslání/příjem zprávy.
  - Vhodné pro generování souběžných situací.

## Možná zadání

### Chatovací program
Program umožnující zasílání zpráv mezi jednotlivými uzly. Zprávy bude vždy možné v rámci celého systému úplně uspořádat (k synchronizaci použijte buď 'vůdce' nebo výlučný přístup v rámci celého systému). Jednotlivé uzly budou implementovat minimálně tyto funkce: pošli/přijmi zprávu, odhlaš se ze systému, skonči bez odhlášení, přihlaš se do systému.

### Sdílená proměnná
Realizujte program pro přístup ke sdílené proměnné. Přístup realizujte buď pomocí 'vůdce' nebo pomocí výlučného přístupu v rámci celého systému. Jednotlivé uzly budou implementovat minimálně tyto funkce: přečti/zapiš proměnnou, odhlaš se ze systému, skonči bez odhlášení, přihlaš se do systému.

### Sdílená paměť
Implementujte program realizující sdílenou paměť. Použijte některý z algoritmů pro práci s distribuovanou pamětí. Jednotlivé uzly budou implementovat minimálně tyto funkce: přečti/zapiš obsah paměti na adrese X, odhlaš se ze systému, skonči bez odhlášení, přihlaš se do systému.

### Detekce zablokování
Implementujte program řešící zablokování (prostředku apriorní/aposteriorní metodou; při komunikaci).

### Distribuovaný výpočet
Implementujte program detekující ukončení distribuovaného výpočtu. Výpočet může být spuštěn na kterémkoliv uzlu, jednotlivé uzly budou schopny práci předávat dál a také budou schopné si o práci zažádat.

Po konzultaci se cvičícím si můžete navrhnout vlastní zadání.

## Specifikace zadání

Zadání algoritmu Vám bude přiděleno na základě losu. O který konkrétně se jedná zjistíte v rámci tabulky na MS Teams, kde bude potřeba následně specifikovat zbývající parametry.

V rámci specifikace je nutné mít unikátní 4 parametry:
- typ problému, který bude úloha řešit (volba vůdce, ukončení výpočtu, …) - bude přiděleno (souvisí s algoritmem)
- implementovaný symetrický algoritmus (Chang-Roberts, Ricart-Agrawala, …) - bude přiděleno
- programovací jazyk a co se bude používat k transportu zpráv (Java RMI, C++ CORBA, Java JMS, Python sockety, …)
- funkcionalita semestrální práce (chat, sdílená proměnná, …)

Tato čtveřice bude unikátní pro každého studenta. Rezervace probíhají v rámci tabulky na MS Teams (případné kolize se řeší losem při kontrole dokumentu ze strany přednášejících/cvičících).

Pozdní specifikace bude penalizována srážkou 10% bodů (+ dalších 10% bodů srážky za každý započatý kalendářní týden, tzn. za třítýdenní zpoždění může být srážka 40%).

## Odevzdávání a prezentace

Funkční úloha musí být odevzdána a odprezentována před zkouškou (nejpozději však do konce zkouškového). Termíny viz hlavní stránka předmětu.

Součástí odevzdávaných materiálů bude:
- Zdrojové kódy s potřebnými knihovnami a návodem/skriptem jak práci zprovoznit.
- Krátká zpráva (1-3 stránky A4) popisující základní funkci (co si pamatují uzly, jak se propojují, jak probíhá obnova topologie, kdy a jak se spouští implementovaný algoritmus, ...) + reaguje na odpovídající doporučení pro Váš typ zadání (viz stránka FAQ). Cílem zprávy je usnadnit a urychlit prezentaci a kontrolu práce.
- Vše bude zabaleno do archivu (zip) a ten bude pojmenován `<username>_<specifikace_prace>.<pripona_archivu>` (např. `macejp1_LE_Ch.Ro_Java.RMI_chat.zip`).

Postup odevzdání:
- Na Moodle byl založen úkol "Semestrální práce - odevzdání". Do tohoto úkolu prosím uložte váš archiv se semestrální prací.
- Pokud máte práci v některém z verzovacích systémů (velmi doporučený postup, např. gitlab.fel.cvut.cz), tak to prosím uveďte do poznámky.
- Čas odevzdání je určován dle odevzdání úkolu v Moodle.

Penalizace za pozdní odevzdání:
| Zpoždění | Srážka |
|---|---|
| 0 – 10 min | −5 % |
| 10 min – 7 dní | −10 % |
| 7 – 12 dní | −60 % |
| 12 – 18 dní | −80 % |
| 18 dní a déle | −100 % |

## Minimální prezentační konfigurace

- 5 uzlů/procesů na 5 fyzických strojích (příp. virtuálech) v případě sdíleného uživatelského disku v různých adresářích.
- v případě omezených zdrojů - 5 uzlů/procesů a 3 fyzické stroje (virtuály - např. hostovací systém + 2x VM)

## Otázky / Odpovědi / Doporučení

Viz Semestrální práce – FAQ (zatím nevloženo, viz `faq.md`).
