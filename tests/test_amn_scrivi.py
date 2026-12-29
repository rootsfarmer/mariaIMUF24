"""Scrittura dei file .amn e rilettura. Solo dati inventati."""
import copy
from datetime import date
from decimal import Decimal as D

import pytest

from mariaimuf24 import amn
from mariaimuf24 import archivio as arch
from mariaimuf24.amn_scrivi import in_amn
from mariaimuf24.calcolo import calcola
from mariaimuf24.caso import caso_da_dati, in_toml, scrivi_nuovo
from mariaimuf24.cli import main
from mariaimuf24.errori import ErroreCaso
from mariaimuf24.norme import cerca_aliquota, tabella_comune

CHI = {"cognome": "D'ESEMPIO", "nome": "Nicolò", "codice_fiscale": "", "sesso": "M", "data_nascita": date(1950, 1, 2),
       "comune_nascita": "NARDÒ", "provincia_nascita": "LE"}
OGGI = date(2026, 12, 29)


def immobile(categoria, aliquota=D("10.6"), prima=None, **altro):
    i = {"comune": "F604", "nome_comune": "Monteroni di Lecce", "categoria": categoria, "descrizione": f"Prova {categoria}"} | altro
    if aliquota is not None:
        i |= {"aliquota": aliquota, "aliquota_acconto": aliquota if prima is None else prima}
    return i


def casa(**altro):
    return immobile("A/3", rendita=D(500), **altro)


# Importo annuo, categoria del sito. I primi otto importi li ha ricalcolati anche un'altra IA, senza vedere il programma.
CASI = [
    ("445.20", 3, casa(prima=D("8.6"), quota=50)),
    ("222.60", 3, casa(prima=D("8.6"), quota=50, riduzione="inagibile", condizioni=["accertata", "non_usato"])),
    ("331.10", 25, immobile("A/2", rendita=D("743.70"), quota="1/3", uso="concordato")),
    ("1312.00", 1, immobile("A/8", D(6), rendita=D(1500), uso="abitazione_principale")),
    ("1414.15", 10, immobile("D/8", prima=D("9.6"), rendita=D("2345.67"), mesi_acconto=4, mesi_saldo=6)),
    ("73.18", 15, immobile("terreno", reddito_dominicale=D("61.37"), quota="2/3")),
    ("53.00", 14, immobile("area", valore=D(30000), quota=50, mesi_acconto=0, mesi_saldo=4)),
    ("135.46", 5, immobile("C/1", D("11.4"), D("10.6"), rendita=D("1234.56"), mesi_acconto=2, mesi_saldo=0)),
    ("0", 0, immobile("A/2", None, rendita=D(600), uso="abitazione_principale")),
    ("445.20", 24, casa(uso="comodato", condizioni=["familiare", "contratto", "residenza", "una_casa"])),
    ("890.40", 19, casa(uso="comodato")),
    ("20.48", 12, immobile("D/10", D(1), rendita=D(300), uso="rurale_strumentale")),
    ("50.40", 13, immobile("C/2", D(1), rendita=D(300), uso="rurale_strumentale")),
    ("0", 20, immobile("A/3", D(0), rendita=D(400), uso="beni_merce")),
    ("801.36", 11, immobile("D/5", rendita=D(900))),
    ("1402.38", 8, immobile("B/1", rendita=D(900))),
    ("445.20", 3, casa(riduzione="storico")),
    ("1060.00", 10, immobile("D/1", valore=D(100000))),
    ("222.60", 4, immobile("A/10", rendita=D(500), dal=date(2026, 3, 20), al=date(2026, 9, 10), aliquota_acconto=D("10.6"))),
    ("58.77", 9, immobile("C/7", rendita=D(33))),
]


def salva(tmp_path, *immobili, **caso):
    dati = {"schema": 1, "anno": 2026, "contribuente": CHI, "immobili": copy.deepcopy(list(immobili))} | caso
    r = calcola(caso_da_dati(dati))
    contenuto, note = in_amn(r, OGGI)
    percorso = tmp_path / "prova.amn"
    percorso.write_bytes(contenuto)
    return r, percorso, note


def importi(r):
    return [(x.annua, x.acconto, x.detrazione) for x in r.righe]


@pytest.mark.parametrize("annua, categoria, i", CASI)
def test_andata_e_ritorno(tmp_path, annua, categoria, i):
    r, percorso, _ = salva(tmp_path, i)
    righe = [amn.decodifica_riga(x) for x in percorso.read_text().split("\n") if x.strip()]
    if i["categoria"] != "A/10":
        assert r.righe[0].annua == D(annua)
    assert f'"categoria":{categoria},' in next(t for e, t in righe if e == "it")
    dati, note = amn.caso_da_amn(amn.leggi_amn(percorso))
    assert importi(calcola(caso_da_dati(dati))) == importi(r) and note == []
    assert caso_da_dati(dati).immobili == r.caso.immobili


def test_numeri_di_controllo_e_fine_dei_file(tmp_path):
    _, percorso, _ = salva(tmp_path, CASI[0][2], immobile("terreno", reddito_dominicale=D(50), comune="E506"))
    testo = percorso.read_bytes()
    assert testo.endswith(b"\n  \r\n") and testo.count(b"\r") == 1
    righe = [amn.decodifica_riga(x) for x in testo.decode().split("\n") if x.strip()]
    assert [e for e, _ in righe] == ["zz", "it", "it", "cc", "cc"]
    assert righe[0][1].split("|")[4:7] == ["D'ESEMPIO", "NICOLO'", "NARDO'"]
    prima, _, controllo = righe[0][1].rpartition("|")
    assert int(controllo) == len(prima) + 1
    for n, (_, t) in enumerate(righe[3:]):
        prima, _, controllo = t.rpartition("|")
        assert int(controllo) == len(prima) - 2 + n and len(t.split("|")) == 39


def test_tutti_insieme_con_testi_difficili(tmp_path):
    garage = immobile("C/6", None, rendita=D(70), uso="pertinenza")
    strani = casa(descrizione="kkk k?k >+~ | è\nfine", quota="1/72")
    r, percorso, note = salva(tmp_path, *(i for _, _, i in CASI if i["categoria"] != "A/8"), garage, strani)
    dati, _ = amn.caso_da_amn(amn.leggi_amn(percorso))
    assert importi(calcola(caso_da_dati(dati))) == importi(r)
    assert dati["immobili"][-1]["descrizione"] == strani["descrizione"] and dati["immobili"][-1]["quota"] == "1/72"
    assert any("1,39%" in n for n in note) and any("valori contabili" in n for n in note)


def _cambiato_dal_sito(percorso, prima, dopo):
    """Il sito riscrive gli immobili modificati lasciando la nostra voce."""
    righe = []
    for riga in percorso.read_text().split("\n"):
        if riga.startswith("it"):
            e, t = amn.decodifica_riga(riga)
            assert prima in t
            riga = amn.codifica_riga(e, t.replace(prima, dopo))
        righe.append(riga)
    percorso.write_bytes("\n".join(righe).encode())


def test_se_il_sito_modifica_valgono_i_suoi_dati(tmp_path):
    _, percorso, _ = salva(tmp_path, casa())
    _cambiato_dal_sito(percorso, '"rendita_a":500', '"rendita_a":700')
    dati, note = amn.caso_da_amn(amn.leggi_amn(percorso))
    assert dati["immobili"][0]["rendita"] == 700 and dati["immobili"][0]["categoria"] == "A"
    assert any("diverso" in n for n in note)


def test_senza_i_nostri_dati_il_comodato_va_confermato(tmp_path):
    _, percorso, _ = salva(tmp_path, CASI[9][2])
    _cambiato_dal_sito(percorso, '"mariaimuf24"', '"altro"')
    f = amn.leggi_amn(percorso)
    assert amn.confronta(f) == [(D("445.20"), D("445.2"))]
    dati, note = amn.caso_da_amn(f)
    assert dati["immobili"][0]["uso"] == "comodato" and "condizioni" not in dati["immobili"][0]
    assert any("confermare le condizioni" in n for n in note)


def test_periodi_versamenti_e_anno_nuovo(tmp_path):
    primo = casa(al=date(2026, 6, 30))
    secondo = casa(dal=date(2026, 7, 1), stesso_immobile=True, quota=50)
    r, percorso, note = salva(tmp_path, primo, secondo,
                              versamenti=[{"rata": "acconto", "comune": "F604", "tributo": "3918", "importo": D("100.50")}])
    f = amn.leggi_amn(percorso)
    dati, _ = amn.caso_da_amn(f)
    letto = caso_da_dati(dati)
    assert letto.immobili == r.caso.immobili and letto.versamenti == r.caso.versamenti
    assert calcola(letto).f24[0].immobili == r.f24[0].immobili == 1
    assert any("periodi" in n for n in note) and any("versamenti" in n for n in note)
    nuovo, _ = amn.caso_da_amn(f, 2027)
    assert nuovo["anno"] == 2027 and not nuovo.get("versamenti")


def test_immobile_senza_mesi(tmp_path):
    venduto = casa(mesi_acconto=0, mesi_saldo=0)
    _, percorso, note = salva(tmp_path, venduto, casa())
    assert len(amn.leggi_amn(percorso).immobili) == 1 and "nessun mese" in note[0]
    with pytest.raises(ErroreCaso, match="mesi di possesso"):
        salva(tmp_path, venduto)


def test_nell_archivio_non_e_un_vecchio_file(tmp_path, monkeypatch, capsys):
    cartella = tmp_path / "clienti" / "ESEMPIO"
    cartella.mkdir(parents=True)
    r, *_ = salva(tmp_path, casa())
    primo, _ = arch.conserva_amn(cartella, r)
    assert arch.conserva_amn(cartella, r)[0] == primo and primo.name.startswith("2026 IMU ")
    assert [d.tipo for d in arch.Cliente(cartella).documenti()] == ["amn"]
    caso = tmp_path / "caso.toml"
    scrivi_nuovo(caso, in_toml({"schema": 1, "anno": 2026, "contribuente": CHI, "immobili": [casa()]}, []))
    assert main(["salva-amn", str(caso), "-o", str(tmp_path / "x.amn")]) == 0
    assert (tmp_path / "x.amn").read_bytes().endswith(b"\n  \r\n") and "Calcolo salvato" in capsys.readouterr().out
    assert main(["salva-amn", str(caso), "-o", str(tmp_path / "x.amn")]) != 0   # mai sovrascritto


def test_aliquote_dei_comuni():
    def al(comune, anno, fattispecie, categoria=""):
        return float(cerca_aliquota(tabella_comune(comune), anno, fattispecie, categoria).per_mille)
    assert al("F604", 2026, "altri_fabbricati") == 10.6 and al("E506", 2026, "altri_fabbricati") == 11
    assert al("F104", 2026, "gruppo_d", "D/1") == 11.4 and al("F104", 2026, "gruppo_d", "D/8") == 10.6
    assert al("M263", 2026, "aree") == 5.6 and al("C978", 2026, "altri_fabbricati", "C/1") == 9
    assert "2025" in cerca_aliquota(tabella_comune("F604"), 2026, "aree", "area").fonte


def test_avviso_per_le_aliquote_particolari():
    dati = {"schema": 1, "anno": 2026, "contribuente": CHI, "immobili": [immobile("A/3", None, rendita=D(500), comune="C978")] * 2}
    avvisi = calcola(caso_da_dati(dati)).avvisi
    assert sum("locata_abitazione_principale" in a for a in avvisi) == 1
