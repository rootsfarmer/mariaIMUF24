"""Casi calcolati a mano. Le cifre attese sono spiegate nei commenti."""
from datetime import date
from decimal import Decimal as D
from fractions import Fraction

import pytest

from mariaimuf24.calcolo import base_imponibile, calcola, euro_interi, scadenza
from mariaimuf24.caso import caso_da_dati
from mariaimuf24.errori import ErroreCaso
from mariaimuf24.norme import norme


def caso(*immobili, anno=2027):
    base = {"comune": "F604", "aliquota": D("10.6"), "aliquota_acconto": D("10.6")}
    return caso_da_dati({"schema": 1, "anno": anno, "immobili": [
        {k: v for k, v in (base | i).items() if v is not None} for i in immobili]})


def righe(r):
    return {x.tributo: (x.annua, x.acconto, x.saldo) for x in r.f24}


@pytest.mark.parametrize("categoria, campo, importo, attesa", [
    ("A/3", "rendita", 100, 16800),              # 100 × 1,05 × 160
    ("A/10", "rendita", 100, 8400),              # × 80
    ("B/1", "rendita", 100, 14700),              # × 140
    ("C/1", "rendita", 100, 5775),               # × 55
    ("C/3", "rendita", 100, 14700),              # × 140
    ("C/6", "rendita", D("23.55"), D("3956.4")),  # 24,7275 × 160: la rendita rivalutata non si arrotonda
    ("D/8", "rendita", 100, 6825),               # × 65
    ("D/5", "rendita", 100, 8400),               # × 80
    ("terreno", "reddito_dominicale", 100, 16875),  # 100 × 1,25 × 135
    ("area", "valore", 30000, 30000),
])
def test_base_imponibile(categoria, campo, importo, attesa):
    assert base_imponibile(caso({"categoria": categoria, campo: importo}).immobili[0]) == Fraction(attesa)


def test_acconto_con_aliquota_dell_anno_prima_e_saldo_a_conguaglio():
    # Base 84.000. Annua 890,40. Acconto 84.000 × 8,6‰ / 2 = 361,20 -> 361. Saldo 890,40 - 361 = 529,40 -> 529.
    r = calcola(caso({"categoria": "A/3", "rendita": 500, "aliquota_acconto": D("8.6")}))
    assert righe(r) == {"3918": (D("890.40"), 361, 529)}


def test_gruppo_d_diviso_tra_stato_e_comune():
    # Base 68.250. Annua 723,45, allo Stato 7,6‰ = 518,70, al Comune 204,75.
    # Stato: 259,35 -> 259, poi 259,70 -> 260. Comune: 361,73 - 259,35 = 102,38 -> 102, poi 102,75 -> 103.
    r = calcola(caso({"categoria": "D/8", "rendita": 1000}))
    assert righe(r) == {"3925": (D("518.70"), 259, 260), "3930": (D("204.75"), 102, 103)}


def test_gruppo_d_sotto_la_quota_dello_stato():
    with pytest.raises(ErroreCaso, match="7,6"):
        calcola(caso({"categoria": "D/8", "rendita": 1000, "aliquota": 5}))


def test_rurale_strumentale_d10_tutto_al_comune():
    r = calcola(caso({"categoria": "D/10", "rendita": 1000, "uso": "rurale_strumentale", "aliquota": 1,
                      "aliquota_acconto": 1}))
    assert righe(r) == {"3913": (D("68.25"), 34, 34)}


def test_abitazione_principale_e_pertinenza_non_dovute():
    r = calcola(caso({"categoria": "A/3", "rendita": 500, "uso": "abitazione_principale"},
                     {"categoria": "C/6", "rendita": 50, "uso": "pertinenza"}))
    assert not r.f24 and all(x.motivo_esenzione for x in r.righe)


def test_abitazione_di_lusso_detrazione_residua_alla_pertinenza():
    # A/8: 84.000 × 2‰ = 168, assorbita dai 200 euro. Restano 32. C/6: 16.800 × 2‰ = 33,60 - 32 = 1,60.
    r = calcola(caso({"categoria": "C/6", "rendita": 100, "uso": "pertinenza", "aliquota": 2, "aliquota_acconto": 2},
                     {"categoria": "A/8", "rendita": 500, "uso": "abitazione_principale", "aliquota": 2,
                      "aliquota_acconto": 2}))
    assert righe(r)["3912"][0] == D("1.60")
    assert [x.detrazione for x in r.righe] == [D("32"), D("168")]


COMODATO = {"uso": "comodato", "condizioni": ["familiare", "contratto", "residenza", "una_casa"]}
INAGIBILE = {"riduzione": "inagibile", "condizioni": ["accertata", "non_usato"]}
ESTERO = {"uso": "pensionato_estero", "condizioni": ["residenza", "convenzione", "una_casa"]}
CASA = {"categoria": "A/3", "rendita": 500}


@pytest.mark.parametrize("modo", [COMODATO, INAGIBILE, ESTERO])
def test_senza_una_condizione_si_paga_intero(modo):
    for k in range(len(modo["condizioni"])):
        meno = modo | {"condizioni": modo["condizioni"][:k] + modo["condizioni"][k + 1:]}
        r = calcola(caso(CASA | meno))
        assert r.righe[0].annua == D("890.40") and "NON applicata" in r.avvisi[0]
    with pytest.raises(ErroreCaso, match="condizioni non previste"):
        caso(CASA | modo | {"condizioni": ["inventata"]})


@pytest.mark.parametrize("altra, spetta", [
    ({"categoria": "A/2", "uso": "abitazione_principale"}, True),
    ({"categoria": "A/2"}, False),                                           # seconda casa
    ({"categoria": "A/2", "uso": "abitazione_principale", "comune": "E506"}, False),  # abita in un altro comune
    ({"categoria": "A/8", "uso": "abitazione_principale"}, False),
    ({"categoria": "A/2", "dal": date(2027, 1, 1), "al": date(2027, 2, 28)}, False),
    ({"categoria": "C/1"}, True), ({"categoria": "A/10"}, True), ({"categoria": "terreno"}, True)])
def test_comodato_e_altre_abitazioni(altra, spetta):
    importo = {"reddito_dominicale": 100} if altra["categoria"] == "terreno" else {"rendita": 100}
    r = calcola(caso(CASA | COMODATO, altra | importo))
    assert (r.righe[0].annua == D("445.20")) is spetta
    assert any("altre abitazioni" in a for a in r.avvisi) is not spetta


def test_comodato_dopo_la_vendita_dell_altra_casa():
    # Comodato da marzo: 10 mesi. L'altra casa è venduta a fine febbraio, quindi non conta. 445,20 x 10/12 = 371
    r = calcola(caso(CASA | COMODATO | {"dal": date(2027, 3, 1)},
                     {"categoria": "A/2", "rendita": 100, "al": date(2027, 2, 28)}))
    assert r.righe[0].annua == D("371.00")


@pytest.mark.parametrize("anno, attesa", [(2021, "445.20"), (2022, "333.90"), (2027, "445.20")])
def test_pensionato_estero(anno, attesa):
    assert calcola(caso(CASA | ESTERO, anno=anno)).righe[0].annua == D(attesa)
    with pytest.raises(ErroreCaso, match="dal 2021"):
        caso(CASA | ESTERO, anno=2020)


def test_esenzioni_pronte():
    occupato, terreno = (norme()["esenzioni"][k]["nome"] for k in ("occupato", "coltivatore"))
    assert calcola(caso(CASA | {"esente": occupato}, anno=2023)).righe[0].annua == 0
    for sbagliato, anno in ((occupato, 2022), (terreno, 2027)):
        with pytest.raises(ErroreCaso, match="esenzione non applicabile"):
            caso(CASA | {"esente": sbagliato}, anno=anno)


def test_comodato_concordato_inagibile():
    # Comodato e inagibile: metà di 890,40. Concordato: 75%.
    for modo, attesa in ((COMODATO, "445.20"), (INAGIBILE, "445.20"), ({"riduzione": "storico"}, "445.20"),
                         ({"uso": "concordato"}, "667.80")):
        assert calcola(caso({"categoria": "A/3", "rendita": 500} | modo)).righe[0].annua == D(attesa)


def test_cumulo_di_riduzioni_e_pertinenze_doppie_fermano_il_calcolo():
    with pytest.raises(ErroreCaso, match="non possono stare insieme"):
        caso({"categoria": "A/3", "rendita": 500, "uso": "comodato", "riduzione": "inagibile"})
    with pytest.raises(ErroreCaso, match="DA VERIFICARE"):
        caso({"categoria": "A/3", "rendita": 500, "uso": "comodato", "riduzione": "storico"})
    box = {"categoria": "C/6", "rendita": 50, "uso": "pertinenza"}
    with pytest.raises(ErroreCaso, match="una sola"):
        calcola(caso({"categoria": "A/3", "rendita": 500, "uso": "abitazione_principale"}, box, box))


@pytest.mark.parametrize("date_, attesi", [
    ({}, (6, 6)),
    ({"dal": date(2027, 6, 16)}, (1, 6)),   # 15 giorni su 30: a parità il mese è di chi compra
    ({"dal": date(2027, 6, 17)}, (0, 6)),
    ({"al": date(2027, 6, 15)}, (5, 0)),    # chi vende il 16 non conta giugno
    ({"al": date(2027, 6, 16)}, (6, 0)),
    ({"dal": date(2027, 2, 15)}, (5, 6)),   # 14 giorni su 28
    ({"dal": date(2027, 7, 16)}, (0, 6)),   # 16 giorni su 31
    ({"dal": date(2027, 7, 17)}, (0, 5)),
    ({"mesi_acconto": 3, "mesi_saldo": 0}, (3, 0)),
])
def test_mesi_di_possesso(date_, attesi):
    assert caso({"categoria": "A/3", "rendita": 1} | date_).immobili[0].mesi(2027) == attesi


def test_chi_vende_e_chi_compra_coprono_l_anno_intero():
    for mese in range(1, 13):
        for giorno in range(2, 29):
            vende = caso({"categoria": "A/3", "rendita": 1, "al": date(2027, mese, giorno - 1)})
            compra = caso({"categoria": "A/3", "rendita": 1, "dal": date(2027, mese, giorno)})
            assert sum(vende.immobili[0].mesi(2027)) + sum(compra.immobili[0].mesi(2027)) == 12


def test_arrotondamento_all_euro():
    assert [euro_interi(D(x)) for x in ("10.49", "10.50", "0.49", "0.50")] == [10, 11, 0, 1]


def test_si_arrotonda_per_riga_e_non_per_immobile():
    # Tre terreni da 0,47 euro l'anno: 1,41 in totale. Acconto 0,24 × 3 = 0,72 -> 1. Saldo 0,41 -> 0.
    terreno = {"categoria": "terreno", "reddito_dominicale": D("0.263")}
    assert righe(calcola(caso(terreno, terreno, terreno))) == {"3914": (D("1.41"), 1, 0)}


def test_scadenze_nei_fine_settimana():
    assert scadenza(2024, "acconto") == date(2024, 6, 17)
    assert scadenza(2018, "saldo") == date(2018, 12, 17)
    assert scadenza(2027, "acconto") == date(2027, 6, 16)


def test_aliquote_dalla_delibera_e_per_categoria(tmp_path):
    senza = {"aliquota": None, "aliquota_acconto": None}
    r = calcola(caso({"categoria": "A/3", "rendita": 500} | senza, anno=2022))
    assert r.righe[0].annua == D("890.40") and "38" in r.righe[0].aliquota.fonte
    r = calcola(caso({"comune": "M263", "categoria": "C/1", "rendita": 100} | senza, anno=2022))
    assert r.righe[0].aliquota.per_mille == Fraction("8.1")


def test_senza_aliquota_si_ferma_e_mai_zero():
    senza = {"aliquota": None, "aliquota_acconto": None}
    with pytest.raises(ErroreCaso, match="manca l'aliquota"):
        calcola(caso({"comune": "H501", "categoria": "A/3", "rendita": 500} | senza))
    # Arnesano 2023: la delibera non nomina il gruppo D.
    with pytest.raises(ErroreCaso, match="gruppo_d"):
        calcola(caso({"comune": "A425", "categoria": "D/8", "rendita": 500} | senza, anno=2023))


def test_delibera_non_ancora_uscita_saldo_provvisorio():
    r = calcola(caso({"categoria": "A/3", "rendita": 500, "aliquota": None, "aliquota_acconto": None}, anno=2027))
    assert r.f24[0].acconto == 445 and any("PROVVISORIO" in a for a in r.avvisi)


def test_aliquota_zero_deliberata():
    r = calcola(caso({"categoria": "D/10", "rendita": 500, "uso": "rurale_strumentale", "aliquota": None,
                      "aliquota_acconto": None}, anno=2022))
    assert not r.f24 and r.righe[0].aliquota.per_mille == 0


def test_acconto_maggiore_dell_imposta():
    r = calcola(caso({"categoria": "A/3", "rendita": 500, "aliquota": 2}))  # 168 dovuti, 445 in acconto
    assert (r.f24[0].acconto, r.f24[0].saldo) == (445, 0) and any("supera" in a for a in r.avvisi)


def test_altro_periodo_dello_stesso_immobile_conta_una_volta():
    r = calcola(caso({"categoria": "A/3", "rendita": 500, "quota": 50, "al": date(2027, 6, 30)},
                     {"categoria": "A/3", "rendita": 500, "dal": date(2027, 7, 1), "stesso_immobile": True}))
    assert r.f24[0].immobili == 1 and r.f24[0].annua == D("667.80")  # 222,60 + 445,20


@pytest.mark.parametrize("sbagliato", [
    {"rendita": "500"}, {"rendita": -1}, {"quota": 0}, {"quota": "3/2"}, {"quota": "1/0"}, {"categoria": "C"},
    {"categoria": "Z/1"}, {"aliquota": 106}, {"comune": "Monteroni"}, {"rendta": 5}, {"mesi": 8},
    {"dal": date(2026, 1, 1)}, {"mesi_acconto": 3}, {"valore": 5}, {"rendita": True}, {"rendita": 5.5},
])
def test_dati_sbagliati_segnalati(sbagliato):
    with pytest.raises(ErroreCaso):
        calcola(caso({"categoria": "A/3", "rendita": 500, "aliquota_acconto": None} | sbagliato))
