"""Scrittura di un calcolo nel formato .amn, riapribile con «Carica File» su amministrazionicomunali.it.

Gli importi sono quelli del nostro motore. In ogni immobile c'è anche la voce `mariaimuf24`, con i dati che il sito non
prevede (categoria esatta, quota in frazione, condizioni confermate…): il sito la ignora, noi la rileggiamo in amn.py.
"""
from __future__ import annotations

import base64
import calendar
import json
import re
import unicodedata
from dataclasses import MISSING, fields
from datetime import date
from decimal import Decimal
from fractions import Fraction

from .amn import CHIAVE, categorie_sito, codifica_riga, impronta
from .calcolo import RigaImmobile, Risultato, centesimi, euro_interi, imposta, quota_stato
from .campi import a_testo
from .caso import Immobile
from .errori import ErroreCaso
from .norme import norme

VERSIONE = "0038"  # quella dei file salvati dal sito nel 2026
NORMALI = {"A": 3, "A/10": 4, "B": 8, "C/1": 5, "C/2": 6, "C/3": 7, "C/4": 8, "C/5": 8, "C/6": 9, "C/7": 9,
           "D": 10, "D/5": 11, "area": 14, "terreno": 15}


def _numero(x):
    """Come li scrive il sito: interi senza decimali, gli altri con il punto."""
    x = Decimal(x)
    return int(x) if x == x.to_integral_value() else float(x)


def _semplice(c: str) -> int:
    return NORMALI.get(c) or NORMALI[c.partition("/")[0]]


def _categoria(x: RigaImmobile) -> tuple[int, int]:
    """Numero della categoria sul sito e sottocategoria."""
    i, normale = x.immobile, _semplice(x.immobile.categoria)
    esenzioni = norme()["esenzioni"]
    if i.uso in ("abitazione_principale", "pertinenza"):
        k = 1 if x.tributo == "3912" else 0 if not i.esente else normale
    elif i.uso == "beni_merce":
        return 20, normale
    elif i.uso == "rurale_strumentale":
        k = 12 if i.categoria.startswith("D") else 13
    elif i.uso == "comodato" and x.ridotta:
        k = 24
    elif i.uso == "comodato" and i.categoria.startswith("A"):
        k = 19
    elif i.uso == "concordato":
        k = 25
    elif i.categoria == "terreno" and i.esente == esenzioni["coltivatore"]["nome"]:
        k = 17
    else:
        k = normale
    return k, k


def _mesi_validi(i: Immobile, anno: int, mesi: tuple[int, int]) -> tuple[int, int]:
    """Primo e ultimo mese: il sito conosce solo un periodo continuo."""
    prima, dopo = mesi
    if i.mesi_acconto is None:
        validi = [m for m in range(1, 13) if i._mese_valido(anno, m)]
        return validi[0], validi[-1]
    if prima and dopo:
        return 7 - prima, 6 + dopo
    return (1, prima) if prima else (13 - dopo, 12)


def _nostri(i: Immobile) -> dict:
    """I campi dell'immobile diversi dal valore iniziale, in una forma che il JSON sa scrivere."""
    esito = {}
    for f in fields(Immobile):
        v = getattr(i, f.name)
        if f.default is not MISSING and v == f.default:
            continue
        esito[f.name] = v if isinstance(v, (str, bool, int)) else list(v) if isinstance(v, tuple) else str(v)
    return esito


def _periodi_vuoti(p: str) -> dict:
    d = {f"{n}_{p}": 0 for n in ("mesi_possesso", "mesi_possesso_1", "mesi_possesso_2", "mese_inizio", "mese_fine_1",
                                 "mese_inizio_2", "mese_fine")}
    for nome in ("mesi", "perc", "rend"):
        d |= {f"{nome}_{s}_{p}": 0 for s in ("1_1", "1_2", "2_1", "2_2")}
    d |= {f"storico_{s}_{p}": 1 for s in ("1_1", "1_2", "2_1", "2_2")}
    d |= {f"{n}_{p}": v for n, v in (("rendita", 0), ("rendita_2", 0), ("percentuale", 0), ("percentuale_2", 0),
                                     ("storico", 1), ("storico_2", 1))}
    for s in ("primo", "secondo"):
        d |= {f"imposta_{s}_sem_{p}_1": 0, f"imposta_{s}_sem_{p}_2": 0, f"imposta_{s}_sem_{p}": 0}
    return d | {f"imposta_{p}": 0, f"imposta_{p}_1": 0, f"imposta_{p}_2": 0, f"imposta_base_{p}_1": 0, f"imposta_base_{p}_2": 0}


def _riga_immobile(x: RigaImmobile, anno: int, note: list[str]) -> dict:
    i, (k, sotto) = x.immobile, _categoria(x)
    sito, conto = categorie_sito()[str(k)], categorie_sito()[str(sotto)]
    esente = x.tributo is None
    primo, ultimo = _mesi_validi(i, anno, x.mesi)
    totale = sum(x.mesi)
    quota = round(Decimal(i.quota.numerator) * 100 / i.quota.denominator, 2)
    fattore = Fraction(conto["molt"]) * Fraction(conto["riv"])
    importo = next(v for v in (i.valore, i.reddito_dominicale, i.rendita) if v is not None)
    if i.valore is not None and i.categoria != "area":
        importo = centesimi(Fraction(i.valore) / fattore)  # D a valori contabili: il sito conosce solo la rendita
        note.append(f"immobile {x.numero}: è a valori contabili, che il sito non prevede. Nel file c'è una rendita equivalente")
    intera = Fraction(importo) * fattore
    storico = 1 if not x.ridotta else 4 if i.uso == "comodato" else 2 if i.riduzione == "storico" else 3
    prevista = x.base * (2 if x.ridotta else 1)
    if not esente and i.valore is None and prevista != intera:
        note.append(f"immobile {x.numero}: il sito usa un altro moltiplicatore. Se lo si ricalcola lì, l'importo cambia")
    if not esente and Fraction(quota) / 100 != i.quota:
        note.append(f"immobile {x.numero}: il sito arrotonda la quota a {a_testo(quota)}%. Se lo si ricalcola lì, può cambiare qualche centesimo")
    d = {f"isbi_{p}": 0 for p in "dcba"}
    d |= {f"ddinit_{p}": f"{anno}-01-01" for p in "dcb"} | {
        "ddinit_a": (i.dal or date(anno, primo, 1)).isoformat()}
    d |= {f"ddend_{p}": f"{anno}-12-31" for p in "dcb"} | {
        "ddend_a": (i.al or date(anno, ultimo, calendar.monthrange(anno, ultimo)[1])).isoformat(), "ddend_2": f"{anno}-03-31"}
    d |= {"ae_sup_mq_1": "", "ae_sup_mq_2": "", "ae_euro_mq": "", "ae_id_vox": 0, "ae_descr": "", "ae_coeff": "",
          "aed_foglio": "", "aed_mappale": ""}
    for p in "bcd":
        d |= _periodi_vuoti(p)

    # Importi. «Base» sul sito è l'imposta con l'aliquota dell'acconto, «dice» quella con l'aliquota dell'anno.
    zero = Decimal(0)
    annua, acconto, detrazione, detrazione_acconto = x.annua, x.acconto, x.detrazione, x.detrazione_acconto
    base = piena = primo_sem = lorda = stato = stato_base = zero
    attuale = precedente = Fraction(0)
    if not esente:
        attuale, precedente = x.aliquota.per_mille, x.aliquota_acconto.per_mille
        parte = Fraction(1) if k == 25 else x.misura  # per il canone concordato il sito riduce solo alla fine
        base = centesimi(imposta(x.base, precedente, i.quota, totale) * parte)
        lorda = annua + detrazione
        piena = centesimi(imposta(x.base, attuale, i.quota, totale) * parte) if k == 25 else lorda
        primo_sem = centesimi(imposta(x.base, precedente, i.quota, x.mesi[0]) * parte) if k == 25 else acconto + detrazione_acconto
        if x.tributo == "D":
            stato = quota_stato(x)[0]
            stato_base = min(stato, base)
    secondo_sem = piena - primo_sem
    base_netta = centesimi(Fraction(base) * x.misura) if k == 25 else max(base - detrazione, zero)
    if not x.mesi[0]:
        base_netta = stato_base = zero
    comproprietari = 0
    if x.tributo == "3912" and i.quota_detrazione.numerator == 1:
        comproprietari = i.quota_detrazione.denominator - 1

    n = _numero
    d |= {"detr_1": n(detrazione_acconto), "detr_2": 0, "detr_3": 0, "detr_4": n(detrazione - detrazione_acconto),
          "detrazione_sem_1": n(detrazione_acconto), "detrazione_sem_2": n(detrazione - detrazione_acconto)}
    a = _periodi_vuoti("a")
    a |= {"mesi_possesso_a": totale, "mesi_possesso_1_a": totale, "mese_inizio_a": primo, "mese_fine_a": ultimo,
          "mesi_1_1_a": x.mesi[0], "mesi_2_2_a": x.mesi[1], "perc_1_1_a": n(quota), "perc_2_2_a": n(quota),
          "rend_1_1_a": n(importo), "rend_2_2_a": n(importo), "storico_1_1_a": storico, "storico_2_2_a": storico,
          "rendita_a": n(importo), "percentuale_a": n(quota), "storico_a": storico,
          "imposta_primo_sem_a_1": n(primo_sem), "imposta_primo_sem_a": n(primo_sem),
          "imposta_secondo_sem_a_2": n(secondo_sem), "imposta_secondo_sem_a": n(secondo_sem),
          "imposta_a": n(piena), "imposta_a_1": n(piena), "imposta_base_a_1": n(base)}
    d |= a
    d |= {f"nprop_{s}_a": 1 + comproprietari if s in ("1_1", "2_2") else 1 for s in ("1_1", "1_2", "2_1", "2_2")}
    nome = sito["nome"] if k == sotto else f"Beni merce - {conto['nome']} - {sito['nome']}"
    d |= {"esente_imu": 0 if not esente else 1 if k in (0, 17) else 2, "cod_cat_munic": i.comune,
          "codice_comune": sito["codice"], "codice_stato": sito.get("stato", 0),
          "is_abitat": int(k in (0, 1, 3, 19, 24, 25)), "primacasa": 0, "is_abpri": 0, "is_comodato": 0,
          "riduzione_imu_50": 0, "riduz_imu_altra": 0, "cella_imm": nome, "imi": 0, "num_proprietari": comproprietari,
          "num_proprietari2": 0, "num_figli": 0, "detr_figlio": 0, "detrazione_f": 0, "detrazione_f1": 0, "detrazione_f2": 0}
    al, prec = (n(Decimal(v.numerator) / v.denominator) for v in (attuale, precedente))
    solo_stato = x.tributo == "D" and stato == lorda
    d |= {"aliquota_imu": al, "aliquota": al, "alibase": prec, "aliquota_base": prec, "categoria": k, "subcat_cat": sotto,
          "is_storico": storico, "is_storico_2": 1, "rivalutata_a": n(centesimi(Fraction(importo) * Fraction(conto["riv"]))),
          "rivalutata_2_a": 0, "valore_a": n(centesimi(intera)), "valore_2_a": 0, "deduzione": 0,
          "num_imm_cur": int(not solo_stato), "num_imm_st": int(x.tributo == "D"), "is_covid": 0, "is_covid_21": 0,
          "rid_aire": int(i.uso == "pensionato_estero" and x.misura != 1), "imposta_base_a": n(base),
          "imposta_dice_a": n(piena), "imposta_dice_a_1": 0, "imposta_dice_a_2": 0,
          "imposta_base": n(base_netta if k == 25 else base if x.mesi[0] else zero), "imposta_dice": n(piena),
          "parte_comune_base": n(max(base_netta - stato_base, zero)), "parte_stato_base": n(stato_base),
          "parte_comune": n(annua - stato), "parte_stato": n(stato), "imposta_lorda": n(lorda)}
    for p, ordine in (("b", ("valore", "rivalutata", "valore_2", "rivalutata_2")),
                      ("c", ("valore", "valore_2", "rivalutata", "rivalutata_2")),
                      ("d", ("valore", "valore_2", "rivalutata", "rivalutata_2"))):
        d |= {f"{nome}_{p}": 0 for nome in ordine}
    d |= {"riduz_imi": 0, "detraz_imi": 0, "detr_util": n(detrazione), "imposta_netta": n(annua), "sem_1": n(acconto),
          "sem_2": n(annua - acconto), "presente": 0, "real_cat_com": i.comune,
          "nome_comune": (i.nome_comune or i.comune).upper(),
          "circ_93": int(i.esente == norme()["esenzioni"]["montagna"]["nome"]), "is_up_ok": 1, "is_imu": 0, "varfigli": "",
          "rif_immp": _testo(i.descrizione), "rif_immp2": ""}
    d[CHIAVE] = {"n": x.numero, "impronta": impronta(d), "immobile": _nostri(i)}
    return d


def _testo(x) -> str:
    """Le barre verticali e gli «a capo» separano i campi del formato."""
    return " ".join(str(x or "").replace("|", "/").split())


def _anagrafica(x) -> str:
    """Maiuscolo senza accenti (NARDÒ diventa NARDO'), come nei file del sito: altri segni non hanno un codice noto."""
    testo = re.sub("([AEIOU])[\u0300\u0301]", r"\1'", unicodedata.normalize("NFD", _testo(x).upper()))
    return re.sub(r"[^A-Z0-9 '.,/()-]", "", testo)


def _json(d: dict) -> str:
    """JSON senza i segni che nella codifica dei file .amn non hanno un codice noto: si scrivono con il loro numero."""
    testo = json.dumps(d, separators=(",", ":"))
    return re.sub(r"[k+>?~\x7f]", lambda m: f"\\u{ord(m[0]):04x}", testo)


def in_amn(r: Risultato, oggi: date | None = None) -> tuple[bytes, list[str]]:
    """Il file .amn e che cosa può risultare diverso riaprendolo sul sito."""
    note, righe = [], []
    chi = r.caso.contribuente
    nascita = chi.get("data_nascita")
    testa = [VERSIONE, "0", "amministrazionicomunali.it"]
    testa += [_anagrafica(chi.get(k)) for k in ("codice_fiscale", "cognome", "nome", "comune_nascita", "provincia_nascita", "sesso")]
    testa += [nascita.strftime("%d/%m/%Y") if isinstance(nascita, date) else "", *[""] * 10,
              (oggi or date.today()).isoformat(), "no_res_alluv_2023", "no_erede"]
    testo = "|".join(testa)
    righe.append(("zz", f"{testo}|{len(testo) + 1}"))
    immobili = []
    for x in r.righe:
        if sum(x.mesi):
            immobili.append(_riga_immobile(x, r.caso.anno, note))
        else:
            note.append(f"immobile {x.numero}: nessun mese di possesso, quindi nel file non c'è")
    if not immobili:
        raise ErroreCaso("Nessun immobile ha mesi di possesso: non c'è niente da salvare nel formato .amn.")
    altro = {k: str(v) for k, v in chi.items() if k in ("coobbligato", "codice_coobbligato") and v}
    versamenti = [{"rata": v.rata, "comune": v.comune, "tributo": v.tributo, "importo": str(v.importo)} for v in r.caso.versamenti]
    if altro or versamenti:
        immobili[0][CHIAVE] |= {"contribuente": altro, "versamenti": versamenti}
    for d in immobili:  # il sito accetta solo valori semplici
        d[CHIAVE] = base64.urlsafe_b64encode(json.dumps(d[CHIAVE]).encode()).decode()
    if versamenti:
        note.append("i versamenti già fatti li rilegge solo mariaIMUF24: sul sito vanno indicati a mano")
    if any(x.immobile.stesso_immobile for x in r.righe):
        note.append("i periodi dello stesso immobile sul sito sono immobili distinti: controllare lì il numero di immobili dell'F24")
    for n, d in enumerate(immobili, 1):
        righe.append(("it", f"{n}#|#{_json(d)}#|#100#|#100#|#"))
    comuni = list(dict.fromkeys(f.comune for f in r.f24))
    scadenze = [s.strftime("%d/%m/%Y") for s in r.scadenze]
    for n, f in enumerate(r.f24):
        netto = f.annua - f.acconto
        campi = [f"{f.tributo[2:]}{comuni.index(f.comune)}", f.comune, f.tributo, 0, 0, f.acconto_preciso, f.acconto_preciso,
                 f.annua - f.acconto_preciso, f.acconto, 0, 0, 0, 0, 0, f.annua, 0, 0, netto, 0, 0, 0, 0, 0, f.immobili, f.comune,
                 1, 0, "xxd", "xxf", "days1_cc", "days4_cc", 0, 0, 0, 1, *scadenze, 0]
        testo = "|".join(str(_numero(c)) if isinstance(c, Decimal) else str(c) for c in campi)
        righe.append(("cc", f"{testo}|{len(testo) - 2 + n}"))
    return ("\n".join(codifica_riga(*x) for x in righe) + "\n  \r\n").encode("ascii"), note
