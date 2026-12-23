# Come contribuire a mariaIMUF24

Grazie dell'interesse. Il progetto accetta contributi da tutti, ma **ogni modifica viene verificata
e approvata dal responsabile del progetto** (vedi [AUTORI.md](AUTORI.md)) prima di entrare nel
programma. Un calcolo sbagliato danneggia persone reali: la verifica è la regola,
non un segno di sfiducia.

## Modi per contribuire

1. **Segnalare un errore di calcolo**: aprire una issue con il modello "Errore di calcolo".
   Indicare il caso (con dati anonimi), il risultato atteso e la norma o circolare di riferimento.
2. **Aggiornare una tabella normativa** (moltiplicatori, codici tributo, aliquote dei comuni): modificare il file
   in `src/mariaimuf24/dati/` indicando **sempre la fonte** (legge, decreto, delibera o risoluzione).
3. **Scrivere codice**: prima aprire una issue per concordare la modifica, poi la pull request.

## Regole per le pull request

- Una modifica per pull request, piccola e leggibile.
- Ogni valore normativo con la sua fonte; nessun numero "magico" nel codice.
- Ogni nuova regola di calcolo con almeno un test in `tests/`, calcolato a mano e spiegato nei commenti.
- Codice semplice e commentato in italiano: deve poterlo capire chi conosce i tributi locali,
  anche senza essere un programmatore.
- **Mai dati reali di clienti**: niente nomi, codici fiscali, visure. Solo dati inventati.
- Niente materiale di software commerciali (manuali, schermate, tabelle copiate).
- I test devono passare: `python -m pytest`.

## Come vengono verificate

1. I test automatici girano su Windows e Linux a ogni pull request.
2. Il responsabile controlla la norma citata e ricalcola a campione il risultato.
3. Solo dopo la sua approvazione la modifica viene unita. Può chiedere correzioni o rifiutarla.

Chi contribuisce con una modifica accettata viene aggiunto in [AUTORI.md](AUTORI.md).
Contribuendo si accetta che il proprio contributo sia distribuito con licenza GPL-3.0.

## Preparare l'ambiente

```
python -m venv .venv
.venv\Scripts\activate          # Windows (Linux: source .venv/bin/activate)
pip install -e ".[test]"
python -m pytest
```
