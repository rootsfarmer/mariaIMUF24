"""Il risultato in testo per le persone e in JSON per le IA."""
from __future__ import annotations

import json
from decimal import Decimal
from fractions import Fraction

from . import DEDICA, NOME, __version__
from .calcolo import RigaImmobile, Risultato, centesimi
from .norme import norme
from .ravvedimento import Pagamento, voci

LINK_DONAZIONI = "https://www.paypal.me/dentexita"
AVVERTENZA = "Calcolo indicativo: controllare dati, aliquote e scadenze prima di pagare."


def euro(x) -> str:
    # Python 3.11 non sa formattare le frazioni: si passa da Decimal.
    return f"{centesimi(Fraction(x)):,.2f}".translate(str.maketrans(",.", ".,"))


def _numero(x) -> str:
    return format(Decimal(x.numerator) / Decimal(x.denominator), ".6f").rstrip("0").rstrip(".").replace(".", ",")


def _nome(r: RigaImmobile, anonimo: bool) -> str:
    return f"Immobile {r.numero}" if anonimo or not r.immobile.descrizione else r.immobile.descrizione


def _esenzione(r: RigaImmobile, anonimo: bool) -> str:
    # Il motivo scritto a mano può contenere nomi.
    return "esente, motivo indicato nel caso" if anonimo and r.immobile.esente else r.motivo_esenzione


def dati(r: Risultato, anonimo: bool) -> dict:
    d = {
        "programma": f"{NOME} {__version__}", "dedica": DEDICA, "anno": r.caso.anno,
        "tabelle_aggiornate_al": norme()["aggiornato"].isoformat(),
        "contribuente": None if anonimo else {k: str(v) for k, v in r.caso.contribuente.items()},
        "immobili": [], "f24": [],
        "versamenti": [{"rata": v.rata, "comune": v.comune, "tributo": v.tributo, "importo": str(v.importo)}
                       for v in r.caso.versamenti],
        "totale_acconto": r.totale_acconto, "totale_saldo": r.totale_saldo,
        "scadenza_acconto": r.scadenze[0].isoformat(), "scadenza_saldo": r.scadenze[1].isoformat(),
        "avvisi": r.avvisi, "avvertenza": AVVERTENZA,
    }
    for x in r.righe:
        i = x.immobile
        d["immobili"].append({
            "numero": x.numero, "descrizione": _nome(x, anonimo), "comune": i.comune, "categoria": i.categoria,
            "uso": i.uso, "riduzione": i.riduzione, "condizioni": list(i.condizioni), "base_dimezzata": x.ridotta,
            "parte_dovuta": _numero(x.misura).replace(",", "."), "base_imponibile": _numero(x.base).replace(",", "."),
            "quota": str(i.quota), "mesi_acconto": x.mesi[0], "mesi_saldo": x.mesi[1],
            "aliquota_per_mille": x.aliquota and _numero(x.aliquota.per_mille).replace(",", "."),
            "aliquota_acconto_per_mille": x.aliquota and _numero(x.aliquota_acconto.per_mille).replace(",", "."),
            "fonte_aliquota": x.aliquota and x.aliquota.fonte,
            "detrazione": str(x.detrazione), "imposta_annua": str(x.annua),
            "esenzione": _esenzione(x, anonimo) or None,
        })
    for x in r.f24:
        d["f24"].append({
            "sezione": "IMU e altri tributi locali", "codice_ente": x.comune, "codice_tributo": x.tributo,
            "anno_riferimento": x.anno, "numero_immobili": x.immobili, "numero_immobili_acconto": x.immobili_acconto,
            "detrazione": str(x.detrazione), "detrazione_acconto": str(x.detrazione_acconto),
            "imposta_annua": str(x.annua), "acconto": x.acconto, "saldo": x.saldo,
        })
    return d


def in_json(r: Risultato, anonimo: bool = False) -> str:
    return json.dumps(dati(r, anonimo), ensure_ascii=False, indent=2)


def in_testo(r: Risultato, anonimo: bool = False) -> str:
    riga = "=" * 78
    t = [riga, f"{NOME} · {DEDICA}", f"IMU {r.caso.anno}", riga]
    c = r.caso.contribuente
    if c and not anonimo:
        t.append(f"Contribuente: {c.get('cognome', '')} {c.get('nome', '')}  {c.get('codice_fiscale', '')}".rstrip())
    t += ["", "IMMOBILI"]
    for x in r.righe:
        i = x.immobile
        t.append(f"{x.numero:>3}. {_nome(x, anonimo)} | {i.nome_comune or i.comune} | {i.categoria}")
        if x.motivo_esenzione:
            t.append(f"     Non dovuta: {_esenzione(x, anonimo)}")
            continue
        nome = "canone concordato" if i.uso == "concordato" else "pensionato estero"
        misura = f" × {_numero(x.misura * 100)}% ({nome})" if x.misura != 1 else ""
        t.append(f"     base {euro(x.base)}{' già al 50%' if x.ridotta else ''} × {_numero(x.aliquota.per_mille)} per mille × quota "
                 f"{_numero(i.quota * 100)}% × {sum(x.mesi)}/12{misura} = {euro(x.annua)} euro")
        if x.aliquota_acconto.per_mille != x.aliquota.per_mille:
            t.append(f"     acconto con l'aliquota del {r.caso.anno - 1}: {_numero(x.aliquota_acconto.per_mille)} per mille")
        if x.detrazione:
            t.append(f"     detrazione applicata: {euro(x.detrazione)} euro")
        t.append(f"     aliquota: {x.aliquota.fonte}")
    t += ["", "RIGHE F24, SEZIONE IMU E ALTRI TRIBUTI LOCALI"]
    if r.f24:
        t.append(f"  {'Comune':<8}{'Tributo':<9}{'Immobili':>8}{'Annua':>14}{'Acconto':>11}{'Saldo':>11}")
        t += [f"  {x.comune:<8}{x.tributo:<9}{x.immobili:>8}{euro(x.annua):>14}{x.acconto:>11}{x.saldo:>11}" for x in r.f24]
        t.append(f"  {'Totale da versare':<39}{r.totale_acconto:>11}{r.totale_saldo:>11}")
        t.append(f"  Scadenze: acconto {r.scadenze[0]:%d/%m/%Y}, saldo {r.scadenze[1]:%d/%m/%Y}")
    else:
        t.append("  Nessun versamento.")
    if r.avvisi:
        t += ["", "DA CONTROLLARE"] + [f"  - {a}" for a in r.avvisi]
    t += ["", AVVERTENZA, f"Tabelle aggiornate al {norme()['aggiornato']:%d/%m/%Y}.", f"{NOME} {__version__} · {DEDICA}"]
    return "\n".join(t)


def prospetto(r: Risultato, rata: str, come: Pagamento = Pagamento()) -> str:
    """Quanto si paga per una rata: imposta, già versato, sanzione e interessi. Senza dati del contribuente."""
    t = [f"IMU {r.caso.anno}, " + {"unica": "acconto e saldo"}.get(rata, rata)
         + (f", pagamento il {come.data:%d/%m/%Y}" if come.data else "")]
    for v in voci(r, rata, come):
        t.append(f"  {v.comune} {v.tributo} {v.rata}, scadenza {v.scadenza:%d/%m/%Y}: dovuti {euro(v.dovuto)}"
                 + (f", già versati {euro(v.versato)}" if v.versato is not None else ""))
        if v.ritardo.giorni and v.residuo:
            t.append(f"     ravvedimento, {v.ritardo.giorni} giorni di ritardo: imposta {euro(v.residuo)}"
                     f" + sanzione {_numero(v.ritardo.percentuale)[:7]}% {euro(v.ritardo.sanzione)}"
                     f" + interessi {euro(v.ritardo.interessi)}")
        t.append(f"     da pagare: {v.totale} euro")
    return "\n".join(t)
