"""Passaggi fra modelli, clienti e comuni senza perdere o mescolare quello che si è scritto. Solo dati inventati."""
from test_finestra import CF, D, caso_completo, f, riempi  # noqa: F401  f è la finestra di prova

ANNA = {"codice_fiscale": CF, "cognome": "Rossi", "nome": "Anna"}
BRUNO = {"codice_fiscale": "12345678903", "cognome": "Bianchi Srl"}


def f24(p, modello, persona):
    p.scegli(modello)
    p.foglio.scrivi_persona(persona)
    riempi(p.foglio, "righe" if modello == "semplificato" else "locali", 0, ente="F604", tributo="3918", anno="2026", immobili="1",
           acconto=True, debito="300")


def test_stampare_un_modello_non_dimentica_l_altro(f):
    p = f.altri
    p.scegli("ordinario")
    f24(p, "ordinario", ANNA)
    p.scegli("elide")
    riempi(p.foglio, "versamenti", 0, tipo="F", codice="1501", anno="2026", debito="67", elementi="TMD13T001072500AB")
    assert p.crea()
    assert p.modificato   # l'ordinario non è ancora stampato


def test_righe_di_un_altro_cliente(f):
    p = f.altri
    f24(p, "ordinario", ANNA)
    assert p.crea()
    p.scegli("elide")
    p.foglio.scrivi_persona(BRUNO)
    p.scegli("ordinario")
    assert p.foglio.persona()["cognome"] == "Bianchi Srl" and not p.foglio.leggi()["locali"][0]


def test_f24_di_un_altro_non_stampato(f):
    p = f.altri
    f24(p, "ordinario", ANNA)
    p.scegli("elide")
    p.foglio.scrivi_persona(BRUNO)
    domande = []
    f.chiedi = lambda testo, *risposte, **_: domande.append((testo, risposte)) or -1
    p.scegli("ordinario")   # Annulla: resta dov'è
    assert p.nome == "elide" and p.scelte.checkedButton().text().startswith("ELIDE") and "Rossi" in domande[0][0]
    f.chiedi = lambda *_, **__: 0
    p.scegli("ordinario")   # riprende quello di Rossi, con i suoi tributi
    assert p.foglio.persona()["cognome"] == "Rossi" and p.foglio.leggi()["locali"][0]["debito"] == "300" and p.modificato
    p.scegli("elide")
    p.foglio.scrivi_persona(BRUNO)
    f.chiedi = lambda *_, **__: 1
    p.scegli("ordinario")   # ricomincia per Bianchi
    assert p.foglio.persona()["cognome"] == "Bianchi Srl" and not p.foglio.ha_righe()


def test_stessa_persona_righe_conservate(f):
    p = f.altri
    f24(p, "ordinario", ANNA)
    p.scegli("elide")
    p.scegli("ordinario")
    assert p.foglio.leggi()["locali"][0]["debito"] == "300"


def test_senza_nome_non_cancella_quello_dell_altro_modello(f):
    p = f.altri
    f24(p, "ordinario", ANNA)
    p.scegli("elide")
    p.foglio.scrivi_persona({"nome": "Bruno"})
    p.scegli("ordinario")
    assert p.foglio.persona()["cognome"] == "Rossi" and p.foglio.ha_righe()


def test_prendere_un_altro_cliente_con_righe_scritte(f):
    caso_completo(f)   # il cliente è Rossi
    assert f.salva()
    p, domande = f.altri, []
    for risposta, cognome, righe in ((-1, "Bianchi Srl", True), (1, "Rossi", True), (0, "Rossi", False)):
        p.modificato = False
        p._mostra({"modello": "ordinario"})
        f24(p, "ordinario", BRUNO)
        f.chiedi = lambda testo, *_, **__: domande.append(testo) or risposta
        p.prendi_cliente()
        assert (p.foglio.persona()["cognome"], p.foglio.ha_righe()) == (cognome, righe)
    assert len(domande) == 3 and "Bianchi Srl" in domande[0]


def scrivi_aliquota(f):
    caso_completo(f)
    f.vai(f.modulo.ALIQUOTE)
    f.anno_aliquote.setValue(2027)
    f.aliquote["altri_fabbricati"].setText("10")
    f.fonte.setText("Delibera inventata")


def test_aliquote_non_salvate_annulla(f):
    scrivi_aliquota(f)
    f.chiedi = lambda *_, **__: -1
    f.vai(f.modulo.CALCOLO)
    f.vai(f.modulo.ALIQUOTE)   # cambiare scheda non cancella
    f.anno_aliquote.setValue(2026)
    riga = next(n for n in range(f.comuni.count()) if n != f.comuni.currentRow())
    f.comuni.setCurrentRow(riga)
    assert f.anno_aliquote.value() == 2027 and f.codice_comune == "F604" and f.comuni.currentRow() != riga
    assert f.aliquote["altri_fabbricati"].text() == "10" and not f.close()


def test_aliquote_non_salvate_salva_o_lascia(f):
    scrivi_aliquota(f)
    f.chiedi = lambda *_, **__: 0
    f.anno_aliquote.setValue(2026)   # salva il 2027, poi mostra il 2026
    assert f.anno_aliquote.value() == 2026 and f._tabella("F604")["2027"]["altri_fabbricati"] == D(10) and not f.aliquote_da_salvare()
    f.aliquote["altri_fabbricati"].setText("1")
    riga = next(n for n in range(f.comuni.count()) if n != f.comuni.currentRow())
    codice = f.comuni.item(riga).data(f.modulo.Qt.ItemDataRole.UserRole)
    f.chiedi = lambda *_, **__: 1
    f.comuni.setCurrentRow(riga)
    assert f.codice_comune == codice == f.comuni.currentItem().data(f.modulo.Qt.ItemDataRole.UserRole) and not f.aliquote_da_salvare()
    assert f._tabella("F604").get("2026", {}).get("altri_fabbricati") != D(1)
