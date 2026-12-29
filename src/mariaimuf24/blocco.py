"""Anno nuovo per tutti i clienti insieme: dai calcoli vecchi nasce un caso nuovo per ognuno.

Ogni caso nasce con le stesse regole di `anno_nuovo`. Quelli che ci sono già non si toccano: si ricalcolano soltanto, così
si può ripetere quando arrivano le aliquote nuove. Un cliente con un errore non ferma gli altri.
"""
from __future__ import annotations

import csv
import io
import os
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .amn import leggi_amn
from .archivio import (Cliente, _adesso, _libero, aliquote_dello_studio, anno_nuovo, cerca_clienti, chiave_cliente, conserva_amn,
                       conserva_calcolo, contribuente_del_file, importa_archivio, leggi_dati)
from .calcolo import calcola
from .caso import caso_da_dati, scrivi_nuovo
from .errori import ErroreCaso

NON_CREATO, DA_COMPLETARE, CREATO, PRESENTE = "Non creato", "Da completare", "Creato", "C'era già"
ESITI = (NON_CREATO, DA_COMPLETARE, CREATO, PRESENTE)   # prima quelli che chiedono lavoro


@dataclass
class Rifatto:
    cliente: Cliente
    esito: str
    nuovo: bool = False                  # il file è nato adesso
    percorso: Path | None = None
    acconto: int | None = None
    saldo: int | None = None
    provvisorio: bool = False            # saldo con l'aliquota dell'anno prima
    note: list[str] = field(default_factory=list)


@dataclass
class Blocco:
    anno: int
    righe: list[Rifatto] = field(default_factory=list)
    non_letti: list[tuple[Path, str]] = field(default_factory=list)
    elenco: Path | None = None

    def conta(self) -> Counter:
        return Counter(r.esito for r in self.righe)

    def nuovi(self) -> int:
        return sum(r.nuovo for r in self.righe)


def _ultimo_anno(cliente: Cliente, anno: int) -> int:
    """Anno dell'ultimo calcolo prima di `anno`, oppure 0."""
    return max((d.anno for d in cliente.documenti() if d.tipo in ("caso", "vecchio sito") and d.anno < anno), default=0)


def clienti_per_anno(archivio: Path, anno: int, origine=None, avanza=lambda n: None) -> Counter:
    """Quanti clienti hanno l'ultimo calcolo in ogni anno prima di `anno`, fra l'archivio e la cartella dei vecchi file."""
    ultimi = {c.codice_fiscale or chiave_cliente({"cognome": c.nome}): _ultimo_anno(c, anno) for c in cerca_clienti(archivio)}
    letti = 0
    for radice, _, nomi in os.walk(origine) if origine else ():
        for nome in nomi:
            if not nome.lower().endswith(".amn"):
                continue
            letti += 1
            avanza(letti)
            percorso = Path(radice) / nome
            try:
                f = leggi_amn(percorso)
                chiave = chiave_cliente(contribuente_del_file(f, percorso, Path(origine)))
            except (OSError, ValueError):
                continue
            quando = max(i.anno for i in f.immobili)
            if quando < anno:
                ultimi[chiave] = max(ultimi.get(chiave, 0), quando)
    return Counter(a for a in ultimi.values() if a)


def _rifai(cliente: Cliente, anno: int, aliquote, amn: bool) -> Rifatto:
    percorso = cliente.cartella / f"{anno}.toml"
    nuovo = not percorso.exists()
    try:
        if nuovo:
            anno_nuovo(cliente, anno)
        dati, note = leggi_dati(percorso)
    except (OSError, ValueError) as errore:
        return Rifatto(cliente, DA_COMPLETARE if percorso.exists() else NON_CREATO, percorso=percorso if percorso.exists() else None,
                       note=[str(errore)])
    esito = Rifatto(cliente, CREATO if nuovo else PRESENTE, nuovo, percorso, note=note)
    try:
        r = calcola(caso_da_dati(dati), aliquote)
        esito.acconto, esito.saldo = r.totale_acconto, r.totale_saldo
        esito.provvisorio = any("PROVVISORIO" in a for a in r.avvisi)
        esito.note = [a for a in r.avvisi if "NON applicata" in a] + note
        if nuovo:
            conserva_calcolo(cliente.cartella, r)
            if amn:
                conserva_amn(cliente.cartella, r)
    except (OSError, ValueError) as errore:
        esito.note = [str(errore)] + esito.note
        if esito.acconto is None:
            esito.esito = DA_COMPLETARE
    return esito


def rifai_per_anno(archivio: Path, anno: int, dal: int, origine=None, amn: bool = True, avanza=lambda n: None) -> Blocco:
    """Crea il caso di `anno` per ogni cliente con un calcolo dal `dal` in poi. `origine`: cartella dei vecchi .amn, solo letta."""
    if not dal < anno:
        raise ErroreCaso("L'anno nuovo deve venire dopo quello dei calcoli da rifare.")
    archivio, blocco, fatti = Path(archivio), Blocco(anno), 0
    if origine:
        blocco.non_letti = importa_archivio(origine, archivio, avanza, dal).non_letti
    aliquote = aliquote_dello_studio(archivio)
    for cliente in cerca_clienti(archivio):
        if _ultimo_anno(cliente, anno) >= dal:
            fatti += 1
            avanza(fatti)
            blocco.righe.append(_rifai(cliente, anno, aliquote, amn))
    blocco.righe.sort(key=lambda r: ESITI.index(r.esito))
    if blocco.righe:
        blocco.elenco = _scrivi_elenco(archivio, blocco)
    return blocco


def riassunto_blocco(b: Blocco) -> str:
    """Solo numeri, senza nomi: i nomi sono nell'elenco."""
    righe = [f"Calcoli {b.anno} creati adesso: {b.nuovi()}. Clienti: {len(b.righe)}."]
    righe += [f"- {e}: {n}" for e in ESITI if (n := b.conta()[e])]
    if n := sum(r.provvisorio for r in b.righe):
        righe.append(f"- Saldo provvisorio, con le aliquote {b.anno - 1}: {n}")
    if b.non_letti:
        righe.append(f"- Vecchi file non leggibili: {len(b.non_letti)}")
    if b.elenco:
        righe.append(f"Elenco con nomi e cose da controllare: {b.elenco}")
    return "\n".join(righe)


def _scrivi_elenco(archivio: Path, blocco: Blocco) -> Path:
    """L'elenco dei clienti in un file che si apre con Excel o LibreOffice."""
    testo = io.StringIO()
    w = csv.writer(testo, delimiter=";", lineterminator="\r\n")
    w.writerow(["Cliente", "Codice fiscale", "Esito", "Acconto", "Saldo", "Saldo provvisorio", "Da controllare", "Cartella"])
    for r in blocco.righe:
        w.writerow([r.cliente.nome, r.cliente.codice_fiscale, r.esito, r.acconto, r.saldo, "sì" if r.provvisorio else "",
                    " | ".join(r.note), r.cliente.cartella.name])
    for percorso, motivo in blocco.non_letti:
        w.writerow(["", "", "Vecchio file non letto", "", "", "", motivo, percorso])
    cartella = archivio / "_riepiloghi"
    cartella.mkdir(exist_ok=True)
    percorso = _libero(cartella, f"{blocco.anno} tutti i clienti {_adesso()}", ".csv")
    scrivi_nuovo(percorso, "\ufeff" + testo.getvalue())
    return percorso
