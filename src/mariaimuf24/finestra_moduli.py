"""Scheda «Altri F24»: il modello ufficiale a video, da riempire casella per casella.

Le caselle stanno dove le mette `moduli.py`, le stesse misure della stampa. Controlli e totali li fa `compila.py`.
"""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QRadioButton, QScrollArea,
                               QStackedWidget, QVBoxLayout, QWidget)

from .archivio import cartella_cliente, cerca_clienti, conserva_modulo, contribuente_di
from .campi import a_testo, da_testo
from .compila import FORMATI, LARGHEZZA, codici, compila, importo, leggi_modulo, modello_di
from .errori import ErroreCaso
from .moduli import DETRAZIONE, MODELLI, PASSO, Campo, Modello, Riquadro
from .norme import norme
from .pezzi import etichetta, pulsante, riga
from .resoconto import euro

NOMI = {"codice_fiscale": "Codice fiscale", "cognome": "Cognome o denominazione", "sesso": "Sesso, M o F", "data_nascita": "Data di nascita",
        "comune_nascita": "Comune o Stato estero di nascita", "provincia_nascita": "Provincia, sigla. EE per l'estero",
        "comune_domicilio": "Comune del domicilio fiscale", "provincia_domicilio": "Provincia, sigla",
        "indirizzo_domicilio": "Via e numero", "coobbligato": "Codice fiscale di erede, tutore o altra parte",
        "codice_coobbligato": "Chi è il coobbligato", "debito": "Importo da pagare", "credito": "Credito da usare",
        "ufficio": "Codice ufficio", "atto": "Codice atto", "elementi": "Elementi identificativi", "a": "Fino al mese", "da": "Dal mese"}


def di_chi(persona: dict) -> str:
    """Codice fiscale o, se manca, cognome: per capire se due fogli sono della stessa persona."""
    return "".join(str(persona.get("codice_fiscale") or persona.get("cognome") or "").split()).upper()


class Foglio(QWidget):
    """Un modello con le sue caselle. Si allarga con la finestra."""

    def __init__(self, modello: Modello, pagina: "PaginaModuli"):
        super().__init__()
        self.modello, self.pagina = modello, pagina
        self.modificato = False   # scritto e non ancora stampato
        self.sfondo = QLabel(self, pixmap=QPixmap(str(modello.immagine)), scaledContents=True)
        self.posti: list[tuple[QWidget, float, float, float, float]] = []   # casella, x, y, larghezza, altezza in punti
        self.testata: dict[str, QWidget] = {}
        self.righe: dict[str, list[dict[str, QWidget]]] = {}
        self.somme: dict[tuple[str, str], QLabel] = {}
        for r in modello.testata:
            self.testata[r.campo.nome] = self._casella(r)
        for s in modello.sezioni:
            self.righe[s.nome] = [
                {c.nome: self._casella(Riquadro(c, s.y + PASSO * n, PASSO), f"{s.titolo}, riga {n + 1}, ", s.nome) for c in s.campi
                 if not (s.nome == "altri_enti" and c.nome == "ente" and n)} for n in range(s.righe)]   # la casella dell'ente è una
            if s.nome == "locali":
                self.testata["detrazione"] = self._casella(DETRAZIONE)
            if s.totali:
                for c in (*(c for c in s.campi if c.modo == "importo"), Campo("saldo", 494.9, 574.3)):
                    self.somme[s.nome, c.nome] = self._somma(c.x, c.destra, s.totali)
        self.somme["", "saldo"] = self._somma(*modello.totale)

    def _casella(self, r: Riquadro, dove: str = "", sezione: str = "") -> QWidget:
        c = r.campo
        breve = c.nome.rpartition(".")[2]
        nome = dove + NOMI.get(breve, breve.replace("_", " "))
        if c.modo == "spunta":
            w = QPushButton("", self, checkable=True)
            w.toggled.connect(lambda acceso, w=w: w.setText("X" if acceso else ""))
            w.toggled.connect(self.pagina.cambiato)
        else:
            w = QLineEdit(self)
            w.textChanged.connect(self.pagina.cambiato)
            if c.modo == "importo":
                w.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                w.editingFinished.connect(lambda w=w: self._sistema_importo(w))
            elif c.modo != "testo":
                w.setAlignment(Qt.AlignmentFlag.AlignCenter)
            if breve == "codice_fiscale":
                w.editingFinished.connect(self.pagina.riconosci)
        w.setObjectName("casella")
        w.setAccessibleName(nome)
        w.setProperty("aiuto", self._aiuto(nome, c, sezione, breve))
        w.installEventFilter(self.pagina)
        self.posti.append((w, c.x, r.y, c.destra - c.x, r.alto - 0.8))
        return w

    def _aiuto(self, nome: str, c: Campo, sezione: str, breve: str) -> str:
        spiega = c.aiuto or (FORMATI.get(f"{sezione}.{breve}") or FORMATI.get(breve) or ("", ""))[1]
        testo = nome + (f"\n{spiega}" if spiega else "\nEuro e centesimi, es. 1234,56" if c.modo == "importo" else "")
        voci = {"codice_coobbligato": "secondo_codice_fiscale", "tipo": "elide_tipi"}.get(breve)
        if breve == "codice" and self.modello.nome == "elide":
            testo, voci = testo + "\nAffitti:", "elide_affitti"
        elenco = codici()[voci]["codici"] if voci else {}
        if breve == "tributo" and sezione in ("erario", "righe"):
            elenco = elenco | codici()["erario_atti_privati"]["codici"] | codici()["erario_avvisi"]["codici"]
        if breve == "tributo" and sezione in ("locali", "righe"):
            elenco = elenco | {k: "IMU, " + v[0].lower() + v[1:] for k, v in norme()["tributi"].items()}
        return testo + "".join(f"\n{k}  {v}" for k, v in elenco.items())

    def _somma(self, x: float, destra: float, y: float) -> QLabel:
        w = QLabel(self, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        w.setObjectName("somma")
        self.posti.append((w, x, y, destra - x - 2, PASSO))
        return w

    @staticmethod
    def _sistema_importo(w: QLineEdit):
        try:
            if n := importo(w.text()):
                w.setText(f"{n:.2f}".replace(".", ","))
        except ErroreCaso:
            pass   # resta com'è scritto: lo segnala la nota a destra

    def adatta(self, larghezza: int):
        k = larghezza / LARGHEZZA
        self.setFixedSize(larghezza, round(self.modello.alto_video * k))
        self.sfondo.setGeometry(0, 0, self.width(), self.height())
        for w, x, y, largo, alto in self.posti:
            w.setGeometry(round(x * k) + 1, round(y * k) + 1, round(largo * k) - 2, round(alto * k) - 1)
        self.setStyleSheet(f"#casella, #somma {{ font-size: {max(10, round(8.2 * k))}px; }}")

    # --- Dati ---

    @staticmethod
    def _valore(w: QWidget):
        return w.isChecked() if isinstance(w, QPushButton) else w.text().strip()

    @staticmethod
    def _scrivi(w: QWidget, x):
        if isinstance(w, QPushButton):
            w.setChecked(bool(x))
        else:
            w.setText(a_testo(x))
            w.setCursorPosition(0)

    def leggi(self) -> dict:
        """I dati come li vuole `compila`. Le righe vuote restano, così i numeri di riga sono quelli a video."""
        dati: dict = {"modello": self.modello.nome, "contribuente": {}}
        for nome, w in self.testata.items():
            if x := self._valore(w):
                gruppo, punto, breve = nome.rpartition(".")
                (dati[gruppo] if punto else dati)[breve] = da_testo("dal", x) if breve == "data_nascita" else x
        for nome, righe in self.righe.items():
            dati[nome] = [{k: x for k, w in r.items() if (x := self._valore(w))} for r in righe]
        for r in dati.get("altri_enti", [])[1:]:
            if r and "ente" in dati["altri_enti"][0]:
                r["ente"] = dati["altri_enti"][0]["ente"]
        return dati

    def scrivi(self, dati: dict):
        for s in self.modello.sezioni:
            if len(dati.get(s.nome) or []) > s.righe:
                raise ErroreCaso(f"{s.titolo}: le righe sono {len(dati[s.nome])} e in un foglio ce ne stanno {s.righe}. A video se ne modifica "
                                 "uno per volta: il PDF con più fogli si crea dalla scheda F24 o dal comando compila-f24.")
        for nome, w in self.testata.items():
            gruppo, punto, breve = nome.rpartition(".")
            self._scrivi(w, ((dati.get(gruppo) or {}) if punto else dati).get(breve))
        for nome, righe in self.righe.items():
            elenco = dati.get(nome) or []
            for n, r in enumerate(righe):
                valori = elenco[n] if n < len(elenco) else {}
                for k, w in r.items():
                    x = valori.get(k)
                    self._scrivi(w, None if x == 0 else x)
                    if x and isinstance(w, QLineEdit) and k in ("debito", "credito", "detrazione"):
                        self._sistema_importo(w)
        if "detrazione" in self.testata:
            totale = importo(dati.get("detrazione")) + sum(importo(r.get("detrazione")) for r in dati.get("locali") or [])
            self._scrivi(self.testata["detrazione"], totale or None)

    def persona(self) -> dict:
        return self.leggi()["contribuente"]

    def chi(self) -> str:
        """Di chi è il foglio: serve a non mescolare due clienti."""
        return di_chi(self.persona())

    def ha_righe(self) -> bool:
        dati = self.leggi()
        return any(r for s in self.modello.sezioni for r in dati[s.nome])

    def scrivi_persona(self, persona: dict, solo_vuoti: bool = False):
        for nome, w in self.testata.items():
            gruppo, punto, breve = nome.rpartition(".")
            if punto and not (solo_vuoti and self._valore(w)):
                self._scrivi(w, persona.get(breve))

    def totali(self) -> Decimal:
        """Aggiorna le somme a video, anche quando il modello non è ancora completo."""
        saldo = Decimal(0)
        for nome, righe in self.righe.items():
            somme = {"debito": Decimal(0), "credito": Decimal(0)}
            for r in righe:
                for k in somme:
                    try:
                        somme[k] += importo(r[k].text()) if k in r else 0
                    except ErroreCaso:
                        pass
            somme["saldo"] = somme["debito"] - somme["credito"]
            saldo += somme["saldo"]
            for k, x in somme.items():
                if (nome, k) in self.somme:
                    self.somme[nome, k].setText(euro(x) if any(somme.values()) else "")
        self.somme["", "saldo"].setText(euro(saldo) if saldo else "")
        return saldo


class PaginaModuli(QWidget):
    def __init__(self, finestra):
        super().__init__(objectName="pagina")
        self.finestra = finestra
        self._riempio = False
        self.fogli: dict[str, Foglio] = {}
        colonne = QHBoxLayout(self)
        colonne.setContentsMargins(24, 20, 24, 16)
        colonne.setSpacing(24)
        sinistra = QVBoxLayout()
        self.scelte = QButtonGroup(self)
        bottoni = []
        for n, m in enumerate(MODELLI.values()):
            b = QRadioButton(m.titolo.removeprefix("F24 ").capitalize() if m.nome != "elide" else "ELIDE (affitti e altro)")
            self.scelte.addButton(b, n)
            bottoni.append(b)
        bottoni[0].setChecked(True)
        self.scelte.idClicked.connect(lambda n: self.scegli(list(MODELLI)[n]))
        self.b_cliente = pulsante("Dati del cliente", self.prendi_cliente, "Scrive i dati del cliente scelto nella scheda Clienti.")
        self.b_apri = pulsante("Apri…", self.scegli_file, "Riapre un F24 compilato qui o preparato da un'IA (.toml).")
        self.b_svuota = pulsante("Svuota", self.svuota)
        sinistra.addLayout(riga(*bottoni))
        self.scadenza = QLineEdit(placeholderText="gg/mm/aaaa", toolTip="Facoltativa. Si scrive in piccolo in alto, come promemoria per chi paga.")
        self.scadenza.setMaximumWidth(120)
        self.scadenza.setAccessibleName("Scadenza, facoltativa")
        self.scadenza.textChanged.connect(self.cambiato)
        sinistra.addLayout(riga(self.b_cliente, self.b_apri, self.b_svuota, QLabel("Scadenza (facoltativa)"), self.scadenza))
        self.pila = QStackedWidget()
        self.zona = QScrollArea(widgetResizable=False, frameShape=QFrame.Shape.NoFrame)
        self.zona.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.zona.setWidget(self.pila)
        self.zona.viewport().installEventFilter(self)
        sinistra.addWidget(self.zona, 1)
        colonne.addLayout(sinistra, 1)
        crema = QFrame(objectName="crema")
        crema.setFixedWidth(300)
        c = QVBoxLayout(crema)
        c.setContentsMargins(20, 18, 20, 18)
        self.totale = etichetta("—", "totale")
        self.b_crea = pulsante("Crea il PDF", self.crea, "Mette il PDF nella cartella del cliente, insieme ai dati per riaprirlo.", True)
        self.avviso = etichetta("", "errore")
        self.aiuto, self.note = etichetta("Con un clic su una casella qui compare la sua spiegazione."), etichetta()
        for w in (etichetta("Da versare"), self.totale, self.b_crea, self.avviso):
            c.addWidget(w)
        dentro = QWidget()
        d = QVBoxLayout(dentro)
        d.setContentsMargins(0, 0, 0, 0)
        for w in (etichetta("Casella", "sezione"), self.aiuto, etichetta("Da controllare", "sezione"), self.note):
            d.addWidget(w)
        d.addStretch()
        dentro.setObjectName("dentro")
        dentro.setStyleSheet("#dentro { background: transparent; }")
        laterale = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        laterale.setWidget(dentro)
        c.addWidget(laterale, 1)
        colonne.addWidget(crema)
        self.nome = ""

    # --- Il foglio a video ---

    @property
    def foglio(self) -> Foglio:
        if not self.nome:
            self.scegli("ordinario")
        return self.fogli[self.nome]

    @property
    def modificato(self) -> bool:
        """Vero se almeno un modello, anche non a video, non è ancora stampato."""
        return any(foglio.modificato and foglio.ha_righe() for foglio in self.fogli.values())

    @modificato.setter
    def modificato(self, valore: bool):
        for foglio in ([self.foglio] if valore else self.fogli.values()):
            foglio.modificato = valore

    def scegli(self, nome: str, con_persona: bool = True):
        """Cambia modello tenendo i dati della persona. Le righe di ogni modello restano dove sono, se sono della stessa persona."""
        if nome == self.nome:
            return
        persona = self.foglio.persona() if self.nome and con_persona else {}
        altro, qui = self.fogli.get(nome), self.foglio.chi() if self.nome else ""
        if altro and altro.ha_righe() and altro.chi() and not qui:
            persona = {}   # qui non c'è ancora un nome: quello dell'altro modello non si cancella
        elif persona and altro and altro.ha_righe() and altro.chi() and altro.chi() != qui:
            # Sull'altro modello c'è l'F24 di un'altra persona: mai i suoi tributi sotto questo nome.
            risposta = 1
            if altro.modificato:
                suo, questo = (p.get("cognome") or p.get("codice_fiscale") for p in (altro.persona(), persona))
                risposta = self.finestra.chiedi(f"In questo modello c'è un F24 di {suo}, non ancora stampato.", f"Riprendi quello di {suo}",
                                                f"Ricomincia per {questo}")
            if risposta < 0:
                self.scelte.button(list(MODELLI).index(self.nome)).setChecked(True)
                return
            if risposta == 0:
                persona = {}
            else:
                self._riempio = True
                altro.scrivi({"modello": nome})
                self._riempio = altro.modificato = False
        self._riempio = True
        if nome not in self.fogli:
            self.fogli[nome] = Foglio(MODELLI[nome], self)
            self.pila.addWidget(self.fogli[nome])
        self.nome = nome
        self.scelte.button(list(MODELLI).index(nome)).setChecked(True)
        if persona:
            self.foglio.scrivi_persona(persona)
        self.pila.setCurrentWidget(self.foglio)
        self._riempio = False
        self._adatta()
        self._dal_contribuente()
        self.aggiorna()

    def leggi(self) -> dict:
        dati = self.foglio.leggi()
        if scadenza := self.scadenza.text().strip():
            dati["scadenza"] = da_testo("dal", scadenza)
        return dati

    def _dal_contribuente(self):
        """La parte della banca resta sopra: si comincia dal contribuente."""
        self.zona.verticalScrollBar().setValue(round((self.foglio.modello.testata[0].y - 28) * self.foglio.width() / LARGHEZZA))

    def _adatta(self):
        if self.nome:
            self.foglio.adatta(min(1250, max(860, self.zona.viewport().width())))
            self.pila.setFixedSize(self.foglio.size())

    def eventFilter(self, oggetto, evento):
        if evento.type() == QEvent.Type.Resize and oggetto is self.zona.viewport():
            self._adatta()
        elif evento.type() == QEvent.Type.FocusIn and oggetto.property("aiuto"):
            self.aiuto.setText(oggetto.property("aiuto"))
            self.zona.ensureWidgetVisible(oggetto, 30, 60)
        return False

    def cambiato(self, *_):
        if not self._riempio:
            self.foglio.modificato = True
            self.aggiorna()

    def aggiorna(self):
        foglio = self.foglio
        saldo = foglio.totali()
        self.b_cliente.setEnabled(self.finestra.cliente is not None)
        self.totale.setText(f"€ {euro(saldo)}" if saldo else "—")
        dati, avviso, note = self.leggi(), "", []
        pieno = any(r for s in foglio.modello.sezioni for r in dati[s.nome])
        try:
            note = compila(dati).note if pieno else []
        except ErroreCaso as errore:
            avviso = str(errore).replace("`", "").replace(", fra virgolette", "").replace(" fra virgolette", "")
        self.avviso.setText(avviso)
        self.avviso.setVisible(bool(avviso))
        self.note.setText("\n".join(f"• {n}" for n in note) if pieno else "Riempire le caselle come sul modello di carta. I totali si fanno da soli.")
        self.b_crea.setEnabled(pieno and not avviso)

    # --- Dati della persona ---

    def riconosci(self):
        """Con il codice fiscale di un cliente già in archivio, riempie le caselle vuote."""
        cf = self.foglio.persona().get("codice_fiscale", "").upper()
        if len(cf) < 11 or self.foglio.persona().get("cognome") or not self.finestra.archivio:
            return
        trovati = [c for c in cerca_clienti(self.finestra.archivio, cf) if c.codice_fiscale == cf]
        if len(trovati) == 1:
            self.foglio.scrivi_persona(contribuente_di(trovati[0]), solo_vuoti=True)

    def prendi_cliente(self):
        if not self.finestra.cliente:
            return
        persona, prima = contribuente_di(self.finestra.cliente), self.foglio.persona()
        if self.foglio.ha_righe() and self.foglio.chi() and self.foglio.chi() != di_chi(persona):
            risposta = self.finestra.chiedi(f"Le righe già scritte sono di {prima.get('cognome') or prima.get('codice_fiscale')}. "
                                            f"Che cosa fare per {persona.get('cognome') or self.finestra.cliente.nome}?",
                                            "Svuota le righe", "Tieni le righe")
            if risposta < 0:
                return
            if risposta == 0:
                self._mostra({"modello": self.nome})
        self.foglio.scrivi_persona(persona)

    # --- File ---

    def puo_lasciare(self, nome: str = "") -> bool:
        """Con un nome guarda solo quel modello, altrimenti tutti."""
        foglio = self.fogli.get(nome)
        return not (foglio is not None and foglio.modificato and foglio.ha_righe() if nome else self.modificato) or self.finestra.chiedi(
            "Nella scheda «Altri F24» c'è un F24 non ancora stampato. Se vai avanti si perde.", "Vai avanti") == 0

    def svuota(self):
        if self.puo_lasciare(self.foglio.modello.nome):
            self._mostra({"modello": self.nome})

    def mostra(self, dati: dict):
        """Apre un F24 già compilato: dal calcolo dell'IMU, da un file o dall'archivio."""
        if self.puo_lasciare(modello_di(dati).nome):
            self._mostra(dati)
            self.finestra.vai(self.finestra.pagine.indexOf(self))

    def _mostra(self, dati: dict):
        self.scegli(modello_di(dati).nome, con_persona=False)
        self._riempio = True
        try:
            self.foglio.scrivi(dati)
            self.scadenza.setText(a_testo(dati.get("scadenza")))
        finally:
            self._riempio = False
        self.foglio.modificato = False
        self._dal_contribuente()
        self.aggiorna()

    def apri(self, percorso: Path):
        try:
            self.mostra(leggi_modulo(percorso))
        except (OSError, ValueError, AttributeError) as errore:
            self.finestra.errore(f"Questo file non si apre. {errore}")

    def scegli_file(self):
        inizio = self.finestra.cliente.cartella if self.finestra.cliente else self.finestra.archivio or Path.home()
        if scelto := QFileDialog.getOpenFileName(self, "F24 da riaprire", str(inizio), "F24 compilati (*.toml)")[0]:
            self.apri(Path(scelto))

    def crea(self) -> Path | None:
        f, dati = self.finestra, self.leggi()
        try:
            compila(dati)
            if not f._archivio_pronto():
                return None
            cliente = cartella_cliente(f.archivio, dati["contribuente"])
            percorso, fogli = conserva_modulo(cliente.cartella, dati)
        except (OSError, ValueError) as errore:
            f.errore(f"F24 non creato. {errore}")
            return None
        self.foglio.modificato = False
        f.statusBar().showMessage(f"F24 salvato nella cartella {cliente.nome}: {percorso.name}")
        f.aggiorna_clienti()
        f._apri_fuori(percorso)
        return percorso
