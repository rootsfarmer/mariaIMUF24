"""Riga di comando: importa, calcola, salva-amn, f24, prospetto, modello-f24, compila-f24, ravvedimento, clienti, verifica-archivio."""
from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path

from . import DEDICA, NOME, __version__
from .amn import caso_da_amn, confronta, leggi_amn
from .amn_scrivi import in_amn
from .archivio import (aliquote_dello_studio, anno_nuovo, apri_archivio, archivio_scelto, cerca_clienti, con_contribuente, conserva_amn,
                       conserva_calcolo, conserva_f24, conserva_modulo, conserva_prospetto, e_in_archivio, importa_archivio, ricorda_studio,
                       scegli_archivio, studio_ricordato)
from .calcolo import calcola
from .campi import data, numero
from .caso import in_toml, leggi_caso, scrivi_nuovo
from .compila import compila, leggi_modulo, modello_vuoto, riassunto, scrivi_modello
from .errori import ErroreCaso, descrizione
from .blocco import rifai_per_anno, riassunto_blocco
from .prospetto import scrivi_prospetto
from .f24 import RATE, note_di_stampa, scadenza_di, scrivi_f24
from .moduli import MODELLI
from .ravvedimento import Pagamento, ravvedi
from .resoconto import AVVERTENZA, LINK_DONAZIONI, euro, in_json, in_testo, prospetto


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mariaimuf24", description=f"{NOME}: IMU e righe F24. Programma {DEDICA}.",
                                epilog=f"Programma gratuito. Per sostenerlo: {LINK_DONAZIONI}")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    s = p.add_subparsers(dest="comando", required=True)

    i = s.add_parser("importa", help="trasforma un vecchio file .amn in un caso TOML da controllare")
    i.add_argument("amn")
    i.add_argument("-o", "--uscita", help="nuovo file TOML, mai sovrascritto (altrimenti a video)")
    i.add_argument("--anno", type=int, help="riporta gli immobili a questo anno, senza le vecchie aliquote")

    c = s.add_parser("calcola", help="calcola l'IMU e le righe dell'F24 di un caso TOML")
    c.add_argument("caso")
    c.add_argument("--json", action="store_true", help="risultato in JSON")
    c.add_argument("--anonimo", action="store_true", help="senza dati del contribuente e descrizioni")
    c.add_argument("--aliquote", metavar="CARTELLA", help="cartella con le proprie tabelle dei comuni")
    c.add_argument("--salva", metavar="FILE", help="salva il risultato completo in un nuovo file JSON")

    w = s.add_parser("salva-amn", help="salva un caso TOML nel formato .amn, da riaprire anche sul vecchio sito")
    w.add_argument("caso")
    w.add_argument("-o", "--uscita", help="nuovo file .amn, mai sovrascritto (altrimenti accanto al caso)")
    w.add_argument("--aliquote", metavar="CARTELLA", help="cartella con le proprie tabelle dei comuni")

    f = s.add_parser("f24", help="stampa in PDF il modello F24 dell'IMU di un caso TOML")
    f.add_argument("caso")
    f.add_argument("--rata", choices=RATE, required=True, help="unica: acconto e saldo insieme")
    f.add_argument("--variati", action="store_true", help="barra la casella «immobili variati»")
    f.add_argument("--modello", choices=("semplificato", "ordinario"), default="semplificato")
    f.add_argument("--scadenza", action="store_true", help="scrive in piccolo in alto entro quando pagare")
    _come_si_paga(f)
    f.add_argument("-o", "--uscita", help="nuovo file PDF, mai sovrascritto (altrimenti accanto al caso)")
    f.add_argument("--aliquote", metavar="CARTELLA", help="cartella con le proprie tabelle dei comuni")

    g = s.add_parser("prospetto", help="crea il PDF da dare al cliente: immobili, imposta, quanto pagare ed entro quando")
    g.add_argument("caso")
    g.add_argument("--rata", choices=RATE, help="aggiunge il conto di questo versamento, se è in ritardo o già pagato in parte")
    _come_si_paga(g)
    g.add_argument("-o", "--uscita", help="nuovo file PDF, mai sovrascritto (altrimenti accanto al caso)")
    g.add_argument("--aliquote", metavar="CARTELLA", help="cartella con le proprie tabelle dei comuni")

    m = s.add_parser("modello-f24", help="crea un file da riempire per un F24 qualsiasi, con la spiegazione dei campi")
    m.add_argument("modello", choices=MODELLI)
    m.add_argument("-o", "--uscita", help="nuovo file TOML, mai sovrascritto (altrimenti a video)")

    m = s.add_parser("compila-f24", help="controlla un F24 ordinario, semplificato o ELIDE riempito e lo stampa in PDF")
    m.add_argument("file", help="file TOML creato con modello-f24")
    m.add_argument("-o", "--uscita", help="nuovo file PDF, mai sovrascritto (altrimenti accanto al file)")
    m.add_argument("--cliente", metavar="NOME", help="prende i dati della persona dall'archivio e salva nella sua cartella")
    m.add_argument("--scadenza", type=data, metavar="GG/MM/AAAA", help="la scrive in piccolo in alto, come promemoria")
    m.add_argument("--controlla", action="store_true", help="solo controlli e totali, senza PDF")

    x = s.add_parser("ravvedimento", help="sanzione e interessi su un importo qualsiasi, senza un caso")
    x.add_argument("importo", type=numero, help="imposta non versata, es. 250,00")
    x.add_argument("scadenza", type=data, help="giorno della scadenza, es. 16/06/2026")
    _come_si_paga(x)

    k = s.add_parser("clienti", help="archivio dei clienti: cartella, ricerca, vecchi .amn, anno nuovo")
    k.add_argument("--archivio", metavar="CARTELLA", help="cartella dei clienti (altrimenti quella ricordata)")
    azioni = k.add_subparsers(dest="azione", required=True)
    x = azioni.add_parser("scegli", help="ricorda su questo computer la cartella dei clienti")
    x.add_argument("cartella")
    x = azioni.add_parser("intestazione", help="ricorda su questo computer l'intestazione dello studio per i prospetti")
    x.add_argument("righe", nargs="+", help="una riga per ogni parte tra virgolette")
    x = azioni.add_parser("cerca", help="elenca i clienti e i loro file")
    x.add_argument("testo", nargs="*")
    x = azioni.add_parser("importa", help="copia tutti i vecchi .amn nelle cartelle dei clienti")
    x.add_argument("origine")
    x.add_argument("--elenco", action="store_true", help="mostra i file non leggibili (dati personali)")
    x = azioni.add_parser("anno-nuovo", help="prepara il caso di un anno dal calcolo più recente del cliente")
    x.add_argument("anno", type=int)
    x.add_argument("testo", nargs="+", help="nome o codice fiscale, deve indicare un solo cliente")

    x = azioni.add_parser("rifai-tutti", help="prepara il caso di un anno per tutti i clienti insieme")
    x.add_argument("anno", type=int)
    x.add_argument("--da", metavar="CARTELLA", help="cartella dei vecchi .amn, solo letta (altrimenti solo l'archivio)")
    x.add_argument("--dal", type=int, metavar="ANNO", help="chi ha un calcolo da questo anno in poi (altrimenti l'anno prima)")
    x.add_argument("--senza-amn", action="store_true", help="non crea i file .amn per il vecchio sito")

    v = s.add_parser("verifica-archivio", help="ricalcola tutti i .amn di una cartella e conta le differenze")
    v.add_argument("cartella")
    v.add_argument("--elenco", action="store_true", help="mostra anche i nomi dei file con differenze (dati personali)")
    return p


def _come_si_paga(p) -> None:
    p.add_argument("--pagamento", type=data, default=date.today(), metavar="GG/MM/AAAA",
                   help="giorno del pagamento, altrimenti oggi. Dopo la scadenza si aggiunge il ravvedimento")
    p.add_argument("--erede", action="store_true", help="paga un erede: solo interessi, nessuna sanzione")
    p.add_argument("--schema-di-atto", action="store_true", help="il Comune ha già mandato lo schema di atto")


def main(argv: list[str] | None = None) -> int:
    for flusso in (sys.stdout, sys.stderr):
        if hasattr(flusso, "reconfigure"):
            flusso.reconfigure(encoding="utf-8")
    a = _parser().parse_args(argv)
    try:
        return {"importa": _importa, "calcola": _calcola, "salva-amn": _salva_amn, "f24": _f24, "prospetto": _prospetto,
                "modello-f24": _modello_f24, "compila-f24": _compila_f24, "ravvedimento": _ravvedimento, "clienti": _clienti, "verifica-archivio": _verifica}[a.comando](a)
    except (OSError, ValueError) as errore:
        print(f"Errore: {descrizione(errore, getattr(a, 'anonimo', False))}", file=sys.stderr)
        return 2


def _importa(a) -> int:
    dati, note = caso_da_amn(leggi_amn(a.amn), a.anno)
    testo = in_toml(dati, note)
    if a.uscita is None:
        print(testo, end="")
        return 0
    scrivi_nuovo(a.uscita, testo)
    print(f"Caso salvato in {a.uscita}. Controllarlo prima del calcolo.")
    for n in note:
        print(f"- {n}")
    return 0


def _calcola(a) -> int:
    r = calcola(leggi_caso(a.caso), a.aliquote or aliquote_dello_studio())
    if a.salva:
        scrivi_nuovo(a.salva, in_json(r) + "\n")
    elif e_in_archivio(a.caso, archivio_scelto()):
        conserva_calcolo(Path(a.caso).parent, r)
    print(in_json(r, a.anonimo) if a.json else in_testo(r, a.anonimo))
    return 0


def _salva_amn(a) -> int:
    r = calcola(leggi_caso(a.caso), a.aliquote or aliquote_dello_studio())
    caso = Path(a.caso)
    if a.uscita is None and e_in_archivio(caso, archivio_scelto()):
        uscita, note = conserva_amn(caso.parent, r)
    else:
        uscita = a.uscita or caso.with_name(f"{caso.stem}_IMU_{r.caso.anno}.amn")
        contenuto, note = in_amn(r)
        scrivi_nuovo(uscita, contenuto)
    print(f"Calcolo salvato in {uscita}")
    for n in [*r.avvisi, *note]:
        print(f"- {n}")
    return 0


def _ravvedimento(a) -> int:
    x = ravvedi(a.importo, a.scadenza, a.pagamento, a.erede, a.schema_di_atto)
    print(f"Giorni di ritardo: {x.giorni}\nImposta: {euro(a.importo)}\nSanzione: {euro(x.sanzione)}\n"
          f"Interessi: {euro(x.interessi)}\nTotale: {euro(a.importo + x.sanzione + x.interessi)}")
    return 0


def _f24(a) -> int:
    come = Pagamento(a.pagamento, a.erede, a.schema_di_atto, a.variati)
    r = calcola(leggi_caso(a.caso), a.aliquote or aliquote_dello_studio())
    caso, entro = Path(a.caso), scadenza_di(r, a.rata, come) if a.scadenza else None
    if a.uscita is None and e_in_archivio(caso, archivio_scelto()):
        uscita, fogli = conserva_f24(caso.parent, r, a.rata, come, a.modello, entro)
    else:
        uscita = a.uscita or caso.with_name(f"{caso.stem}_F24_{r.caso.anno}_{a.rata}.pdf")
        fogli = scrivi_f24(r, a.rata, uscita, come, a.modello, entro)
    print(f"F24 salvato in {uscita}" + (f": {fogli} fogli, da pagare tutti." if fogli > 1 else "."))
    print(f"\n{prospetto(r, a.rata, come)}\n\nDA CONTROLLARE")
    for n in note_di_stampa(r, a.rata, come):
        print(f"- {n}")
    print(f"\n{AVVERTENZA}")
    return 0


def _prospetto(a) -> int:
    come = Pagamento(a.pagamento, a.erede, a.schema_di_atto)
    r = calcola(leggi_caso(a.caso), a.aliquote or aliquote_dello_studio())
    caso = Path(a.caso)
    if a.uscita is None and e_in_archivio(caso, archivio_scelto()):
        uscita = conserva_prospetto(caso.parent, r, a.rata, come)
    else:
        uscita = a.uscita or caso.with_name(f"{caso.stem}_prospetto_{r.caso.anno}.pdf")
        scrivi_prospetto(r, uscita, studio_ricordato() or "", a.rata, come)
    print(f"Prospetto salvato in {uscita}.")
    if r.avvisi:
        print("\nDA CONTROLLARE PRIMA DI DARLO AL CLIENTE", *(f"- {n}" for n in r.avvisi), sep="\n")
    return 0


def _modello_f24(a) -> int:
    testo = modello_vuoto(a.modello)
    if a.uscita is None:
        print(testo, end="")
    else:
        scrivi_nuovo(a.uscita, testo)
        print(f"File da riempire: {a.uscita}")
    return 0


def _compila_f24(a) -> int:
    dati, cliente = leggi_modulo(a.file), None
    if a.cliente:
        trovati = cerca_clienti(apri_archivio(), a.cliente)
        if len(trovati) != 1:
            raise ErroreCaso(f"Clienti trovati: {len(trovati)}. Scrivere il nome completo o il codice fiscale.")
        cliente = trovati[0]
        dati = con_contribuente(dati, cliente)
    if a.scadenza:
        dati["scadenza"] = a.scadenza
    c = compila(dati)
    if not a.controlla:
        if cliente and not a.uscita:
            uscita, fogli = conserva_modulo(cliente.cartella, dati)
        else:
            uscita = a.uscita or Path(a.file).with_suffix(".pdf")
            fogli = scrivi_modello(c, uscita)
        print(f"F24 salvato in {uscita}" + (f": {fogli} F24, da pagare tutti." if fogli > 1 else ".") + "\n")
    print(riassunto(c) + "\n\nDA CONTROLLARE")
    for n in c.note:
        print(f"- {n}")
    return 0


def _clienti(a) -> int:
    if a.azione == "scegli":
        print(f"Archivio dei clienti: {scegli_archivio(a.cartella)}")
        return 0
    if a.azione == "intestazione":
        ricorda_studio("\n".join(a.righe))
        print(f"Intestazione dei prospetti:\n{studio_ricordato()}")
        return 0
    archivio = apri_archivio(a.archivio)
    if a.azione == "importa":
        esito = importa_archivio(a.origine, archivio)
        print(f"Copiati {esito.copiati} file, già presenti {esito.presenti}, non leggibili {len(esito.non_letti)}. "
              f"Clienti in archivio: {len(cerca_clienti(archivio))}.")
        if a.elenco:
            print(*(f"- {p}: {motivo}" for p, motivo in esito.non_letti), sep="\n")
        return 0
    if a.azione == "rifai-tutti":
        b = rifai_per_anno(archivio, a.anno, a.dal or a.anno - 1, a.da, not a.senza_amn)
        print(riassunto_blocco(b))
        return 0
    trovati = cerca_clienti(archivio, " ".join(a.testo))
    if a.azione == "cerca":
        for c in trovati:
            print(c.cartella)
            if len(trovati) <= 5:
                print(*(f"    {d.percorso.name}" for d in c.documenti()), sep="\n")
        print(f"Clienti trovati: {len(trovati)}.")
        return 0
    if len(trovati) != 1:
        raise ValueError(f"Clienti trovati: {len(trovati)}. Scrivere il nome completo o il codice fiscale.")
    nuovo, note = anno_nuovo(trovati[0], a.anno)
    print(f"Caso creato: {nuovo}\n\nDA CONTROLLARE")
    print(*(f"- {n}" for n in note), sep="\n")
    return 0


def _verifica(a) -> int:
    """Confronto con gli importi del vecchio sito. Mostra solo conteggi, salvo --elenco."""
    if not Path(a.cartella).is_dir():
        raise FileNotFoundError("La cartella da verificare non esiste.")
    conti, elenco = Counter(), []
    for radice, _, nomi in os.walk(a.cartella):
        for nome in sorted(nomi):
            if not nome.lower().endswith(".amn"):
                continue
            percorso = Path(radice) / nome
            conti["file"] += 1
            try:
                esiti = confronta(leggi_amn(percorso))
            except (OSError, ValueError) as errore:
                conti["file non calcolabili"] += 1
                elenco.append(f"{percorso}: {errore}")
                continue
            for mio, suo in esiti:
                scarto = abs(mio - suo)
                conti["immobili"] += 1
                conti["uguali" if not scarto else "un centesimo" if scarto <= Decimal("0.01") else "diversi"] += 1
                if scarto > Decimal("0.01"):
                    elenco.append(f"{percorso}: ricalcolo {mio}, salvato {suo}")
    for voce in ("file", "file non calcolabili", "immobili", "uguali", "un centesimo", "diversi"):
        print(f"{voce:<22}{conti[voce]:>7}")
    if a.elenco:
        print(*elenco, sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
