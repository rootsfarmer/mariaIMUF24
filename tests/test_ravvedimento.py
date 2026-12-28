"""Ravvedimento, versamenti già eseguiti ed eredi. Conti fatti a mano, dati inventati."""
from datetime import date
from decimal import Decimal as D
from fractions import Fraction

import pytest
from test_f24 import CF, PERSONA, parole, risultato

from mariaimuf24.archivio import conserva_f24
from mariaimuf24.caso import Versamento, caso_da_dati, in_toml, porta_ad_anno
from mariaimuf24.cli import main
from mariaimuf24.errori import ErroreCaso
from mariaimuf24.f24 import note_di_stampa, righe_della_rata, scrivi_f24
from mariaimuf24.ravvedimento import Pagamento, interessi_legali, percentuale_sanzione, ravvedi, voci

GIUGNO = date(2027, 6, 16)


@pytest.mark.parametrize("scadenza, pagamento, attesa", [
    (date(2026, 6, 16), date(2026, 6, 16), 0),
    (date(2026, 6, 16), date(2026, 6, 17), Fraction(25, 2) / 15 / 10),      # 12,5% x 1/15 x 1/10
    (date(2026, 6, 16), date(2026, 6, 30), Fraction(25, 2) * 14 / 15 / 10),
    (date(2026, 6, 16), date(2026, 7, 1), Fraction(5, 4)),                  # 12,5% / 10
    (date(2026, 6, 16), date(2026, 7, 16), Fraction(5, 4)),                 # trentesimo giorno
    (date(2026, 6, 16), date(2026, 7, 17), Fraction(25, 18)),               # 12,5% / 9
    (date(2026, 6, 16), date(2026, 9, 14), Fraction(25, 18)),               # novantesimo giorno
    (date(2026, 6, 16), date(2026, 9, 15), Fraction(25, 8)),
    (date(2026, 6, 16), date(2027, 6, 16), Fraction(25, 8)),                # un anno esatto
    (date(2026, 6, 16), date(2027, 6, 17), Fraction(25, 7)),
    (date(2024, 12, 16), date(2027, 6, 17), Fraction(25, 7)),               # nuove misure: resta 1/7 oltre due anni
    (date(2024, 6, 17), date(2024, 6, 18), Fraction(1, 10)),                # vecchie misure: 15% / 15 / 10
    (date(2024, 6, 17), date(2024, 7, 17), Fraction(3, 2)),
    (date(2024, 6, 17), date(2024, 9, 15), Fraction(5, 3)),
    (date(2024, 6, 17), date(2025, 6, 17), Fraction(15, 4)),
    (date(2024, 6, 17), date(2026, 6, 17), Fraction(30, 7)),
    (date(2024, 6, 17), date(2026, 6, 18), Fraction(5)),
])
def test_sanzione(scadenza, pagamento, attesa):
    assert percentuale_sanzione(scadenza, pagamento) == attesa


def test_schema_di_atto():
    assert percentuale_sanzione(date(2025, 6, 16), date(2027, 1, 10), True) == Fraction(25, 6)
    with pytest.raises(ErroreCaso, match="01/09/2024"):
        percentuale_sanzione(date(2023, 6, 16), date(2027, 1, 10), True)


def test_interessi_anno_per_anno():
    # Su 1000 euro: 15 giorni del 2024 al 2,5% = 1,0274; tutto il 2025 al 2% = 20; 47 giorni del 2026 all'1,6% = 2,0603
    x = interessi_legali(1000, date(2024, 12, 16), date(2026, 2, 16))
    assert x == Fraction(1000 * 15 * 25, 365000) + 20 + Fraction(1000 * 47 * 16, 365000)
    assert ravvedi(1000, date(2024, 12, 16), date(2026, 2, 16)).interessi == D("23.09")
    with pytest.raises(ErroreCaso, match="tasso di interesse legale del 2099"):
        interessi_legali(1, date(2099, 1, 1), date(2099, 2, 1))


def test_acconto_in_ritardo():
    # 445 euro, 24 giorni: sanzione 1,25% = 5,5625; interessi 3,4% x 24/365 = 0,9949; totale 451,56 -> 452
    come = Pagamento(date(2027, 7, 10))
    [v] = voci(risultato(), "acconto", come)
    assert (v.dovuto, v.ritardo.giorni, v.ritardo.sanzione, v.ritardo.interessi, v.totale) == (445, 24, D("5.56"), D("0.99"), 452)
    [erede] = voci(risultato(), "acconto", Pagamento(date(2027, 7, 10), erede=True))
    assert erede.ritardo.sanzione == 0 and erede.totale == 446
    assert righe_della_rata(risultato(), "acconto", come)[0]["ravvedimento"]
    assert not righe_della_rata(risultato(), "acconto", Pagamento(GIUGNO))[0]["ravvedimento"]


def test_tutto_insieme():
    # In tempo una riga sola. A luglio due: l'acconto con il ravvedimento, il saldo senza.
    [una] = righe_della_rata(risultato(), "unica", Pagamento(GIUGNO))
    assert una["importo"] == 890 and una["acconto"] and una["saldo"]
    due = righe_della_rata(risultato(), "unica", Pagamento(date(2027, 7, 10)))
    assert [(x["importo"], x["acconto"], x["saldo"], x["ravvedimento"]) for x in due] == [
        (452, True, False, True), (445, False, True, False)]


def con_versamenti(*versamenti):
    r = risultato()
    r.caso.versamenti = [Versamento(*v) for v in versamenti]
    return r


def test_versamenti_gia_eseguiti():
    # Versati 200 di 445: si regolarizzano 245. Sanzione 3,06, interessi 0,55 -> 248,61 -> 249
    r = con_versamenti(("acconto", "F604", "3918", D(200)))
    [v] = voci(r, "acconto", Pagamento(date(2027, 7, 10)))
    assert (v.residuo, v.ritardo.sanzione, v.ritardo.interessi, v.totale) == (245, D("3.06"), D("0.55"), 249)
    assert any("mancano 245,00" in n for n in note_di_stampa(r, "saldo"))
    # Versati 500 in acconto: al saldo restano 890,40 - 500 = 390,40
    r = con_versamenti(("acconto", "F604", "3918", D(500)))
    assert voci(r, "saldo")[0].totale == 390
    with pytest.raises(ErroreCaso, match="nulla"):
        righe_della_rata(r, "acconto")
    # Pagato tutto, e un versamento con un codice che nel calcolo non c'è
    r = con_versamenti(("acconto", "F604", "3918", D(445)), ("saldo", "F604", "3918", D(445)), ("saldo", "F604", "3916", D(10)))
    assert [v.totale for v in voci(r, "unica")] == [0, 0]
    assert any("tributo 3916" in n and "rimborso" in n for n in note_di_stampa(r, "unica"))


def test_note():
    r = risultato()
    assert any("si presume versato l'acconto di 445" in n for n in note_di_stampa(r, "saldo"))
    assert any("già contestato" in n for n in note_di_stampa(r, "acconto", Pagamento(date(2027, 6, 17))))
    assert not any("già contestato" in n for n in note_di_stampa(r, "acconto", Pagamento(GIUGNO)))


def test_pdf_con_erede_e_ravvedimento(tmp_path):
    pytest.importorskip("reportlab")
    persona = PERSONA | {"coobbligato": CF, "codice_coobbligato": "07"}
    f = tmp_path / "f24.pdf"
    scrivi_f24(risultato(persona=persona), "acconto", f, Pagamento(date(2027, 7, 10), variati=True))
    [pagina] = parole(f)
    assert pagina.count("X") == 6 and pagina.count("452") == 4  # ravvedimento, variati, acconto, per due copie
    for cambio in ({"codice_coobbligato": "7"}, {"codice_coobbligato": ""}, {"coobbligato": "ABC"}):
        with pytest.raises(ErroreCaso):
            scrivi_f24(risultato(persona=persona | cambio), "acconto", tmp_path / "no.pdf")
    percorso, _ = conserva_f24(tmp_path, risultato(), "acconto", Pagamento(date(2027, 7, 10)))
    assert "ravvedimento" in percorso.name and "sanzione 1,25% 5,56" in percorso.with_suffix(".txt").read_text(encoding="utf-8")


CASO = {"schema": 1, "anno": 2027, "contribuente": {"cognome": "Esempio", "codice_fiscale": CF}, "immobili": [
    {"comune": "F604", "categoria": "A/3", "rendita": 500, "aliquota": D("10.6"), "aliquota_acconto": D("10.6"),
     "uso": "comodato", "condizioni": ["familiare", "contratto", "residenza", "una_casa"]}],
    "versamenti": [{"rata": "acconto", "comune": "F604", "tributo": "3918", "importo": D("100.50")}]}


def test_caso_scritto_e_riletto_e_comando(tmp_path, capsys):
    pytest.importorskip("reportlab")
    f = tmp_path / "caso.toml"
    f.write_text(in_toml(CASO, []), encoding="utf-8")
    assert main(["f24", str(f), "--rata", "acconto", "--pagamento", "10/07/2027"]) == 0
    testo = capsys.readouterr().out
    # Metà di 890,40 = 445,20; acconto 222,60 -> 223; meno 100,50 = 122,50
    assert "dovuti 223,00, già versati 100,50" in testo and "imposta 122,50" in testo
    assert main(["ravvedimento", "445", "16/06/2027", "--pagamento", "10/07/2027"]) == 0
    assert "Totale: 451,55" in capsys.readouterr().out
    nuovo, note = porta_ad_anno(CASO, 2028)
    assert "versamenti" not in nuovo and "condizioni" not in nuovo["immobili"][0]
    assert any("confermare di nuovo" in n for n in note)


@pytest.mark.parametrize("sbagliato", [{"rata": "giugno"}, {"comune": "x"}, {"tributo": "1001"}, {"importo": "dieci"}, {"altro": 1}])
def test_versamenti_sbagliati(sbagliato):
    with pytest.raises(ErroreCaso, match="Versamento 1|versamento 1"):
        caso_da_dati(CASO | {"versamenti": [CASO["versamenti"][0] | sbagliato]})
