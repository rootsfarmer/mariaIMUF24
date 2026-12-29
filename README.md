# mariaIMUF24

![mariaIMUF24](docs/logo.png)

Programma libero e gratuito per calcolare l'**IMU** e le righe del modello **F24** (acconto e saldo),
per Windows e Linux. Pensato per CAF, studi e cittadini. Dedicato a Maria Linciano.

> Versione 0.6.0, in collaudo. Controllare dati, aliquote e scadenze prima di pagare.

## Cosa fa

- Calcola l'IMU dal 2020 (L. 160/2019) per fabbricati, terreni e aree fabbricabili, con quota,
  mesi di possesso, abitazione principale e pertinenze, comodato ai familiari, canone concordato, immobili
  inagibili o storici, pensionati residenti all'estero, terreni e immobili esenti, fabbricati rurali strumentali e gruppo D diviso tra Stato e Comune.
- Prepara le righe F24 per comune e codice tributo. L'acconto usa l'aliquota dell'anno prima,
  il saldo è a conguaglio.
- Applica le riduzioni per comodato, inagibilità e pensionati esteri **solo se sono confermate tutte le condizioni**
  di legge, elencate a una a una.
- **Ravvedimento**: dal giorno del pagamento calcola sanzione ridotta e interessi, tiene conto di quanto è già
  stato versato e degli eredi, che pagano solo gli interessi.
- **Stampa l'F24 semplificato in PDF** sul modello ufficiale, con le due copie, pronto da firmare e pagare
  in banca, posta o tabaccheria.
- **Prospetto in PDF per il cliente**: immobili, imposta di ognuno, quanto pagare ed entro quando, con l'intestazione dello studio.
- **Compila qualsiasi F24 ordinario, semplificato o ELIDE** sui modelli ufficiali: tributi erariali, INPS, regioni, tributi locali,
  INAIL, atti privati, affitti. Si riempie il modello a video, con i totali automatici, oppure lo prepara un'IA.
- **Non inventa le aliquote**: se manca la delibera il calcolo si ferma e lo dice.
- Legge i vecchi file `.amn` del sito amministrazionicomunali.it, senza modificarli.
- Salva i calcoli nuovi anche in `.amn`: si riaprono qui e sul sito, con «Carica File».
- Contiene le aliquote 2025 e 2026 di 25 comuni, quasi tutti del Salento, ognuna con la sua delibera.
- **Archivio dei clienti**: una cartella per cliente, ricerca per nome o codice fiscale, passaggio
  all'anno nuovo, ogni calcolo e ogni F24 conservati.
- **Finestra** con cinque schede: Clienti, Calcolo, Aliquote, F24, Altri F24.
- Può essere usato direttamente da un'IA, con risultati anonimi in modo predefinito.
- Non si collega a internet e non raccoglie dati.

Non fa ancora: la dichiarazione IMU e le regole di Trento, Bolzano e Friuli Venezia Giulia. Vedi [docs/PIANO.md](docs/PIANO.md).

## Installazione

**Windows, senza Python**: scaricare il file `.msi` dalle
[versioni pubblicate](https://github.com/rootsfarmer/mariaIMUF24/releases/latest) e aprirlo. Si installa per il solo utente, senza essere
amministratore, con le icone sul desktop e nel menu Start. Una versione nuova sostituisce la vecchia. Togliendo il
programma l'archivio dei clienti resta dov'è. Il file si crea con [installatore/crea_msi.py](installatore/crea_msi.py).

**Dal codice**, su Windows e Linux: serve Python 3.11 o successivo. Dalla cartella del programma, su Windows:

```
py -m venv .venv
.venv\Scripts\python -m pip install -e ".[pdf,gui]"
```

Su Linux (su Ubuntu serve anche il pacchetto `python3-venv`):

```
python3 -m venv ~/venv-mariaimuf24
~/venv-mariaimuf24/bin/python -m pip install -e ".[pdf,gui]"
```

`pdf` serve per stampare l'F24, `gui` per la finestra. Senza, il resto funziona dal terminale.

## Uso

Su Windows doppio clic su `avvia_mariaimuf24.bat`, su Linux `bash avvia_mariaimuf24.sh`: si apre la finestra,
oppure un menu nel terminale se la finestra non è installata.

1. **Clienti**: premere «Importa i vecchi file .amn…». La prima volta il programma propone una cartella nuova per
   l'archivio, separata dai vecchi file. Oppure creare un cliente. «Prepara il 2027» crea il caso dell'anno dal calcolo più recente.
   **«Rifai tutti per il 2027…»** lo fa per tutti i clienti insieme, dalla cartella dei vecchi calcoli: si sceglie da quale anno
   partire e alla fine compare l'elenco con acconto, saldo e cose da controllare. I vecchi file non si toccano e chi ha già il
   caso nuovo resta com'è: si può ripetere quando escono le aliquote.
2. **Calcolo**: controllare le note, gli immobili e il contribuente. Il totale si aggiorna mentre si scrive.
3. **Aliquote**: aggiungere una volta l'aliquota di un comune, con la delibera. Vale per tutti i clienti.
4. **F24**: scegliere acconto, saldo o tutto insieme e il giorno del pagamento, poi creare il PDF. Dopo la scadenza il
   ravvedimento si aggiunge da solo. Se una parte è già pagata, scriverla nella colonna «Già versato».
   **Prospetto per il cliente** crea il PDF da dargli. La prima volta chiede l'intestazione dello studio, che resta solo su questo
   computer: si cambia nella scheda Clienti.
5. **Altri F24**: scegliere ordinario, semplificato o ELIDE e riempire il modello come sulla carta. A destra compaiono la
   spiegazione della casella, il totale e che cosa controllare. Il PDF va nella cartella del cliente, con un file per riaprirlo.

Dal terminale:

```
mariaimuf24 calcola esempi/casa_e_terreno.toml
mariaimuf24 calcola caso.toml --salva calcolo.json      # conserva il calcolo completo
mariaimuf24 f24 caso.toml --rata acconto                # crea il PDF accanto al caso (o saldo, o unica)
mariaimuf24 f24 caso.toml --rata acconto --pagamento 10/07/2027     # in ritardo, con il ravvedimento
mariaimuf24 f24 caso.toml --rata saldo --modello ordinario          # l'IMU sul modello ordinario
mariaimuf24 modello-f24 elide -o affitto.toml           # file da riempire: ordinario, semplificato o elide
mariaimuf24 compila-f24 affitto.toml --controlla        # solo controlli e totali
mariaimuf24 compila-f24 affitto.toml                    # crea il PDF
mariaimuf24 ravvedimento 250,00 16/06/2026 --pagamento 28/12/2026   # su un importo qualsiasi
mariaimuf24 calcola caso.toml --json --anonimo          # senza nome né descrizioni
mariaimuf24 importa vecchio.amn -o caso.toml --anno 2027
mariaimuf24 salva-amn caso.toml -o nuovo.amn            # calcolo da riaprire qui o sul vecchio sito
mariaimuf24 clienti scegli CARTELLA                     # dove tenere l'archivio, una volta sola
mariaimuf24 clienti importa CARTELLA_VECCHI_AMN         # copia ogni .amn nella cartella del suo cliente
mariaimuf24 clienti cerca rossi
mariaimuf24 clienti anno-nuovo 2027 rossi mario
mariaimuf24 clienti rifai-tutti 2027 --da VECCHI_CALCOLI [--dal 2025] [--senza-amn]
mariaimuf24 verifica-archivio CARTELLA                  # ricalcola i .amn e conta le differenze
```

Un caso è un file di testo: vedi gli [esempi](esempi). I file già presenti non vengono mai sovrascritti.
**I casi contengono dati personali**: tenerli fuori dalla cartella del programma, con copie di sicurezza.

Con `--anno` si riportano gli immobili di un vecchio file a un anno nuovo. Le vecchie aliquote non si
portano dietro e le note elencano che cosa controllare. Il vecchio sito non distingueva A/2 da A/3 e
simili: la categoria va completata.

## Archivio dei clienti

Una cartella per cliente, con file che si aprono anche senza il programma: `2027.toml` è il caso, poi i calcoli
in `.json`, gli F24 in `.pdf` e le copie dei vecchi `.amn`. Quando si salva un caso, la versione di prima resta in
`versioni`. Il programma non cancella niente. Se due computer modificano lo stesso caso, il secondo viene avvisato e
non sovrascrive. L'archivio contiene dati personali: tenerlo fuori dalla cartella del programma, con copie di sicurezza.

Con l'anno nuovo si riportano solo gli immobili ancora posseduti a fine anno. L'aliquota scritta a mano nel caso
diventa quella dell'acconto. Le note dicono che cosa verificare.

## F24

Servono almeno codice fiscale e cognome in `[contribuente]`. Con più di 10 righe si creano più fogli,
ognuno un F24 da pagare. Se firma un erede, un tutore o un curatore si aggiungono `coobbligato` (il suo codice
fiscale) e `codice_coobbligato` (07, 02 o 03). Restano vuoti, da scrivere a mano se servono: firma, IBAN e
identificativo operazione. La rateazione resta vuota, come indicano le avvertenze ufficiali per l'IMU.

## Altri F24

Il programma controlla codici fiscali, formato dei codici, periodi e rateazioni, fa i totali di ogni sezione e il saldo. Non conosce tutti
i codici tributo: quello giusto si prende dalla comunicazione ricevuta o dalle
tabelle dell'Agenzia delle Entrate.
Contiene i codici per gli affitti (ELIDE, 1500-1510 e A135-A138), per gli atti privati (Erario, 1550-1554) e per l'IMU.

- Ordinario ed ELIDE: tre pagine, due per la banca e una per chi paga. Va scritto anche il domicilio fiscale.
- ELIDE, affitti: serve il codice del contratto, 17 caratteri. Se manca si scrive `ufficio/anno/serie/numero`, per esempio
  `TMD/2013/3/10725`, e il programma lo compone. L'altra parte del contratto si indica come coobbligato, codice 63.
- Con crediti in compensazione, o se chi paga ha partita IVA, il modello di carta non vale: serve un canale telematico. Il
  programma lo ricorda e non invia niente.
- **Scadenza**: se la si indica, viene scritta in piccolo in alto, come promemoria. Per l'IMU la mette il programma, con
  `--scadenza` o la casella «Scrivi la scadenza in alto».
- Con troppe righe si creano più F24, ma mai se ci sono crediti: come dividerli va deciso a mano.

## Ravvedimento

Senza `--pagamento` vale il giorno di oggi. Sanzione e interessi si sommano all'imposta, nella stessa riga e con lo
stesso codice, e la casella «ravv.» viene barrata. Se acconto e saldo sono in ritardo si creano due righe, perché i
giorni sono diversi. Gli importi già pagati si scrivono nel caso:

```
[[versamenti]]
rata = "acconto"
comune = "F604"
tributo = "3918"
importo = 200.00
```

Con `--erede` si calcolano solo gli interessi (art. 8 D.Lgs. 472/1997). Con `--schema-di-atto` la sanzione è un sesto, per
chi ha già ricevuto lo schema di atto. Il ravvedimento non è possibile se il Comune ha già contestato la violazione.

## Aliquote dei comuni

Una tabella per comune in [src/mariaimuf24/dati/aliquote](src/mariaimuf24/dati/aliquote), con il codice
catastale come nome del file, le aliquote in per mille e la delibera di ogni anno. Le proprie tabelle
si possono tenere in un'altra cartella, con `--aliquote CARTELLA`; quelle inserite nella finestra stanno in `_aliquote`
dentro l'archivio dei clienti. Per lo stesso anno hanno la precedenza. In alternativa si scrivono
`aliquota` e `aliquota_acconto` nel caso.

Se la delibera dell'anno non c'è ancora, il saldo è calcolato con l'aliquota dell'anno prima e
segnalato come provvisorio.

## Uso da parte di un'IA

```
pip install -e ".[mcp,pdf]"
claude mcp add mariaimuf24 -- mariaimuf24-mcp
```

Strumenti: `calcola_imu`, `stampa_f24`, `prospetto_cliente`, `guida_f24`, `compila_f24`, `importa_amn`, `salva_amn`, `cerca_cliente`, `prepara_anno` e `prepara_tutti`. Il calcolo avviene sul
computer. All'IA arrivano comune, categorie, quote e importi, non i dati del contribuente né le descrizioni, salvo
richiesta con `anonimo=False`. Fanno eccezione gli ultimi due: mostrano il nome del cliente cercato e i suoi file.

Per un F24 qualsiasi l'IA legge `guida_f24`, poi chiama `compila_f24` con i campi del modello. Con `cliente` i dati anagrafici si prendono
dall'archivio senza passare dall'IA. Accanto al PDF resta un file `.toml` che si riapre in «Altri F24» e si corregge a mano.

## Regole di calcolo

Le regole sono in [norme.toml](src/mariaimuf24/dati/norme.toml), ognuna con la fonte. La rendita rivalutata
non si arrotonda. L'imposta di ogni immobile si arrotonda al centesimo e ogni riga F24 all'euro:
fino a 49 centesimi per difetto, da 50 per eccesso (art. 1, c. 166, L. 296/2006).

## Sostieni e contribuisci

Il programma è gratuito e resta gratuito. Donazioni libere con PayPal:
[paypal.me/dentexita](https://www.paypal.me/dentexita). Per segnalazioni e proposte leggere
[CONTRIBUTING.md](CONTRIBUTING.md): sono utili soprattutto le aliquote dei comuni, con la delibera.

## Autori e licenza

Ideazione e direzione: Riccardo Centonze (vedi [AUTORI.md](AUTORI.md)).
Il programma porta il nome di Maria Linciano, a cui è dedicato. Licenza [GNU GPL-3.0](LICENSE).
