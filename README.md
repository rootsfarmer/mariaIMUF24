# mariaIMUF24

![mariaIMUF24](docs/logo.png)

Programma libero e gratuito per calcolare l'**IMU** e le righe del modello **F24** (acconto e saldo),
per Windows e Linux. Pensato per CAF, studi e cittadini. Dedicato a Maria Linciano.

> Versione 0.2, in collaudo. Controllare dati, aliquote e scadenze prima di pagare.

## Cosa fa

- Calcola l'IMU dal 2020 (L. 160/2019) per fabbricati, terreni e aree fabbricabili, con quota,
  mesi di possesso, abitazione principale e pertinenze, comodato, canone concordato, immobili
  inagibili o storici, fabbricati rurali strumentali e gruppo D diviso tra Stato e Comune.
- Prepara le righe F24 per comune e codice tributo. L'acconto usa l'aliquota dell'anno prima,
  il saldo è a conguaglio.
- **Stampa l'F24 semplificato in PDF** sul modello ufficiale, con le due copie, pronto da firmare e pagare
  in banca, posta o tabaccheria.
- **Non inventa le aliquote**: se manca la delibera il calcolo si ferma e lo dice.
- Legge i vecchi file `.amn` del sito amministrazionicomunali.it, senza modificarli.
- Può essere usato direttamente da un'IA, con risultati anonimi in modo predefinito.
- Non si collega a internet e non raccoglie dati.

Non fa ancora: il ravvedimento, i versamenti già eseguiti, i pensionati
residenti all'estero, le regole di Trento, Bolzano e Friuli Venezia Giulia. Vedi [docs/PIANO.md](docs/PIANO.md).

## Installazione

Serve Python 3.11 o successivo. Dalla cartella del programma, su Windows:

```
py -m venv .venv
.venv\Scripts\python -m pip install -e ".[pdf]"
```

Su Linux (su Ubuntu serve anche il pacchetto `python3-venv`):

```
python3 -m venv ~/venv-mariaimuf24
~/venv-mariaimuf24/bin/python -m pip install -e ".[pdf]"
```

Senza `[pdf]` funziona tutto tranne la stampa dell'F24.

## Uso

Su Windows doppio clic su `avvia_mariaimuf24.bat`, su Linux `bash avvia_mariaimuf24.sh`. Oppure:

```
mariaimuf24 calcola esempi/casa_e_terreno.toml
mariaimuf24 calcola caso.toml --salva calcolo.json      # conserva il calcolo completo
mariaimuf24 f24 caso.toml --rata acconto                # crea il PDF accanto al caso (o saldo, o unica)
mariaimuf24 calcola caso.toml --json --anonimo          # senza nome né descrizioni
mariaimuf24 importa vecchio.amn -o caso.toml --anno 2027
mariaimuf24 verifica-archivio CARTELLA                  # ricalcola i .amn e conta le differenze
```

Un caso è un file di testo: vedi gli [esempi](esempi). I file già presenti non vengono mai sovrascritti.
**I casi contengono dati personali**: tenerli fuori dalla cartella del programma, con copie di sicurezza.

Con `--anno` si riportano gli immobili di un vecchio file a un anno nuovo. Le vecchie aliquote non si
portano dietro e le note elencano che cosa controllare. Il vecchio sito non distingueva A/2 da A/3 e
simili: la categoria va completata.

## F24

Servono almeno codice fiscale e cognome in `[contribuente]`. Con più di 10 righe si creano più fogli,
ognuno un F24 da pagare. Restano vuoti, da scrivere a mano se servono: firma, IBAN, immobili variati,
identificativo operazione, codice fiscale dell'erede o tutore. La rateazione resta vuota, come indicano le
avvertenze ufficiali per l'IMU. Se la scadenza è passata il programma avvisa che serve il ravvedimento.

## Aliquote dei comuni

Una tabella per comune in [src/mariaimuf24/dati/aliquote](src/mariaimuf24/dati/aliquote), con il codice
catastale come nome del file, le aliquote in per mille e la delibera di ogni anno. Le proprie tabelle
si possono tenere in un'altra cartella, con `--aliquote CARTELLA`. In alternativa si scrivono
`aliquota` e `aliquota_acconto` nel caso.

Se la delibera dell'anno non c'è ancora, il saldo è calcolato con l'aliquota dell'anno prima e
segnalato come provvisorio.

## Uso da parte di un'IA

```
pip install -e ".[mcp,pdf]"
claude mcp add mariaimuf24 -- mariaimuf24-mcp
```

Strumenti: `calcola_imu`, `stampa_f24` e `importa_amn`. Il calcolo avviene sul computer. All'IA arrivano comune,
categorie, quote e importi, non i dati del contribuente né le descrizioni, salvo richiesta con
`anonimo=False`.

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
