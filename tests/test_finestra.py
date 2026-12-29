"""La finestra, senza aprirla sullo schermo, e i suoi campi. Solo dati inventati."""
import os
from datetime import date
from decimal import Decimal as D

import pytest
from test_amn import TESTA, nuovo, scrivi

from mariaimuf24 import archivio as arch
from mariaimuf24.campi import a_testo, coppie_da_testo, coppie_in_testo, da_testo, primo_errore
from mariaimuf24.errori import ErroreCaso
from mariaimuf24.f24 import carattere_di_controllo

CF = "RSSNNA50C65E506"
CF += carattere_di_controllo(CF)


@pytest.mark.parametrize("campo, testo, atteso", [
    ("rendita", "1.234,56", D("1234.56")), ("rendita", "1234.5", D("1234.5")), ("rendita", "€ 500", D(500)),
    ("rendita", "1.234", "1.234"), ("rendita", "-5", "-5"), ("rendita", " ", None), ("aliquota", "10,6", D("10.6")),
    ("quota", "33,33", D("33.33")), ("quota", "50%", D(50)), ("quota", "1 / 3", "1/3"),
    ("dal", "1/3/2027", date(2027, 3, 1)), ("dal", "31/02/2027", "31/02/2027"), ("mesi_acconto", "6", 6),
    ("mesi_acconto", "7", "7"), ("descrizione", " Casa ", "Casa")])
def test_campi(campo, testo, atteso):
    assert da_testo(campo, testo) == atteso
    if isinstance(atteso, str) and campo not in ("descrizione",) and "/3" != atteso[1:]:
        assert atteso in primo_errore({"immobili": [{campo: atteso}]})
    else:
        assert primo_errore({"immobili": [{campo: atteso}]}) is None and da_testo(campo, a_testo(atteso)) == atteso


def test_coppie():
    assert coppie_da_testo("C/1 = 8,1; A/10=9") == {"C/1": D("8.1"), "A/10": D(9)}
    assert coppie_da_testo(coppie_in_testo({"C/1": D("8.1")})) == {"C/1": D("8.1")} and coppie_da_testo(" ") == {}
    with pytest.raises(ValueError):
        coppie_da_testo("C/1 8,1")


def test_aliquote_dello_studio(tmp_path):
    f = arch.salva_aliquote(tmp_path, "f604", "", 2026, "Delibera inventata", {"altri_fabbricati": D("9.5"), "aree": None},
                            {"C/1": D(8)}, {"locata": D(7)})
    arch.salva_aliquote(tmp_path, "F604", "Monteroni", 2027, "Altra \"delibera\"", {"altri_fabbricati": D(10)})
    t = arch.tomllib.loads(f.read_text(encoding="utf-8"), parse_float=D)
    assert t["2026"] == {"fonte": "Delibera inventata", "altri_fabbricati": D("9.5"), "per_categoria": {"C/1": 8},
                         "particolari": {"locata": 7}}
    assert t["2027"]["fonte"] == 'Altra "delibera"' and len(list((f.parent / "versioni").iterdir())) == 1
    prima = f.read_bytes()
    for codice, fonte, aliquote in (("F60", "x", {"aree": D(9)}), ("F604", " ", {"aree": D(9)}), ("F604", "x", {}),
                                    ("F604", "x", {"aree": D(106)}), ("F604", "x", {"gruppo_d": D(7)})):
        with pytest.raises(ErroreCaso):
            arch.salva_aliquote(tmp_path, codice, "", 2027, fonte, aliquote)
    assert f.read_bytes() == prima


# --- Finestra -----------------------------------------------------------------------------------------

@pytest.fixture
def f(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", os.environ.get("QT_QPA_PLATFORM", "offscreen"))
    pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
    pytest.importorskip("reportlab")
    from PySide6.QtWidgets import QApplication

    from mariaimuf24 import finestra as modulo
    app = QApplication.instance() or QApplication([])
    modulo.prepara(app)
    w = modulo.Finestra()
    w.messaggi, w.aperti = [], []
    w.errore = w.informa = w.messaggi.append
    w._apri_fuori = w.aperti.append
    w.chiedi_se_salvare = lambda: "no"
    w.chiedi = lambda *testi, **_: pytest.fail(f"domanda inattesa: {testi[0]}")   # una finestra di domanda fermerebbe le prove
    w.modulo = modulo
    w.usa_archivio(tmp_path / "clienti")
    yield w
    w.modificato = w.altri.modificato = False
    w._aliquote_lette = w._aliquote_scritte()
    w.close()


def compila(f, **campi):
    for campo, testo in campi.items():
        (f.persona if campo in f.persona else f.campi)[campo].setText(testo)


def caso_completo(f):
    f.anno.setValue(2027)
    f.crea_cliente({"cognome": "Rossi", "nome": "Anna", "codice_fiscale": CF})
    f.categoria.setCurrentText("A/3")
    f.importo.setText("500")
    compila(f, comune="F604", aliquota="10,6", aliquota_acconto="9")


def test_dal_cliente_nuovo_all_f24(f):
    caso_completo(f)
    # 500 x 1,05 x 160 = 84.000; annua 890,40; acconto 84.000 x 9 per mille / 2 = 378
    assert (f.v_acconto.text(), f.v_saldo.text()) == ("€ 378,00", "€ 512,00")
    f.rate["acconto"].setChecked(True)
    f.pagamento.setText("16/06/2027")
    f.vai(f.modulo.F24)
    assert f.v_f24.text() == "€ 378,00" and f.righe_f24.item(0, 1).text() == "3918"
    pdf = f.stampa()
    assert f.messaggi == [] and f.aperti == [pdf] and pdf.is_file() and not f.modificato
    assert {d.tipo for d in f.del_caso.documenti()} == {"caso", "calcolo", "F24"}
    assert f.stampati.count() == 1


def test_condizioni_del_comodato_e_dell_inagibile(f):
    caso_completo(f)
    assert f.riquadro_condizioni.isHidden()
    f.uso.setCurrentIndex(f.uso.findData("comodato"))
    assert not f.riquadro_condizioni.isHidden() and f.v_acconto.text() == "€ 378,00" and "NON applicata" in f.avvisi.text()
    visibili = [k for k, c in f.condizioni.items() if not c.contenitore.isHidden()]
    assert len(visibili) == 4 and {g for g, _ in visibili} == {"comodato"}
    for k in visibili:
        f.condizioni[k].setChecked(True)
    assert f.v_acconto.text() == "€ 189,00" and "NON applicata" not in f.avvisi.text()
    f.voci.setCurrentRow(0)
    f.voci.setCurrentRow(1)
    assert all(f.condizioni[k].isChecked() for k in visibili) and f.v_acconto.text() == "€ 189,00"
    f.uso.setCurrentIndex(0)
    assert "condizioni" not in f.dati["immobili"][0] and f.riquadro_condizioni.isHidden() and f.v_acconto.text() == "€ 378,00"
    f.riduzione.setCurrentIndex(f.riduzione.findData("inagibile"))
    for (gruppo, _), c in f.condizioni.items():
        c.setChecked(gruppo == "inagibile")
    assert f.v_acconto.text() == "€ 189,00" and len(f.dati["immobili"][0]["condizioni"]) == 2
    f.categoria.setCurrentText("terreno")
    assert f.risultato and f.riquadro_condizioni.isHidden() and "riduzione" not in f.dati["immobili"][0]
    f.esente.setCurrentIndex(1)
    assert f.risultato.righe[0].motivo_esenzione.startswith("Terreno di coltivatore")


def test_ravvedimento_e_versato(f):
    caso_completo(f)
    f.rate["acconto"].setChecked(True)
    f.pagamento.setText("10/07/2027")
    f.vai(f.modulo.F24)
    # 378 euro, 24 giorni: sanzione 1,25% = 4,725; interessi 0,845 -> 383,58 -> 384
    assert [f.righe_f24.item(0, k).text() for k in range(3, 9)] == ["378,00", "", "24 giorni", "4,73", "0,85", "384,00"]
    f.righe_f24.item(0, f.modulo.VERSATO).setText("178")
    assert f.dati["versamenti"][0]["importo"] == 178 and f.righe_f24.item(0, 8).text() == "203,00"
    f.erede.setChecked(True)
    assert f.righe_f24.item(0, 6).text() == "0,00" and f.v_f24.text() == "€ 200,00"
    f.erede.setChecked(False)
    f.righe_f24.item(0, f.modulo.VERSATO).setText("boh")
    assert "non è un importo" in f.messaggi.pop() and f.righe_f24.item(0, f.modulo.VERSATO).text() == "178,00"
    pdf = f.stampa()
    assert "ravvedimento" in pdf.name and pdf.with_suffix(".txt").is_file() and f.messaggi == []
    f.righe_f24.item(0, f.modulo.VERSATO).setText("")
    assert f.dati["versamenti"] == [] and f.v_f24.text() == "€ 384,00"
    f.pagamento.setText("boh")
    assert "giorno del pagamento" in f.note_f24.text() and not f.b_crea.isEnabled()


def test_erede_nel_contribuente(f):
    caso_completo(f)
    f.voci.setCurrentRow(0)
    compila(f, coobbligato=CF)
    f.qualita.setCurrentIndex(f.qualita.findData("07"))
    assert f.salva() and arch.leggi_dati(f.percorso)[0]["contribuente"]["codice_coobbligato"] == "07"
    f.voci.setCurrentRow(1)
    f.voci.setCurrentRow(0)
    assert f.qualita.currentData() == "07" and f.persona["coobbligato"].text() == CF


def test_errori_spiegati_e_dati_non_persi(f):
    caso_completo(f)
    f.importo.setText("1.234")
    assert "«1.234» non si capisce" in f.avvisi.text() and not f.b_stampa.isEnabled() and not f.salva()
    f.voci.setCurrentRow(0)
    f.voci.setCurrentRow(1)
    assert f.importo.text() == "1.234"
    f.importo.setText("1234")
    assert f.b_stampa.isEnabled() and f.salva()


def test_categoria_cambia_il_dato_richiesto(f):
    caso_completo(f)
    for categoria, campo in (("terreno", "reddito_dominicale"), ("area", "valore"), ("C/1", "rendita")):
        f.categoria.setCurrentText(categoria)
        i = f.dati["immobili"][0]
        assert i[campo] == 500 and len({"rendita", "reddito_dominicale", "valore"} & set(i)) == 1
    f.categoria.setCurrentText("D/8")
    f.contabile.setChecked(True)
    assert f.dati["immobili"][0]["valore"] == 500 and f.risultato
    f.uso.setCurrentIndex(f.uso.findData("concordato"))
    assert f.risultato is None and "canone concordato" in f.avvisi.text()


def test_aggiungere_e_togliere_immobili(f):
    caso_completo(f)
    f.aggiungi_immobile()
    assert f.dati["immobili"][1]["comune"] == "F604" and f.voci.count() == 3 and f.voci.currentRow() == 2
    f.togli_immobile()
    assert len(f.dati["immobili"]) == 1 and f.importo.text() == "500" and f.risultato
    f.togli_immobile()
    assert f.dati["immobili"] == [] and "almeno un immobile" in f.avvisi.text() and not f.b_togli.isEnabled()


def test_vecchio_archivio_anno_nuovo_e_note(f, tmp_path):
    vecchi = tmp_path / "vecchi"
    vecchi.mkdir()
    originale = scrivi(vecchi, nuovo())
    prima = originale.read_bytes()
    f.importa(vecchi)
    assert "File copiati: 1" in f.messaggi.pop() and f.elenco.count() == 1
    f.elenco.setCurrentRow(0)
    f.apri_documento()  # il vecchio file si apre come caso nuovo
    assert f.percorso.name == "2022.toml" and f.modificato and f.v_acconto.text() != "—"
    f.anno.setValue(2027)
    f.prepara_anno()
    assert f.percorso.name == "2027.toml" and f.note and not f.riquadro_note.isHidden()
    f.togli_note()
    f.categoria.setCurrentText("A/3")
    compila(f, aliquota="10,6", quota="1/2")
    assert f.salva() and arch.leggi_dati(f.percorso)[1] == [] and f.messaggi == []
    f.prepara_anno()  # c'è già: si apre
    assert f.dati["immobili"][0]["quota"] == "1/2" and originale.read_bytes() == prima


def test_importa_guidato(f, tmp_path, monkeypatch):
    """Primo utilizzo: archivio sbagliato rifiutato, poi cartella proposta, poi un file solo."""
    vecchi = tmp_path / "vecchi"
    (vecchi / "cliente").mkdir(parents=True)
    originale = scrivi(vecchi, nuovo())
    (vecchi / "cliente" / "foto.png").write_bytes(b"x")
    buono = f.archivio
    for sbagliata in (vecchi, vecchi / "cliente"):
        f.usa_archivio(sbagliata)
        assert "cartella vuota" in f.messaggi.pop() and f.archivio == buono
    (vecchi / "vuota").mkdir()
    f.usa_archivio(vecchi / "vuota")
    assert "fra i vecchi file" in f.messaggi.pop()
    f.archivio = None
    f.aggiorna_clienti()
    assert f.b_importa.isEnabled()
    monkeypatch.setattr(f.modulo.Path, "home", lambda: tmp_path / "casa")
    risposte = iter([0, 1])
    f.chiedi = lambda *_: next(risposte)
    monkeypatch.setattr(f.modulo.QFileDialog, "getOpenFileNames", lambda *_: ([str(originale)], ""))
    f.scegli_vecchi_file()
    assert f.archivio == tmp_path / "casa" / "Clienti mariaIMUF24" and "File copiati: 1" in f.messaggi.pop()
    assert f.cliente and f.elenco.count() == 1 and f.documenti.rowCount() == 1
    f.importa(vecchi / "vuota")
    assert "non ci sono file .amn" in f.messaggi.pop()


def test_archivio_sbagliato_ricordato(f, tmp_path):
    (tmp_path / "altro").mkdir()
    (tmp_path / "altro" / "foto.png").write_bytes(b"x")
    arch.IMPOSTAZIONI.write_text(f"archivio = {arch.in_valore(str(tmp_path / 'altro'))}\n", encoding="utf-8")
    w = f.modulo.Finestra()
    assert w.archivio is None and "contiene già altri file" in w.avviso_clienti.text() and w.b_importa.isEnabled()
    w.close()


def test_modifiche_non_salvate(f):
    caso_completo(f)
    f.chiedi_se_salvare = lambda: "annulla"
    assert not f.puo_lasciare_il_caso() and f.dati
    f.chiedi_se_salvare = lambda: "si"
    assert f.puo_lasciare_il_caso() and f.percorso.is_file()
    f.importo.setText("600")
    f.chiedi_se_salvare = lambda: "no"
    assert f.puo_lasciare_il_caso() and f.dati is None and not f.modificato


def test_scheda_aliquote(f):
    caso_completo(f)
    compila(f, aliquota="", aliquota_acconto="")
    assert "manca l'aliquota" in f.avvisi.text()
    f.vai(f.modulo.ALIQUOTE)
    assert f.codice_comune == "F604"
    f.anno_aliquote.setValue(2027)
    assert "non ancora inserite" in f.fonte_mostrata.text()
    f.aliquote["altri_fabbricati"].setText("dieci")
    f.salva_anno()
    f.aliquote["altri_fabbricati"].setText("10")
    f.salva_anno()
    assert "non si capisce" in f.messaggi[0] and "delibera" in f.messaggi[1]
    f.fonte.setText("Delibera inventata")
    f.salva_anno()
    assert len(f.messaggi) == 2 and f.risultato.righe[0].aliquota.per_mille == 10
    assert f.anni.item(0, 0).text() == "2027" and f.anni.item(0, 1).text() == "10"


def test_la_rotella_non_cambia_le_scelte(f):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication
    caso_completo(f)
    f.show()
    prima = dict(f.dati["immobili"][0])
    for w in (f.uso, f.riduzione, f.categoria, f.anno, f.anno_aliquote):
        QApplication.sendEvent(w, QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(), QPoint(0, -120), Qt.MouseButton.NoButton,
                                              Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
    assert f.dati["immobili"][0] == prima and f.anno.value() == 2027


def test_codice_fiscale_incompleto(f):
    f.crea_cliente({"cognome": "Rossi", "nome": "Anna", "codice_fiscale": CF[:15]})
    assert "non è completo" in f.messaggi[0] and f.dati is None and f.elenco.count() == 0


def test_anno_da_preparare(f):
    assert f.modulo.anno_da_preparare(date(2027, 6, 1)) == 2027 == f.modulo.anno_da_preparare(date(2026, 12, 17))


def test_salva_amn(f):
    assert not f.b_amn.isEnabled()
    caso_completo(f)
    domande = []
    f.chiedi = lambda testo, *a, **k: domande.append(testo) or 0
    percorso = f.salva_amn()
    assert percorso.suffix == ".amn" and percorso.parent == f.del_caso.cartella and not f.modificato
    assert f.messaggi == [] and f.aperti == [percorso.parent] and percorso.name in domande[0]
    assert {d.tipo for d in f.del_caso.documenti()} == {"caso", "calcolo", "amn"}
    f.mostra_cliente(f.del_caso)
    f.importo.setText("")
    assert not f.b_amn.isEnabled() and f.salva_amn() is None and "non è completo" in f.messaggi[-1]


def test_aliquote_dell_anno_prima(f):
    caso_completo(f)
    f.vai(f.modulo.ALIQUOTE)
    f.anno_aliquote.setValue(2027)
    assert f.b_anno_prima.isEnabled()
    f.carica_anno_prima()
    assert f.aliquote["altri_fabbricati"].text() == "10,6" and f.fonte.text() == "" and "2026" in f.fonte_mostrata.text()
    f.salva_anno()   # senza la delibera non si salva
    assert "delibera" in f.messaggi[-1] and "2027" not in f._tabella("F604")
    f.aliquote["altri_fabbricati"].setText("9")
    f.chiedi = lambda *a, **k: 1
    f.carica_anno_prima()
    assert f.aliquote["altri_fabbricati"].text() == "9"
    f.chiedi = lambda *a, **k: 0
    f.carica_anno_prima()
    assert f.aliquote["altri_fabbricati"].text() == "10,6"
    f.chiedi = lambda *a, **k: 1   # «Non salvare»: le caselle erano ancora da salvare
    f.anno_aliquote.setValue(2012)
    assert not f.b_anno_prima.isEnabled()


# --- Altri F24 ---

def riempi(foglio, dove, n, **campi):
    for campo, x in campi.items():
        w = foglio.righe[dove][n][campo]
        w.setChecked(x) if isinstance(x, bool) else w.setText(x)


def test_altri_f24_a_mano(f):
    from mariaimuf24.compila import compila as controlla
    from mariaimuf24.compila import leggi_modulo
    f.vai(f.modulo.MODULI)
    p = f.altri
    assert p.nome == "ordinario" and not p.b_crea.isEnabled()
    p.foglio.scrivi_persona({"codice_fiscale": CF, "cognome": "Rossi", "nome": "Anna", "sesso": "F", "data_nascita": date(1950, 3, 10)})
    riempi(p.foglio, "erario", 0, tributo="4001", rateazione="0101", anno="2026", debito="100,5")
    p.foglio.righe["erario"][0]["debito"].editingFinished.emit()
    assert p.foglio.righe["erario"][0]["debito"].text() == "100,50" and p.totale.text() == "€ 100,50"
    riempi(p.foglio, "locali", 1, ente="F604", tributo="3918", anno="2026", immobili="1", acconto=True)
    assert "riga 2: manca l'importo" in p.avviso.text() and not p.b_crea.isEnabled()
    riempi(p.foglio, "locali", 1, debito="300")
    assert p.b_crea.isEnabled() and p.foglio.somme["locali", "saldo"].text() == "300,00" and "domicilio" in p.note.text()
    pdf = p.crea()
    assert pdf.is_file() and f.aperti == [pdf] and not p.modificato and CF in pdf.parent.name
    [salvato] = [d for d in arch.Cliente(pdf.parent).documenti() if d.tipo == "modulo"]
    c = controlla(leggi_modulo(salvato.percorso))
    assert c.saldo == D("400.50") and c.righe["locali"][0]["acconto"]
    p.svuota()
    assert p.totale.text() == "—" and p.foglio.persona() == {}
    p.apri(salvato.percorso)
    assert controlla(p.foglio.leggi()).righe == c.righe and p.foglio.persona()["data_nascita"] == date(1950, 3, 10)


def test_altri_f24_elide_e_cliente(f):
    caso_completo(f)
    assert f.salva()
    f.vai(f.modulo.MODULI)
    p = f.altri
    p.foglio.testata["contribuente.codice_fiscale"].setText(CF)
    p.foglio.testata["contribuente.codice_fiscale"].editingFinished.emit()   # cliente già in archivio
    assert p.foglio.persona()["cognome"] == "Rossi"
    p.scegli("elide")
    assert p.foglio.persona()["codice_fiscale"] == CF   # cambiando modello la persona resta
    riempi(p.foglio, "versamenti", 0, tipo="F", codice="1501", anno="2026", debito="67")
    assert "codice del contratto" in p.avviso.text()
    riempi(p.foglio, "versamenti", 0, elementi="TMD13T001072500AB")
    assert p.b_crea.isEnabled() and "codice 63" in p.note.text()
    assert p.crea().is_file()
    f.modulo.PaginaModuli.puo_lasciare(p)


def test_dal_calcolo_agli_altri_f24(f):
    caso_completo(f)
    f.vai(f.modulo.F24)
    f.rate["acconto"].setChecked(True)
    f.pagamento.setText("16/06/2027")
    f.ritocca()
    assert f.altri.nome == "semplificato" and f.pagine.currentWidget() is f.altri and f.altri.totale.text() == "€ " + f.v_f24.text()[2:]
    assert not f.altri.scadenza.text() and "16/06/2027" in f.con_scadenza.text()   # facoltativa
    f.ordinario.setChecked(True)
    f.con_scadenza.setChecked(True)
    f.ritocca()
    assert f.altri.scadenza.text() == "16/06/2027" and f.altri.leggi()["scadenza"] == date(2027, 6, 16)
    assert f.altri.nome == "ordinario" and f.altri.foglio.leggi()["locali"][0]["ente"] == "F604"
    assert f.stampa().is_file()
    f.altri.cambiato()
    f.chiedi = lambda *_: -1   # non vuole perdere quello che ha scritto
    f.altri.svuota()
    assert f.altri.foglio.leggi()["locali"][0]
    f.altri.modificato = False


def test_caselle_dentro_il_modello(f):
    """Nessuna casella esce dal foglio o ne copre un'altra."""
    f.vai(f.modulo.MODULI)
    for nome in ("ordinario", "semplificato", "elide"):
        f.altri.scegli(nome)
        posti = [w.geometry() for w, *_ in f.altri.foglio.posti]
        assert all(f.altri.foglio.rect().contains(g) for g in posti)
        assert not any(a.intersects(b) for i, a in enumerate(posti) for b in posti[i + 1:])


def test_rifai_tutti_dall_archivio_vecchio(f, tmp_path, monkeypatch):
    from mariaimuf24.archivio import vecchi_ricordati
    m, vecchi = f.modulo, tmp_path / "vecchi"
    for nome, anno in (("ALFA", 2026), ("BETA", 2025)):
        (vecchi / nome).mkdir(parents=True)
        scrivi(vecchi / nome, nuovo(), anno=anno, testa=TESTA.replace("ESEMPIO", nome))
    chieste, visti = [], []
    monkeypatch.setattr(m.QFileDialog, "getExistingDirectory", lambda *_: chieste.append(1) or str(vecchi))
    monkeypatch.setattr(m.SceltaBlocco, "exec", lambda d: visti.append(d.dal.itemText(0)) or m.QDialog.DialogCode.Accepted)

    def elenco(d):
        visti.append([d.tabella.item(0, k).text() for k in range(4)])
        d.apri()
        return True
    monkeypatch.setattr(m.ElencoBlocco, "exec", elenco)
    f.anno.setValue(2027)
    assert "2027" in f.b_tutti.text()
    f.b_tutti.click()
    assert visti[0] == "Chi ha un calcolo del 2026: 1 cliente" and visti[1][:2] == ["ALFA NICOLÒ NINO", "Creato"] and "*" in visti[1][3]
    assert f.pagine.currentIndex() == m.CALCOLO and f.dati["anno"] == 2027 and f.elenco.count() == 1
    assert vecchi_ricordati() == vecchi.resolve()
    f.b_tutti.click()
    assert len(chieste) == 1 and visti[3][1] == "C'era già"   # la seconda volta la cartella non si chiede


def test_rifai_tutti_cambia_cartella_o_annulla(f, tmp_path, monkeypatch):
    m = f.modulo
    chieste, risposte = [], iter((m.SceltaBlocco.CAMBIA, m.QDialog.DialogCode.Rejected))
    monkeypatch.setattr(m.QFileDialog, "getExistingDirectory", lambda *_: chieste.append(1) or str(tmp_path / "vuota"))
    (tmp_path / "vuota").mkdir()
    monkeypatch.setattr(m.SceltaBlocco, "exec", lambda d: next(risposte))
    f.rifai_tutti()
    assert len(chieste) == 2 and not f.elenco.count()


def test_prospetto_per_il_cliente(f, monkeypatch):
    caso_completo(f)
    f.vai(f.modulo.F24)
    monkeypatch.setattr(f, "chiedi_studio", lambda: None)
    assert f.stampa_prospetto() is None and not f.aperti   # annullata la domanda, non si crea niente
    monkeypatch.setattr(f, "chiedi_studio", lambda: "Studio di prova\n\nVia Inventata 1")
    pdf = f.stampa_prospetto()
    assert pdf.is_file() and f.aperti == [pdf]
    monkeypatch.setattr(f, "chiedi_studio", lambda: pytest.fail("chiesta due volte"))
    assert f.stampa_prospetto() != pdf
    assert "Prospetto per il cliente" in [f.documenti.item(n, 1).text() for n in range(f.documenti.rowCount())]
    assert f.stampati.count() == 0   # non è un F24
