"""F24 ordinario, semplificato ed ELIDE compilati a mano o da un'IA. Dati inventati, codici fiscali composti qui."""
import io
import tomllib
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest

from mariaimuf24.archivio import Cliente, conserva_modulo, contribuente_di, scegli_archivio
from mariaimuf24.cli import main
from mariaimuf24.compila import (FORMATI, carattere_di_controllo, codice_contratto, codici, compila, importo, leggi_modulo, modello_vuoto, modulo_in_toml,
                                 riassunto, scrivi_modello)
from mariaimuf24.errori import ErroreCaso
from mariaimuf24.moduli import MODELLI


def cf(primi15):
    return primi15 + carattere_di_controllo(primi15)


CF, ALTRO = cf("SMPNTN50C25F604"), cf("VRDLCU60A41H501")
PERSONA = {"codice_fiscale": CF, "cognome": "Esempio", "nome": "Antonio", "sesso": "M", "data_nascita": date(1950, 3, 25),
           "comune_nascita": "Monteroni di Lecce", "provincia_nascita": "LE", "comune_domicilio": "Lecce",
           "provincia_domicilio": "LE", "indirizzo_domicilio": "Via Inventata 1"}
ERARIO = {"tributo": "4001", "rateazione": "0101", "anno": 2026, "debito": "100,50"}
IMU = {"ente": "F604", "tributo": "3918", "anno": 2026, "immobili": 1, "acconto": True, "debito": 300}
AFFITTO = {"tipo": "F", "elementi": "TMD13T001072500AB", "codice": "1501", "anno": 2026, "debito": 67}


def ordinario(**altro):
    return {"modello": "ordinario", "contribuente": PERSONA, **altro}


def elide(*righe, persona=None, **altro):
    return {"modello": "elide", "contribuente": PERSONA | (persona or {"coobbligato": ALTRO, "codice_coobbligato": "63"}),
            "versamenti": list(righe) or [AFFITTO], **altro}


def pagine(percorso):
    pypdf = pytest.importorskip("pypdf")
    return [p.extract_text().split() for p in pypdf.PdfReader(io.BytesIO(percorso.read_bytes())).pages]


# --- Totali e stampa ---

def test_ordinario_totali_e_tre_copie(tmp_path):
    pytest.importorskip("reportlab")
    c = compila(ordinario(erario=[ERARIO, {"tributo": "1713", "anno": 2025, "credito": "20,25"}], locali=[IMU], detrazione="200,00",
                          inps=[{"sede": "4100", "causale": "CXX", "matricola": "123ABC", "da": "01/2026", "a": "12/2026", "debito": 5}]))
    assert c.saldo == D("385.25") and "righe 2, debiti 100,50, crediti 20,25" in riassunto(c)
    assert any("telematici" in n for n in c.note)
    f = tmp_path / "f24.pdf"
    assert scrivi_modello(c, f) == 1
    copie = pagine(f)
    assert len(copie) == 3   # due per la banca, una per chi paga
    for p in copie:
        assert p.count("ESEMPIO") == 1 and p.count("4001") == 1 and "INVENTATA" in p
        assert p.count("385") == 1 and p.count("300") == 3   # riga, totale e saldo di sezione
        assert any(x.endswith("0200") for x in p)   # detrazione, letta attaccata alla parola accanto
        assert p.count("80") == 1   # saldo dell'Erario


def test_sezione_a_credito_ma_saldo_positivo(tmp_path):
    pytest.importorskip("reportlab")
    c = compila(ordinario(erario=[{"tributo": "1713", "anno": 2025, "credito": 50}], locali=[IMU]))
    scrivi_modello(c, tmp_path / "f24.pdf")
    assert c.saldo == 250 and "-" in pagine(tmp_path / "f24.pdf")[0]
    assert compila(ordinario(erario=[{"tributo": "1713", "anno": 2025, "credito": 300}], locali=[IMU])).saldo == 0


def test_elide(tmp_path):
    pytest.importorskip("reportlab")
    c = compila(elide(AFFITTO, {**AFFITTO, "codice": "1509", "debito": "3,20"}))
    scrivi_modello(c, tmp_path / "f24.pdf")
    [p, _, _] = pagine(tmp_path / "f24.pdf")
    assert c.saldo == D("70.20") and "1501" in p and "1509" in p and "70" in p
    assert not any("63" in n for n in c.note)
    assert any("63" in n for n in compila(elide(persona={"cognome": "Esempio"})).note)


def test_righe_su_piu_fogli(tmp_path):
    pytest.importorskip("reportlab")
    c = compila(ordinario(locali=[IMU] * 3 + [{**IMU, "tributo": "3912", "detrazione": 50}] + [IMU], erario=[ERARIO]))
    assert scrivi_modello(c, tmp_path / "f24.pdf") == 2 and any("pagati tutti" in n for n in c.note)
    p = pagine(tmp_path / "f24.pdf")
    assert len(p) == 6 and p[0].count("050") == 1 and "050" not in p[3] and "4001" not in p[3]
    with pytest.raises(ErroreCaso, match="foglio"):
        compila(ordinario(locali=[IMU] * 5, erario=[{"tributo": "1713", "anno": 2025, "credito": 1}]))


def test_pagine_bianche_uguali_e_immagini_presenti():
    """Le tre copie dell'ordinario e dell'ELIDE hanno la stessa grandezza: le scritte vanno bene per tutte."""
    pypdf = pytest.importorskip("pypdf")
    for m in MODELLI.values():
        misure = {(round(float(p.mediabox.width), 1), round(float(p.mediabox.height), 1)) for p in pypdf.PdfReader(m.percorso).pages}
        assert len(misure) == 1 and abs(misure.pop()[1] - m.altezza) < 0.2


@pytest.mark.parametrize("modello", MODELLI)
def test_scadenza_facoltativa(tmp_path, modello):
    pytest.importorskip("reportlab")
    dati = {"ordinario": ordinario(erario=[ERARIO]), "elide": elide(),
            "semplificato": {"modello": "semplificato", "contribuente": PERSONA, "righe": [{"sezione": "ER", **ERARIO}]}}[modello]
    for scritta, volte in (("", 0), ("16/12/2099", 1), (date(2099, 12, 16), 1)):
        f = tmp_path / f"{volte}{type(scritta).__name__}.pdf"
        c = compila(dati | {"scadenza": scritta})
        scrivi_modello(c, f)
        assert all(p.count("16/12/2099") == volte * len(MODELLI[modello].copie) for p in pagine(f))
        assert not any("scadenza" in n for n in c.note)
    assert any("già passata" in n for n in compila(dati | {"scadenza": "16/12/2020"}).note)
    assert compila(tomllib.loads(modulo_in_toml(dati | {"scadenza": date(2099, 12, 16)}))).testata["scadenza"] == "16/12/2099"
    with pytest.raises(ErroreCaso, match="scadenza"):
        compila(dati | {"scadenza": "dicembre"})


# --- Dati sbagliati ---

@pytest.mark.parametrize("dati, parola", [
    ({"modello": "f23"}, "modello"), (ordinario(), "nessuna riga"), (ordinario(erario=[{**ERARIO, "tributo": "400"}]), "quattro caratteri"),
    (ordinario(erario=[{**ERARIO, "rateazione": "0201"}]), "rateazione"), (ordinario(erario=[{**ERARIO, "rateazione": "0013"}]), "rateazione"),
    (ordinario(erario=[{**ERARIO, "debito": 0}]), "manca l'importo"), (ordinario(erario=[{**ERARIO, "credito": 1}]), "righe diverse"),
    (ordinario(erario=[{**ERARIO, "debito": -5}]), "non si capisce"), (ordinario(erario=[{**ERARIO, "debito": 1.234}]), "non si capisce"),
    (ordinario(erario=[{**ERARIO, "debito": "1.234"}]), "non si capisce"), (ordinario(erario=[{**ERARIO, "causale": "X"}]), "sconosciuti"),
    (ordinario(erario=[{**ERARIO, "debito": 0, "credito": 9}]), "superano"), (ordinario(erario=ERARIO), "elenco|si scrivono"),
    (ordinario(erario=[ERARIO], atto="12345678901"), "anche `ufficio`"), (ordinario(erario=[ERARIO], detrazione=10), "detrazione"),
    (ordinario(altri_enti=[{"ente": e, "causale": "A", "da": "01/2026", "debito": 1} for e in ("0003", "0004")]), "un solo codice ente"),
    (ordinario(inps=[{"sede": "4100", "causale": "CXX", "da": "05/2026", "a": "02/2026", "debito": 1}]), "prima di cominciare"),
    (ordinario(inps=[{"sede": "4100", "causale": "CXX", "da": "13/2026", "debito": 1}]), "mese"),
    (elide({**AFFITTO, "tipo": "Z"}), "tipo"), (elide({**AFFITTO, "tipo": "A"}), "il tipo è F"),
    (elide({**AFFITTO, "elementi": ""}), "codice del contratto"), (elide({**AFFITTO, "elementi": "TMD13"}), "codice del contratto"),
    (elide({**AFFITTO, "codice": "1500"}), "lasciati vuoti"), (elide(ufficio="TVK", atto="12345678901"), "lasciati vuoti"),
    (elide({**AFFITTO, "codice": "A135", "elementi": ""}), "avviso"),
    (ordinario(erario=[{**ERARIO, "tributo": "1501"}]), "solo con il modello ELIDE"), (elide({**AFFITTO, "codice": "1550"}), "sezione Erario"),
    (ordinario(locali=[{**IMU, "tributo": "1550"}]), "sezione Erario"),
    (elide(persona={"coobbligato": ALTRO}), "sia il codice"), (elide(persona={"coobbligato": ALTRO, "codice_coobbligato": "80"}), "codice_coobbligato"),
])
def test_si_ferma(dati, parola):
    with pytest.raises(ErroreCaso, match=parola) as e:
        compila(dati)
    assert CF not in e.value.anonimo and "ESEMPIO" not in e.value.anonimo.upper()


def test_casi_ammessi():
    compila(elide({**AFFITTO, "codice": "1500", "elementi": ""}))
    compila(ordinario(erario=[{"tributo": "1550", "anno": 2026, "debito": 200}]))
    compila({"modello": "semplificato", "contribuente": PERSONA, "righe": [{"sezione": "ER", "tributo": "1550", "anno": 2026, "debito": 200}]})
    compila(elide({**AFFITTO, "codice": "A135", "elementi": ""}, ufficio="TVK", atto="12345678901"))
    compila(elide({"tipo": "A", "elementi": "AB123CD", "codice": "T001", "anno": 2026, "debito": 1}))   # non è un affitto
    compila(ordinario(erario=[{**ERARIO, "rateazione": "LE"}, {}, {"tributo": "", "debito": None}]))   # le righe vuote non contano
    assert [importo(x) for x in ("1.234,56", 12.3, None, "7")] == [D("1234.56"), D("12.30"), 0, 7]


def test_estremi_del_contratto():
    """Esempio della Risoluzione 14/E del 24/01/2014."""
    assert codice_contratto("TMD", 2013, "3", 10725) == "TMD1303010725000"
    c = compila(elide({**AFFITTO, "elementi": "tmd/2013/3/10725"}))
    assert c.righe["versamenti"][0]["elementi"] == "TMD1303010725000"
    assert codice_contratto("TMD", "13", "3T", "7", "2") == "TMD133T000007002"
    for sbagliato in ("TMD/2013", "TMD/2013/3/x", "TM/2013/3/1", "TMD/2013/3/1234567"):
        with pytest.raises(ErroreCaso, match="estremi del contratto"):
            compila(elide({**AFFITTO, "elementi": sbagliato}))


def test_note_su_persona():
    note = " ".join(compila(ordinario(erario=[ERARIO], contribuente=PERSONA | {"sesso": "F", "data_nascita": "26/03/1950", "indirizzo_domicilio": ""})).note)
    assert "sesso non corrisponde" in note and "data di nascita non corrisponde" in note and "domicilio" in note
    assert "corrisponde" not in " ".join(compila(ordinario(erario=[ERARIO])).note)
    assert "codice atto" in " ".join(compila(ordinario(erario=[ERARIO], ufficio="TVK")).note)
    assert "centesimi" in " ".join(compila(ordinario(locali=[{**IMU, "debito": "300,40"}])).note)


def test_ogni_casella_ha_un_formato_e_i_codici_una_fonte():
    for m in MODELLI.values():
        for s in m.sezioni:
            assert set(s.obbligatori) <= {c.nome for c in s.campi}
            for c in s.campi:
                if c.modo in ("centro", "celle") and c.nome != "tipo":
                    assert f"{s.nome}.{c.nome}" in FORMATI or c.nome in FORMATI, (s.nome, c.nome)
                assert c.x < c.destra < 578
    assert all(t["fonte"] for t in codici().values())


# --- File, archivio, comandi, IA ---

@pytest.mark.parametrize("nome", MODELLI)
def test_file_da_riempire(nome):
    dati = tomllib.loads(modello_vuoto(nome), parse_float=D)
    assert dati["modello"] == nome
    with pytest.raises(ErroreCaso):   # vuoto non si stampa
        compila(dati)
    tutto = "\n".join(r.removeprefix("# ") if "=" in r or r.startswith("# [[") else r for r in modello_vuoto(nome).splitlines()[2:])
    pieno = tomllib.loads(tutto, parse_float=D)   # anche le righe spente sono scritte bene
    assert {s.nome for s in MODELLI[nome].sezioni} <= set(pieno)
    for s in MODELLI[nome].sezioni:
        assert list(pieno[s.nome][0]) == [c.nome for c in s.campi]


def test_andata_e_ritorno():
    dati = ordinario(erario=[ERARIO, {}], locali=[IMU], ufficio="TVK", atto="12345678901", detrazione=D("1.50"))
    di_nuovo = tomllib.loads(modulo_in_toml(dati), parse_float=D)
    assert compila(di_nuovo).righe == compila(dati).righe and compila(di_nuovo).testata == compila(dati).testata


@pytest.fixture
def archivio(tmp_path, monkeypatch):
    monkeypatch.setattr("mariaimuf24.archivio.IMPOSTAZIONI", tmp_path / "impostazioni.toml")
    return scegli_archivio(tmp_path / "clienti")


def test_archivio_e_comandi(archivio, tmp_path, capsys):
    pytest.importorskip("reportlab")
    cartella = archivio / f"ESEMPIO ANTONIO {CF}"
    cartella.mkdir()
    pdf, fogli = conserva_modulo(cartella, elide())
    cliente = Cliente(cartella)
    assert fogli == 1 and [d.tipo for d in cliente.documenti()] == ["F24", "modulo"]
    assert contribuente_di(cliente) == PERSONA   # senza l'altra parte del contratto

    f = tmp_path / "prova.toml"
    assert main(["modello-f24", "semplificato", "-o", str(f)]) == 0
    f.write_text('modello = "semplificato"\n[[righe]]\nsezione = "EL"\nente = "F604"\ntributo = "3918"\nanno = 2026\ndebito = 12\n', encoding="utf-8")
    assert main(["compila-f24", str(f)]) == 2 and "codice_fiscale" in capsys.readouterr().err
    assert main(["compila-f24", str(f), "--cliente", "esempio", "--controlla"]) == 0 and "12,00" in capsys.readouterr().out
    assert main(["compila-f24", str(f), "--cliente", "esempio"]) == 0
    assert sum(d.tipo == "modulo" for d in cliente.documenti()) == 2


def test_strumenti_per_le_ia(archivio, tmp_path):
    pytest.importorskip("mcp")
    pytest.importorskip("reportlab")
    from mariaimuf24.server_mcp import compila_f24, guida_f24

    assert all(x in guida_f24("elide") for x in ("1501", "controparte", "[[versamenti]]", "17 caratteri"))
    assert all(x in guida_f24("semplificato") for x in ("1550", "A196", "3918"))
    assert guida_f24("f23").startswith("Errore")
    uscita = tmp_path / "ia.pdf"
    prova = compila_f24(elide(), solo_controllo=True)
    assert "67,00" in prova and not uscita.exists()
    testo = compila_f24(elide(), uscita=str(uscita))
    assert "PDF creato" in testo and uscita.is_file() and "ESEMPIO" not in testo.upper() and CF not in testo and ALTRO not in testo
    assert "67,00" in compila_f24(percorso=str(tmp_path / "ia.toml"), solo_controllo=True)
    assert compila_f24(elide(), uscita=str(uscita)).startswith("Errore: Il file esiste già")
    assert compila_f24().startswith("Errore") and compila_f24(elide()).startswith("Errore: indicare `uscita`")
    (archivio / f"ESEMPIO ANTONIO {CF}").mkdir()
    righe = {"modello": "elide", "contribuente": {"cognome": "Esempio"}, "versamenti": [AFFITTO]}
    assert "cartella del cliente" in compila_f24(righe, cliente="esempio antonio")
    assert "clienti trovati 0" in compila_f24(righe, cliente="nessuno")
    altra = {"modello": "elide", "contribuente": PERSONA | {"codice_fiscale": ALTRO}, "versamenti": [AFFITTO]}
    assert "non è quello del cliente" in compila_f24(altra, cliente="esempio antonio")


def test_imu_su_ordinario(tmp_path):
    pytest.importorskip("reportlab")
    from mariaimuf24.calcolo import calcola
    from mariaimuf24.caso import caso_da_dati
    from mariaimuf24.f24 import scadenza_di, scrivi_f24
    from mariaimuf24.ravvedimento import Pagamento
    casa = {"comune": "F604", "categoria": "A/3", "rendita": 500, "aliquota": D("10.6"), "aliquota_acconto": D("10.6")}
    r = calcola(caso_da_dati({"schema": 1, "anno": 2027, "contribuente": PERSONA, "immobili": [casa]}))
    assert scrivi_f24(r, "acconto", tmp_path / "f24.pdf", modello="ordinario") == 1
    p = pagine(tmp_path / "f24.pdf")
    assert len(p) == 3 and p[0].count("445") == 4 and "INVENTATA" in p[0]   # riga, totale, saldo di sezione, saldo finale
    assert [f"{scadenza_di(r, rata, Pagamento(giorno)):%d/%m/%Y}" for rata, giorno in (
        ("acconto", date(2027, 5, 1)), ("saldo", date(2027, 5, 1)), ("unica", date(2027, 5, 1)), ("acconto", date(2027, 7, 10)),
        ("unica", date(2027, 7, 10)))] == ["16/06/2027", "16/12/2027", "16/06/2027", "10/07/2027", "10/07/2027"]
    scrivi_f24(r, "acconto", tmp_path / "s.pdf", Pagamento(date(2027, 5, 1)), scadenza=date(2027, 6, 16))
    assert pagine(tmp_path / "s.pdf")[0].count("16/06/2027") == 2
    with pytest.raises(ErroreCaso, match="semplificato o ordinario"):
        scrivi_f24(r, "acconto", tmp_path / "no.pdf", modello="elide")


@pytest.mark.parametrize("nome, saldo", [("f24_affitto_elide", D("68.01")), ("f24_ordinario", 645)])
def test_esempi(nome, saldo):
    assert compila(leggi_modulo(Path(__file__).parent.parent / "esempi" / f"{nome}.toml")).saldo == saldo
