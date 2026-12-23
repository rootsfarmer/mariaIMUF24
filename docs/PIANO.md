# Piano di mariaIMUF24

| Versione | Contenuto | Stato |
|---|---|---|
| 0.1 | Motore IMU, righe F24, lettura dei `.amn`, riga di comando, server MCP | fatta, in collaudo |
| 0.2 | **F24 in PDF** sul modello semplificato ufficiale: acconto, saldo, unica soluzione | fatta, in collaudo |
| 0.3 | Archivio dei clienti: ricerca, passaggio all'anno nuovo, calcoli conservati per cliente | prossima |
| 0.4 | Aliquote 2026 e 2027 dei comuni; versamenti già eseguiti e ravvedimento | |
| 0.5 | Finestra **PySide6**: Clienti, Calcolo, Aliquote, F24 | |
| 1.0 | Installatore Windows e pacchetto Linux, dopo il collaudo dell'acconto di giugno 2027 | |

## Decisioni

| Tema | Scelta |
|---|---|
| Linguaggio | Python 3.11+, motore senza dipendenze esterne. pypdf e reportlab solo per la stampa |
| Modello F24 | Semplificato: un foglio con le due copie, 10 righe. L'ordinario serve solo per compensare con INPS o altri enti |
| Conti | Frazioni esatte, arrotondamento solo a fine immobile e a fine riga F24 |
| Dati di legge e aliquote | File TOML con la fonte, mai nel codice |
| Aliquota mancante | Il calcolo si ferma. Mai zero, mai l'aliquota di base in silenzio |
| Dati dei clienti | Solo sul computer, fuori dal repository. Le prove bloccano codici fiscali, email e `.amn` |
| Finestra | Dopo il motore collaudato |
| Entratel | Escluso: chi paga usa banca, posta o tabaccaio |
| Licenza | GPL-3.0-or-later |

## Fonti dell'F24

Scaricate il 23/12/2026 dalle pagine "Modello e istruzioni" dell'Agenzia delle Entrate:
[F24 semplificato](https://www.agenziaentrate.gov.it/portale/schede/pagamenti/f24-semplificato/modello-e-istruzioni-f24-semplificato),
con le sue avvertenze. Il modello vuoto è in `src/mariaimuf24/dati/f24_semplificato.pdf`, senza modifiche.
È l'unico PDF ammesso nel repository: la prova sulla privacy ne controlla l'impronta.

## Da verificare

- Accettazione allo sportello di un F24 stampato dal programma: da provare con il primo pagamento vero.
- Compilazione della detrazione in acconto e saldo: divisa secondo i mesi di ogni semestre.
- Testo vigente della L. 160/2019 su Normattiva: finora è stata letta la versione originaria.
- Norma sullo spostamento delle scadenze che cadono di sabato o domenica.
- Cumulo fra comodato e inagibilità, oggi bloccato.
- Importo minimo sotto il quale non si versa, che dipende dal regolamento comunale.
