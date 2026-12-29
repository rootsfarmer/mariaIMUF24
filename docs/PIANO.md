# Piano di mariaIMUF24

| Versione | Contenuto | Stato |
|---|---|---|
| 0.1 | Motore IMU, righe F24, lettura dei `.amn`, riga di comando, server MCP | fatta, in collaudo |
| 0.2 | **F24 in PDF** sul modello semplificato ufficiale: acconto, saldo, unica soluzione | fatta, in collaudo |
| 0.3 | **Archivio dei clienti**: ricerca, anno nuovo, calcoli conservati. **Finestra PySide6**: Clienti, Calcolo, Aliquote, F24. **Ravvedimento**, versamenti già eseguiti, eredi. Condizioni di comodato e inagibilità, pensionati esteri | fatta, in collaudo |
| 0.4 | **Salvataggio in `.amn`**, che il vecchio sito riapre. Aliquote 2025 e 2026 di 25 comuni. Aliquote dell'anno prima caricate con un pulsante | fatta, in collaudo |
| 0.5 | **F24 ordinario, semplificato ed ELIDE** per qualsiasi tributo: scheda «Altri F24», comandi `modello-f24` e `compila-f24`, strumenti `guida_f24` e `compila_f24` per le IA | fatta, in collaudo |
| 0.5.1 | **Anno nuovo per tutti i clienti** con un pulsante, `clienti rifai-tutti` e `prepara_tutti`: elenco finale con importi e cose da controllare | fatta, in collaudo |
| 0.6 | **Prospetto PDF per il cliente**, con l'intestazione dello studio tenuta solo sul computer: scheda F24, comando `prospetto`, strumento `prospetto_cliente`. Codici degli avvisi per atti privati. Correzione: in «Altri F24» le righe di una persona non passano più sotto il nome di un'altra; avviso prima di perdere aliquote o F24 non salvati | fatta, in collaudo |
| 0.6 | Aliquote 2027 dei comuni | quando escono |
| 0.7 | Dichiarazione IMU | da valutare |
| 0.3.1 | Importazione guidata dei `.amn`. Installatore Windows `.msi`, senza Python e senza amministratore | fatta, in collaudo |
| 1.0 | Pacchetto Linux, dopo il collaudo dell'acconto di giugno 2027 | |

## Decisioni

| Tema | Scelta |
|---|---|
| Linguaggio | Python 3.11+, motore senza dipendenze esterne. pypdf e reportlab solo per la stampa |
| Modello F24 | Semplificato: un foglio con le due copie, 10 righe. A scelta l'ordinario |
| Altri F24 | Una sola tabella di misure (`moduli.py`) per stampa e finestra. Una sola forma dei dati per persone, comandi e IA. I codici si controllano nel formato, non si indovinano |
| Conti | Frazioni esatte, arrotondamento solo a fine immobile e a fine riga F24 |
| Riduzioni con condizioni | Comodato, inagibilità, pensionato estero: si applicano solo se ogni condizione è confermata. Con l'anno nuovo si confermano di nuovo |
| Ravvedimento | Automatico quando il giorno del pagamento viene dopo la scadenza. Acconto e saldo su righe separate |
| Interessi | Semplici, giorni effettivi su 365, tasso di ogni anno, un solo arrotondamento finale |
| Dati di legge e aliquote | File TOML con la fonte, mai nel codice |
| Aliquota mancante | Il calcolo si ferma. Mai zero, mai l'aliquota di base in silenzio |
| Aliquota non in tabella | Con l'anno nuovo si riprende per l'acconto quella del vecchio calcolo, solo se è dell'anno prima, con una nota da verificare |
| Dati dei clienti | Solo sul computer, fuori dal repository. Le prove bloccano codici fiscali, email e `.amn` |
| Finestra | PySide6, solo per mostrare: nessuna regola di calcolo. I campi si provano senza schermo |
| Archivio | Cartelle e file leggibili, nessun database. Niente si sovrascrive, le versioni di prima restano |
| File `.amn` scritti | Nel formato del vecchio sito, con una voce in più che conserva i dati che il sito non prevede. Se il sito modifica l'immobile valgono i dati del sito |
| Aliquote particolari | Mai applicate da sole: un avviso le elenca e si scelgono a mano |
| Entratel | Escluso: chi paga usa banca, posta o tabaccaio |
| Licenza | GPL-3.0-or-later |

## Fonti dell'F24

Scaricate il 23/12/2026 dalle pagine "Modello e istruzioni" dell'Agenzia delle Entrate:
[F24 semplificato](https://www.agenziaentrate.gov.it/portale/schede/pagamenti/f24-semplificato/modello-e-istruzioni-f24-semplificato),
con le sue avvertenze. Il 29/12/2026
[F24 ordinario](https://www.agenziaentrate.gov.it/portale/schede/pagamenti/f24/modello-e-istruzioni-f24) ed
[F24 ELIDE](https://www.agenziaentrate.gov.it/portale/schede/pagamenti/f24-elementi-identificativi-f24elide/modello-e-istruzioni-f24elide), con le avvertenze.
I tre modelli vuoti sono in `src/mariaimuf24/dati/f24_*.pdf`, senza modifiche; le immagini `f24_*.png` della finestra vengono da lì.
Sono gli unici PDF ammessi nel repository: la prova sulla privacy ne controlla l'impronta.

Codici in `dati/f24.toml`, letti sui documenti dell'Agenzia:
- affitti con ELIDE: Risoluzione 14/E del 24/01/2014;
- atti privati con ordinario o semplificato, sezione Erario:
  [Risoluzione 9/E del 20/02/2020](https://www.agenziaentrate.gov.it/portale/documents/20143/2350628/RISOLUZIONE+F24+ATTI+PRIVATI.pdf/baed4898-952c-96e8-a26b-3e1bc63f4634);
- codici identificativi del secondo codice fiscale: tabella dell'08/10/2025; tipi dell'ELIDE: tabella del 2016;
- chi può usare la carta: [Come effettuare i versamenti](https://www.agenziaentrate.gov.it/portale/schede/pagamenti/f24/come-effettuare-versamenti-f24).

## Norme lette su Normattiva il 28/12/2026

- [L. 160/2019, art. 1](https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:legge:2019-12-27;160~art1!vig=), commi 740-767:
  i commi del calcolo sono uguali nel testo vigente oggi e in quello dal 01/01/2027. Cambiano la dichiarazione, solo
  telematica (c. 768-bis), e le sanzioni per omessa o infedele dichiarazione (c. 775), con il D.Lgs. 147/2026.
- Scadenza di sabato o in un giorno festivo: primo giorno lavorativo successivo. Fino al 2026 art. 18, c. 1, D.Lgs. 241/1997;
  dal 01/01/2027 art. 8, c. 1, del testo unico D.Lgs. 33/2025, applicabile da quella data (art. 243).
- Senza prospetto delle aliquote pubblicato entro il 28 ottobre valgono le aliquote dell'anno prima. Quelle di base valgono solo
  se il comune non ha mai pubblicato un prospetto dal 2025 (MEF, "Indicazioni per il versamento della seconda rata IMU 2026").
- Ravvedimento: art. 13 D.Lgs. 471/1997 (sanzione) e art. 13 D.Lgs. 472/1997 (riduzioni); dal 01/01/2027 gli stessi testi sono
  negli artt. 38 e 14 del testo unico D.Lgs. 173/2024. Eredi: art. 8 D.Lgs. 472/1997. Per le scadenze prima del 01/09/2024
  valgono le misure vecchie (art. 5 D.Lgs. 87/2024). Interessi legali: art. 1284 c.c., un decreto per anno.
- Pensionati esteri: art. 1, c. 48, L. 178/2020; per il 2022 art. 1, c. 743, L. 234/2021. Immobili occupati: art. 1, c. 81, L. 197/2022.

## Confronto con amministrazionicomunali.it

Il 28/12/2026, su cinque ravvedimenti inventati con scadenze dal 2023 al 2026, il totale da pagare è uguale in tutti. In due
casi cambiano dei centesimi: il sito arrotonda la percentuale della sanzione e conta 365 giorni per il 2024, che ne ha 366.

Il 29/12/2026 il sito ha aperto due file `.amn` scritti dal programma con dati inventati: 1 e 20 immobili, quasi tutte le
categorie. Importi, categorie, accenti e righe F24 uguali. Il sito arrotonda la quota a due decimali (1/3 = 33,33%): se si
ricalcola lì un immobile può cambiare qualche centesimo.

## Da verificare

- File `.amn` salvato dal sito dopo aver modificato un calcolo nato qui: da provare. Tre codici del formato sono ancora
  sconosciuti, perché non compaiono in nessun vecchio file: servono per alcuni testi con la «k» minuscola o con simboli.
- Porto Cesareo 2026: aliquota del comodato previsto dalla legge (6,82 o 6,6 per mille), da chiedere al comune.

- Accettazione allo sportello di un F24 stampato dal programma: da provare con il primo pagamento vero, per ognuno dei tre modelli.
- Lunghezza di alcuni codici INPS, INAIL e altri enti: presa dai limiti del vecchio sito, non da una fonte ufficiale.
- Compilazione della detrazione in acconto e saldo: divisa secondo i mesi di ogni semestre.
- Cumulo fra comodato e immobile storico, oggi bloccato. Comodato e inagibilità si escludono: la casa deve essere abitata
  nel primo caso e non usata nel secondo (c. 747).
- Quota di un'altra abitazione posseduta da chi dà la casa in comodato: il programma la conta come altra abitazione. Il 29/12/2026
  nessuna fonte ufficiale trovata, né su questo né sul cumulo con l'immobile storico.
- Importo minimo sotto il quale non si versa: lo fissa ogni comune (art. 123, c. 6, D.Lgs. 33/2025, che dal 2027 sostituisce l'art. 25
  L. 289/2002; testo letto su miolegale.it, da rileggere su Normattiva). Il programma avvisa e non toglie niente. Regolamenti da leggere.
- Legge di bilancio 2027: testo ufficiale da leggere per eventuali modifiche all'IMU.
