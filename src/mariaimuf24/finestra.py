"""Finestra di mariaIMUF24 (PySide6): Clienti, Calcolo, Aliquote, F24, Altri F24 (in `finestra_moduli.py`).

Mostra i risultati del motore e non contiene regole di calcolo. Tutto resta sul computer: non usa la rete.
"""
from __future__ import annotations

import sys
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QKeySequence, QPalette, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame,
    QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
    QProgressDialog, QPushButton, QRadioButton, QScrollArea, QSpinBox, QStackedWidget, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from . import DEDICA, NOME, __version__
from .archivio import (CODICE_FISCALE, FATTISPECIE, Cliente, Documento, aliquote_dello_studio, anno_nuovo, apri_archivio, archivio_scelto,
                       cartella_cliente, cerca_clienti, conserva_amn, conserva_calcolo, conserva_f24, conserva_prospetto, importa_archivio, leggi_dati,
                       ricorda_studio, ricorda_vecchi, salva_aliquote, salva_caso, scegli_archivio, studio_ricordato, vecchi_ricordati)
from .blocco import Blocco, clienti_per_anno, rifai_per_anno
from .calcolo import Risultato, calcola
from .campi import a_testo, coppie_da_testo, coppie_in_testo, da_testo, primo_errore
from .caso import SCHEMA, caso_da_dati
from .errori import ErroreCaso
from .f24 import modulo_imu, note_di_stampa, righe_della_rata, scadenza_di
from .finestra_blocco import ElencoBlocco, SceltaBlocco
from .finestra_moduli import PaginaModuli
from .norme import CARTELLA, CODICE_COMUNE, norme, tabella_comune
from .pezzi import ARANCIO, BLU, CREMA, GHIACCIO, STILE, etichetta, pulsante, riga  # noqa: F401
from .ravvedimento import RATE, Pagamento, voci
from .resoconto import AVVERTENZA, euro

USI = {"altro": "Altro: seconda casa, affittato, sfitto", "abitazione_principale": "Abitazione principale",
       "pertinenza": "Pertinenza dell'abitazione principale", "comodato": "Comodato a genitori o figli (50%)",
       "concordato": "Affittato a canone concordato (75%)",
       "pensionato_estero": "Di pensionato all'estero (ridotta)",
       "rurale_strumentale": "Rurale strumentale", "beni_merce": "Costruito dall'impresa per la vendita"}
RIDUZIONI = {"": "Normale", "inagibile": "Inagibile o inabitabile (50%)", "storico": "Storico o artistico (50%)",
             "inagibile_o_storico": "Dal vecchio sito: inagibile o storico, da precisare"}
CATEGORIE = ["A/1", "A/2", "A/3", "A/4", "A/5", "A/6", "A/7", "A/8", "A/9", "A/10", "A/11", "B/1", "C/1", "C/2", "C/3",
             "C/4", "C/5", "C/6", "C/7", "D/1", "D/2", "D/3", "D/5", "D/7", "D/8", "D/10", "terreno", "area"]
CAMPI_CONTRIBUENTE = {"codice_fiscale": "Codice fiscale", "cognome": "Cognome o denominazione", "nome": "Nome",
                      "sesso": "Sesso (M o F)", "data_nascita": "Data di nascita", "comune_nascita": "Comune di nascita",
                      "provincia_nascita": "Provincia di nascita (sigla)"}
CAMPI_EREDE = {"coobbligato": "Codice fiscale", "codice_coobbligato": "In qualità di"}
NOMI_RATE = {"acconto": "Acconto", "saldo": "Saldo", "unica": "Acconto e saldo insieme"}
SCHEDE = ("Clienti", "Calcolo", "Aliquote", "F24", "Altri F24")
CLIENTI, CALCOLO, ALIQUOTE, F24, MODULI = range(5)
VERSATO = 4  # colonna della tabella F24


def tabella(*colonne) -> QTableWidget:
    t = QTableWidget(0, len(colonne))
    t.setHorizontalHeaderLabels(colonne)
    t.verticalHeader().hide()
    t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    t.horizontalHeader().setStretchLastSection(True)
    t.horizontalHeader().setHighlightSections(False)
    t.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    return t


class SenzaRotella(QObject):
    """La rotella del mouse fa scorrere la pagina e non cambia mai una scelta: sarebbe un errore invisibile nel conto."""

    def eventFilter(self, oggetto, evento):
        if evento.type() == QEvent.Type.Wheel and isinstance(oggetto, (QComboBox, QSpinBox)):
            evento.ignore()
            return True
        return False


def anno_da_preparare(oggi: date | None = None) -> int:
    """Dopo la scadenza del saldo si lavora all'anno dopo."""
    oggi = oggi or date.today()
    return oggi.year + (oggi > date(oggi.year, 12, 16))


class Finestra(QMainWindow):
    def __init__(self):
        super().__init__()
        self.archivio: Path | None = None
        self.archivio_rifiutato = ""             # perché la cartella ricordata non va bene
        self.cliente: Cliente | None = None      # quello scelto nell'elenco
        self.del_caso: Cliente | None = None     # quello del caso aperto
        self.percorso: Path | None = None        # il file del caso aperto, che può non esistere ancora
        self.letto_il: int | None = None
        self.dati: dict | None = None
        self.note: list[str] = []
        self.modificato = False
        self.risultato: Risultato | None = None
        self._riempio = False                    # mentre si riempiono i campi non si leggono le modifiche
        self.setWindowTitle(f"{NOME} · {DEDICA}")
        self.resize(1280, 820)
        centro = QWidget()
        righe = QVBoxLayout(centro)
        righe.setContentsMargins(0, 0, 0, 0)
        righe.setSpacing(0)
        righe.addWidget(self._testata())
        self.pagine = QStackedWidget()
        for costruisci in (self._pagina_clienti, self._pagina_calcolo, self._pagina_aliquote, self._pagina_f24):
            self.pagine.addWidget(costruisci())
        self.altri = PaginaModuli(self)
        self.pagine.addWidget(self.altri)
        righe.addWidget(self.pagine, 1)
        self.setCentralWidget(centro)
        self.statusBar().addPermanentWidget(QLabel(AVVERTENZA))
        self.statusBar().showMessage("I dati restano su questo computer.")
        QShortcut(QKeySequence.StandardKey.Save, self, self.salva)
        QShortcut(QKeySequence.StandardKey.Find, self, self._vai_alla_ricerca)
        self._senza_rotella = SenzaRotella(self)
        for w in [*self.findChildren(QComboBox), *self.findChildren(QSpinBox)]:
            w.installEventFilter(self._senza_rotella)
        self.vai(CLIENTI)
        try:
            self.archivio = apri_archivio() if archivio_scelto() else None
        except ErroreCaso as errore:
            self.archivio_rifiutato = str(errore)
        self.aggiorna_clienti()
        self.mostra_caso()

    # --- Messaggi: a parte, così le prove rispondono al posto dell'utente ------------------------

    def errore(self, testo: str):
        QMessageBox.warning(self, NOME, testo)

    def informa(self, testo: str):
        QMessageBox.information(self, NOME, testo)

    def chiedi_se_salvare(self) -> str:
        m = QMessageBox(QMessageBox.Icon.Question, NOME, "Il caso è stato modificato. Salvare?", parent=self)
        si = m.addButton("Salva", QMessageBox.ButtonRole.AcceptRole)
        no = m.addButton("Non salvare", QMessageBox.ButtonRole.DestructiveRole)
        m.addButton("Annulla", QMessageBox.ButtonRole.RejectRole)
        m.exec()
        return {si: "si", no: "no"}.get(m.clickedButton(), "annulla")

    # --- Testata ----------------------------------------------------------------------------------

    def _testata(self) -> QWidget:
        testata = QFrame(objectName="testata")
        r = QHBoxLayout(testata)
        r.setContentsMargins(20, 8, 20, 8)
        logo = QLabel()
        logo.setPixmap(QPixmap(str(CARTELLA / "logo_negativo.png")).scaledToHeight(
            58, Qt.TransformationMode.SmoothTransformation))
        logo.setAccessibleName(f"{NOME}, {DEDICA}")
        logo.setToolTip(f"{NOME} {__version__}, {DEDICA}")
        r.addWidget(logo)
        r.addStretch()
        self.schede = QButtonGroup(self)
        for n, nome in enumerate(SCHEDE):
            b = QPushButton(nome, checkable=True)
            self.schede.addButton(b, n)
            r.addWidget(b)
        self.schede.idClicked.connect(self.vai)
        return testata

    def vai(self, scheda: int):
        self.schede.button(scheda).setChecked(True)
        self.pagine.setCurrentIndex(scheda)
        if scheda == F24:
            self.mostra_f24()
        elif scheda == ALIQUOTE and not self.aliquote_da_salvare():   # se no si perde ciò che è scritto
            self.aggiorna_comuni()
        elif scheda == MODULI:
            self.altri.aggiorna()

    # --- Clienti ----------------------------------------------------------------------------------

    def _pagina_clienti(self) -> QWidget:
        pagina = QWidget(objectName="pagina")
        colonne = QHBoxLayout(pagina)
        colonne.setContentsMargins(24, 20, 24, 16)
        colonne.setSpacing(24)
        sinistra = QVBoxLayout()
        self.cerca = QLineEdit(placeholderText="Cerca per nome o codice fiscale", clearButtonEnabled=True)
        self.cerca.setAccessibleName("Cerca cliente")
        self.cerca.textChanged.connect(self.aggiorna_clienti)
        self.elenco = QListWidget()
        self.elenco.setAccessibleName("Clienti")
        self.elenco.currentItemChanged.connect(self._cliente_scelto)
        self.quanti = etichetta("", "tenue")
        sinistra.addWidget(self.cerca)
        sinistra.addWidget(self.elenco, 1)
        sinistra.addWidget(self.quanti)
        self.b_nuovo = pulsante("Nuovo cliente…", self.nuovo_cliente)
        sinistra.addLayout(riga(self.b_nuovo))
        colonne.addLayout(sinistra, 2)

        destra = QVBoxLayout()
        self.titolo_cliente = etichetta("", "titolo")
        self.avviso_clienti = etichetta("", "tenue")
        destra.addWidget(self.titolo_cliente)
        destra.addWidget(self.avviso_clienti)
        self.documenti = tabella("Anno", "Che cos'è", "File")
        self.documenti.itemSelectionChanged.connect(self._aggiorna_pulsanti)
        self.documenti.cellDoubleClicked.connect(lambda *_: self.apri_documento())
        destra.addWidget(self.documenti, 1)
        self.b_apri = pulsante("Apri", self.apri_documento, "Apre il caso nella scheda Calcolo, i PDF nel loro programma.")
        self.b_anno = pulsante(f"Prepara il {anno_da_preparare()}", self.prepara_anno,
                               "Crea il caso dell'anno dal file scelto o, se non è un calcolo, dal più recente.", True)
        self.b_cartella = pulsante("Apri la cartella", lambda: self._apri_fuori(self.cliente.cartella))
        self.anno = QSpinBox(minimum=2020, maximum=2100, value=anno_da_preparare())
        self.anno.setAccessibleName("Anno da preparare")
        self.b_tutti = pulsante(f"Rifai tutti per il {anno_da_preparare()}…", self.rifai_tutti,
                                "Crea in una volta sola il caso dell'anno per tutti i clienti, dai loro ultimi calcoli.")
        self.anno.valueChanged.connect(lambda n: (self.b_anno.setText(f"Prepara il {n}"), self.b_tutti.setText(f"Rifai tutti per il {n}…")))
        destra.addLayout(riga(self.b_apri, self.b_cartella))
        destra.addLayout(riga(etichetta("Anno"), self.anno, self.b_anno, self.b_tutti))
        destra.addSpacing(8)
        destra.addWidget(etichetta("Archivio", "sezione"))
        self.dove = etichetta("", "tenue")
        destra.addWidget(self.dove)
        self.b_importa = pulsante("Importa i vecchi file .amn…", self.scegli_vecchi_file,
                                  "Li copia nelle cartelle dei clienti. Gli originali non vengono toccati.")
        destra.addLayout(riga(pulsante("Cambia cartella dell'archivio…", self.scegli_cartella,
                                           "La cartella nuova dei clienti, non quella dei vecchi file .amn."), self.b_importa))
        destra.addLayout(riga(pulsante("Intestazione dello studio…", self.cambia_studio,
                                       "Il nome e gli indirizzi in alto nei prospetti per i clienti. Restano solo su questo computer.")))
        colonne.addLayout(destra, 3)
        return pagina

    def _vai_alla_ricerca(self):
        self.vai(CLIENTI)
        self.cerca.setFocus()
        self.cerca.selectAll()

    def aggiorna_clienti(self, *_):
        scelto = self.cliente
        self.elenco.blockSignals(True)
        self.elenco.clear()
        clienti = []
        if self.archivio:
            try:
                clienti = cerca_clienti(self.archivio, self.cerca.text())
            except OSError as errore:
                self.avviso_clienti.setText(f"L'archivio non si legge: {errore}")
        for c in clienti:
            voce = QListWidgetItem(f"{c.nome}\n{c.codice_fiscale or 'senza codice fiscale'}")
            voce.setData(Qt.ItemDataRole.UserRole, c)
            self.elenco.addItem(voce)
            if c == scelto:
                self.elenco.setCurrentItem(voce)
        self.elenco.blockSignals(False)
        self.quanti.setText(f"{len(clienti)} clienti" if len(clienti) != 1 else "1 cliente")
        self.dove.setText(str(self.archivio) if self.archivio else "Non ancora scelto. È la cartella nuova dove il programma tiene i "
                          "clienti: si sceglie al primo utilizzo, separata dai vecchi file.")
        self.b_nuovo.setEnabled(bool(self.archivio))
        self.mostra_cliente(scelto if scelto in clienti else None)

    def _cliente_scelto(self, voce, _prima=None):
        self.mostra_cliente(voce.data(Qt.ItemDataRole.UserRole) if voce else None)

    def mostra_cliente(self, cliente: Cliente | None):
        self.cliente = cliente
        self.righe_documenti: list[Documento] = cliente.documenti() if cliente else []
        self.titolo_cliente.setText(cliente.nome if cliente else "Scegliere un cliente" if self.archivio
                                    else "Per iniziare, premere «Importa i vecchi file .amn…»")
        self.avviso_clienti.setText(self.archivio_rifiutato if not self.archivio else "" if not cliente or self.righe_documenti else "Nessun calcolo: preparare un caso nuovo.")
        self.documenti.setRowCount(len(self.righe_documenti))
        nomi = {"caso": "Caso da calcolare", "calcolo": "Calcolo conservato", "F24": "F24 stampato", "vecchio sito": "Calcolo del vecchio sito",
                "amn": "Calcolo salvato in .amn", "modulo": "F24 da riaprire e cambiare", "prospetto": "Prospetto per il cliente"}
        for n, d in enumerate(self.righe_documenti):
            for k, testo in enumerate((str(d.anno or ""), nomi[d.tipo], d.percorso.name)):
                self.documenti.setItem(n, k, QTableWidgetItem(testo))
        if self.righe_documenti:
            self.documenti.selectRow(0)
        self._aggiorna_pulsanti()

    def _documento(self) -> Documento | None:
        n = self.documenti.currentRow()
        return self.righe_documenti[n] if 0 <= n < len(self.righe_documenti) else None

    def _aggiorna_pulsanti(self):
        self.b_apri.setEnabled(self._documento() is not None)
        for b in (self.b_anno, self.b_cartella):
            b.setEnabled(self.cliente is not None)

    def _apri_fuori(self, percorso: Path):
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(percorso))):
            self.errore(f"Non c'è un programma per aprire {percorso.name}.")

    def scegli_cartella(self):
        scelta = QFileDialog.getExistingDirectory(self, "Cartella NUOVA e vuota per l'archivio dei clienti",
                                                  str(self.archivio or Path.home()))
        if scelta:
            self.usa_archivio(scelta)

    def usa_archivio(self, cartella):
        if not self.puo_lasciare_le_aliquote() or not self.puo_lasciare_il_caso():
            return
        try:
            self.archivio = scegli_archivio(cartella)
        except (OSError, ValueError) as errore:
            self.errore(str(errore))
            return
        self.chiudi_caso()
        self.aggiorna_clienti()

    def chiedi(self, testo: str, *risposte: str, chiudi: str = "Annulla") -> int:
        """Domanda con pulsanti. Restituisce il numero della risposta, -1 se si annulla."""
        m = QMessageBox(QMessageBox.Icon.Question, NOME, testo, parent=self)
        pulsanti = [m.addButton(r, QMessageBox.ButtonRole.AcceptRole) for r in risposte]
        m.addButton(chiudi, QMessageBox.ButtonRole.RejectRole)
        m.exec()
        return pulsanti.index(m.clickedButton()) if m.clickedButton() in pulsanti else -1

    def _archivio_pronto(self) -> bool:
        """Al primo utilizzo propone una cartella nuova per l'archivio."""
        if self.archivio:
            return True
        proposta = Path.home() / "Clienti mariaIMUF24"
        risposta = self.chiedi("Il programma copia i vecchi file in una cartella nuova, una per cliente. Gli originali non "
                               f"vengono toccati.\n\nCartella nuova proposta:\n{proposta}", "Usa questa", "Scegli un'altra…")
        if risposta == 0:
            self.usa_archivio(proposta)
        elif risposta == 1:
            self.scegli_cartella()
        return self.archivio is not None

    def scegli_vecchi_file(self):
        if not self._archivio_pronto():
            return
        risposta = self.chiedi("Che cosa vuoi importare?\n\nPer importare tutto, scegli la cartella principale dei vecchi file: "
                               "il programma guarda anche nelle sottocartelle. Mentre la scegli i file .amn non si vedono, è "
                               "normale: premi «Selezione cartella».", "Tutta una cartella…", "Solo alcuni file…")
        if risposta == 0:
            origine = QFileDialog.getExistingDirectory(self, "Cartella principale dei vecchi file .amn")
        elif risposta == 1:
            origine = QFileDialog.getOpenFileNames(self, "Vecchi file .amn", "", "File del vecchio sito (*.amn *.AMN)")[0]
        else:
            return
        if origine:
            self.importa(origine)

    def rifai_tutti(self):
        """Il caso dell'anno nuovo per tutti i clienti. La cartella dei vecchi file si chiede solo la prima volta."""
        if not self.puo_lasciare_il_caso() or not self._archivio_pronto():
            return
        anno, origine = self.anno.value(), vecchi_ricordati()
        while True:
            origine = origine or QFileDialog.getExistingDirectory(self, "Cartella con tutti i calcoli vecchi (.amn)")
            if not origine:
                return
            try:
                with self._attesa("Lettura dei vecchi calcoli…") as avanza:
                    conti = clienti_per_anno(self.archivio, anno, origine, avanza)
            except (OSError, ValueError) as errore:
                self.errore(str(errore))
                return
            d = SceltaBlocco(self, anno, origine, conti)
            risposta = d.exec()
            if risposta == SceltaBlocco.CAMBIA:
                origine = None
                continue
            if risposta == QDialog.DialogCode.Accepted and (b := self.crea_tutti(anno, d.dal.currentData(), origine, d.amn.isChecked())):
                self.mostra_blocco(b)
            return

    def crea_tutti(self, anno: int, dal: int, origine, amn: bool = True) -> Blocco | None:
        try:
            with self._attesa(f"Calcoli {anno}…") as avanza:
                b = rifai_per_anno(self.archivio, anno, dal, origine, amn, avanza)
            ricorda_vecchi(origine)
        except (OSError, ValueError) as errore:
            self.errore(str(errore))
            return None
        finally:
            self.aggiorna_clienti()
        return b

    def mostra_blocco(self, b: Blocco):
        d = ElencoBlocco(self, b)
        if d.exec() and d.scelto:
            self.apri_rifatto(d.scelto)

    def apri_rifatto(self, r):
        self.cerca.clear()
        self.cliente = r.cliente
        self.aggiorna_clienti()
        if r.percorso:
            try:
                self.apri_caso(r.cliente, r.percorso)
            except (OSError, ValueError) as errore:
                self.errore(str(errore))

    @contextmanager
    def _attesa(self, testo: str):
        """Finestrella con il numero dei file fatti, mentre si lavora."""
        avanzamento = QProgressDialog(testo, "", 0, 0, self)
        avanzamento.setCancelButton(None)
        avanzamento.setWindowModality(Qt.WindowModality.WindowModal)
        avanzamento.show()

        def avanza(n):
            if n % 20 == 0:
                avanzamento.setLabelText(f"{testo} {n}")
                QApplication.processEvents()
        try:
            yield avanza
        finally:
            avanzamento.close()
            avanzamento.deleteLater()

    def importa(self, origine):
        try:
            with self._attesa("Copia dei vecchi file…") as avanza:
                esito = importa_archivio(origine, self.archivio, avanza)
        except (OSError, ValueError) as errore:
            self.errore(str(errore))
            return
        if len(esito.clienti) == 1:  # un cliente solo: si mostra subito
            self.cerca.clear()
            self.cliente = esito.clienti[0]
        self.aggiorna_clienti()
        if not esito.copiati and not esito.presenti and not esito.non_letti:
            self.errore("In questa cartella non ci sono file .amn, nemmeno nelle sottocartelle. Sceglierne un'altra.")
            return
        testo = (f"File copiati: {esito.copiati}. Già presenti: {esito.presenti}. Non leggibili: {len(esito.non_letti)}.\n"
                 "Gli originali non sono stati toccati.")
        if esito.non_letti:
            testo += "\n\nNon leggibili:\n" + "\n".join(p.name for p, _ in esito.non_letti[:15])
            testo += f"\ne altri {len(esito.non_letti) - 15}" if len(esito.non_letti) > 15 else ""
        self.informa(testo)

    def nuovo_cliente(self):
        d = QDialog(self)
        d.setWindowTitle("Nuovo cliente")
        modulo = QFormLayout(d)
        campi = {k: QLineEdit() for k in ("cognome", "nome", "codice_fiscale")}
        for k, campo in campi.items():
            modulo.addRow(CAMPI_CONTRIBUENTE[k], campo)
        bottoni = QDialogButtonBox()
        bottoni.addButton("Crea", QDialogButtonBox.ButtonRole.AcceptRole)
        bottoni.addButton("Annulla", QDialogButtonBox.ButtonRole.RejectRole)
        bottoni.accepted.connect(d.accept)
        bottoni.rejected.connect(d.reject)
        modulo.addRow(bottoni)
        if d.exec():
            self.crea_cliente({k: c.text().strip() for k, c in campi.items()})

    def crea_cliente(self, contribuente: dict):
        cf = "".join(contribuente.get("codice_fiscale", "").split()).upper()
        if cf and not CODICE_FISCALE.fullmatch(cf):
            self.errore("Il codice fiscale non è completo: servono 16 caratteri, o 11 cifre per una società.")
            return
        if not self.puo_lasciare_il_caso():
            return
        try:
            cliente = cartella_cliente(self.archivio, contribuente)
        except (OSError, ValueError) as errore:
            self.errore(str(errore))
            return
        self.cerca.clear()
        self.cliente = cliente
        self.aggiorna_clienti()
        if cliente.documenti():
            self.informa("Questo cliente c'è già nell'archivio.")
            return
        anno = self.anno.value()
        self._imposta_caso(cliente, cliente.cartella / f"{anno}.toml",
                           {"schema": SCHEMA, "anno": anno, "contribuente": {k: v for k, v in contribuente.items() if v},
                            "immobili": []}, [], None)
        self.aggiungi_immobile()

    def prepara_anno(self):
        if not self.puo_lasciare_il_caso():
            return
        scelto, anno, cliente = self._documento(), self.anno.value(), self.cliente
        esistente = cliente.cartella / f"{anno}.toml"
        try:
            if not esistente.exists():
                if not self.righe_documenti:
                    self._imposta_caso(cliente, esistente, {"schema": SCHEMA, "anno": anno, "contribuente": self._chi(cliente),
                                                            "immobili": []}, [], None)
                    self.aggiungi_immobile()
                    return
                utile = scelto and scelto.tipo in ("caso", "vecchio sito") and scelto.anno < anno
                anno_nuovo(cliente, anno, scelto.percorso if utile else None)
            self.apri_caso(cliente, esistente)
        except (OSError, ValueError) as errore:
            self.errore(str(errore))
        self.mostra_cliente(cliente)

    @staticmethod
    def _chi(cliente: Cliente) -> dict:
        return {k: v for k, v in (("cognome", cliente.nome), ("codice_fiscale", cliente.codice_fiscale)) if v}

    def apri_documento(self):
        d = self._documento()
        if d is None:
            return
        if d.tipo in ("calcolo", "F24", "prospetto"):
            self._apri_fuori(d.percorso)
        elif d.tipo == "modulo":
            self.altri.apri(d.percorso)
        elif self.puo_lasciare_il_caso():
            try:
                self.apri_caso(self.cliente, d.percorso)
            except (OSError, ValueError) as errore:
                self.errore(str(errore))

    # --- Il caso aperto -----------------------------------------------------------------------------

    def apri_caso(self, cliente: Cliente, percorso: Path):
        dati, note = leggi_dati(percorso)
        if percorso.suffix.lower() == ".amn":
            # Il vecchio file non si modifica: salvando nasce un caso nuovo.
            nuovo, n = cliente.cartella / f"{dati['anno']}.toml", 1
            while nuovo.exists():
                n += 1
                nuovo = cliente.cartella / f"{dati['anno']} ({n}).toml"
            self._imposta_caso(cliente, nuovo, dati, note, None)
        else:
            self._imposta_caso(cliente, percorso, dati, note, percorso.stat().st_mtime_ns)

    def _imposta_caso(self, cliente, percorso, dati, note, letto_il):
        dati.setdefault("contribuente", {})
        dati.setdefault("immobili", [])
        self.del_caso, self.percorso, self.dati, self.letto_il = cliente, percorso, dati, letto_il
        self.note, self.modificato = list(note), letto_il is None
        for b in (self.erede, self.schema_atto, self.variati):  # valgono per un cliente solo
            b.setChecked(False)
        self.pagamento.setText(f"{date.today():%d/%m/%Y}")
        self.mostra_caso()
        self.vai(CALCOLO)

    def chiudi_caso(self):
        self.del_caso = self.percorso = self.dati = self.letto_il = self.risultato = None
        self.note, self.modificato = [], False
        self.mostra_caso()

    def puo_lasciare_il_caso(self) -> bool:
        if not self.modificato or self.dati is None:
            return True
        risposta = self.chiedi_se_salvare()
        if risposta == "si":
            return self.salva()
        if risposta == "no":
            self.chiudi_caso()
        return risposta == "no"

    def salva(self) -> bool:
        if self.dati is None:
            return False
        try:
            if testo := primo_errore(self.dati):
                raise ErroreCaso(testo)
            self.letto_il = salva_caso(self.percorso, self.dati, self.note, self.letto_il)
            self.modificato = False
            if self.risultato:
                conserva_calcolo(self.del_caso.cartella, self.risultato)
        except (OSError, ValueError) as errore:
            self.errore(f"Non salvato. {errore}")
            return False
        self.statusBar().showMessage(f"Salvato: {self.percorso.name}", 6000)
        self._titolo_caso()
        if self.cliente == self.del_caso:
            self.mostra_cliente(self.cliente)
        return True

    def salva_amn(self) -> Path | None:
        """Salva il caso e lo stesso calcolo nel formato .amn, nella cartella del cliente."""
        if self.risultato is None:
            self.errore("Il calcolo non è completo: vedere che cosa manca nel riquadro a destra.")
            return None
        if self.modificato and not self.salva():
            return None
        try:
            percorso, note = conserva_amn(self.del_caso.cartella, self.risultato)
        except (OSError, ValueError) as errore:
            self.errore(f"File .amn non creato. {errore}")
            return None
        if self.cliente == self.del_caso:
            self.mostra_cliente(self.cliente)
        testo = f"Salvato nella cartella del cliente:\n{percorso.name}"
        if note:
            testo += "\n\nSe lo si riapre sul vecchio sito:\n" + "\n".join(f"• {n}" for n in note)
        if self.chiedi(testo, "Apri la cartella", chiudi="Chiudi") == 0:
            self._apri_fuori(percorso.parent)
        return percorso

    def closeEvent(self, evento):
        if self.altri.puo_lasciare() and self.puo_lasciare_le_aliquote() and self.puo_lasciare_il_caso():
            evento.accept()
        else:
            evento.ignore()

    # --- Calcolo ------------------------------------------------------------------------------------

    def _pagina_calcolo(self) -> QWidget:
        pagina = QWidget(objectName="pagina")
        tutto = QVBoxLayout(pagina)
        tutto.setContentsMargins(24, 16, 24, 16)
        self.titolo_caso = etichetta("", "titolo")
        self.b_salva = pulsante("Salva", self.salva, "Ctrl+S. La versione di prima resta nella cartella «versioni».")
        testa = QHBoxLayout()
        self.b_amn = pulsante("Salva per il vecchio sito (.amn)…", self.salva_amn, "Crea un file .amn per riaprire il calcolo qui "
                              "o sul sito amministrazionicomunali.it con «Carica File».")
        testa.addWidget(self.titolo_caso, 1)
        testa.addWidget(self.b_amn)
        testa.addWidget(self.b_salva)
        tutto.addLayout(testa)
        self.riquadro_note = QFrame(objectName="note")
        n = QHBoxLayout(self.riquadro_note)
        self.testo_note = etichetta()
        zona_note = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        zona_note.setMaximumHeight(110)
        zona_note.setWidget(self.testo_note)
        n.addWidget(zona_note, 1)
        n.addWidget(pulsante("Ho controllato", self.togli_note, "Toglie queste note dal caso."), 0, Qt.AlignmentFlag.AlignTop)
        tutto.addWidget(self.riquadro_note)

        colonne = QHBoxLayout()
        colonne.setSpacing(20)
        sinistra = QVBoxLayout()
        self.voci = QListWidget()
        self.voci.setAccessibleName("Contribuente e immobili")
        self.voci.setWordWrap(True)
        self.voci.currentRowChanged.connect(self._mostra_voce)
        sinistra.addWidget(self.voci, 1)
        self.b_aggiungi = pulsante("Aggiungi immobile", self.aggiungi_immobile)
        self.b_togli = pulsante("Togli", self.togli_immobile, "Toglie dal caso l'immobile scelto.")
        sinistra.addLayout(riga(self.b_aggiungi, self.b_togli))
        colonne.addLayout(sinistra, 3)

        self.moduli = QStackedWidget()
        self.moduli.addWidget(self._modulo_contribuente())
        self.moduli.addWidget(self._modulo_immobile())
        zona = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        zona.setWidget(self.moduli)
        colonne.addWidget(zona, 4)

        crema = QFrame(objectName="crema")
        crema.setMinimumWidth(300)
        c = QVBoxLayout(crema)
        c.setContentsMargins(20, 18, 20, 18)
        self.t_acconto, self.v_acconto = etichetta(), etichetta("", "totale")
        self.t_saldo, self.v_saldo = etichetta(), etichetta("", "totale")
        self.dettaglio = etichetta()
        self.b_stampa = pulsante("Stampa F24", lambda: self.vai(F24), principale=True)
        self.avvisi = etichetta()
        for w in (self.t_acconto, self.v_acconto, self.t_saldo, self.v_saldo, self.dettaglio, self.b_stampa):
            c.addWidget(w)
        zona = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        zona.setWidget(self.avvisi)
        self.avvisi.setAlignment(Qt.AlignmentFlag.AlignTop)
        c.addWidget(zona, 1)
        colonne.addWidget(crema, 3)
        tutto.addLayout(colonne, 1)
        return pagina

    def _modulo_contribuente(self) -> QWidget:
        w = QWidget(objectName="modulo")
        modulo = QFormLayout(w)
        modulo.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.persona = {}
        for campo, nome in CAMPI_CONTRIBUENTE.items():
            self.persona[campo] = QLineEdit()
            self.persona[campo].textChanged.connect(self._leggi_contribuente)
            modulo.addRow(nome, self.persona[campo])
        modulo.addRow(etichetta("Se paga e firma un erede, un tutore o un curatore", "sezione"))
        self.persona["coobbligato"] = QLineEdit()
        self.persona["coobbligato"].textChanged.connect(self._leggi_contribuente)
        modulo.addRow(CAMPI_EREDE["coobbligato"], self.persona["coobbligato"])
        self.qualita = QComboBox()
        self.qualita.addItem("", None)
        for codice, nome in norme()["codici_identificativi"].items():
            self.qualita.addItem(f"{codice} {nome}", codice)
        self.qualita.currentIndexChanged.connect(self._leggi_contribuente)
        modulo.addRow(CAMPI_EREDE["codice_coobbligato"], self.qualita)
        return w

    def _modulo_immobile(self) -> QWidget:
        w = QWidget(objectName="modulo")
        modulo = self.modulo_immobile = QFormLayout(w)
        modulo.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.campi: dict[str, QLineEdit] = {}

        def testo(campo, nome, esempio="", aiuto=""):
            e = self.campi[campo] = QLineEdit(placeholderText=esempio, toolTip=aiuto)
            e.textChanged.connect(self._leggi_immobile)
            modulo.addRow(nome, e)

        def scelta(voci: dict) -> QComboBox:
            c = QComboBox()
            for chiave, nome in voci.items():
                c.addItem(nome, chiave)
            c.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            c.currentIndexChanged.connect(self._leggi_immobile)
            return c

        testo("descrizione", "Descrizione", "Foglio 6, particella 256, sub. 10")
        testo("comune", "Codice del comune", "F604", "Codice catastale: una lettera e tre cifre.")
        testo("nome_comune", "Nome del comune", "Monteroni di Lecce")
        self.categoria = QComboBox(editable=True)
        self.categoria.addItems(CATEGORIE)
        self.categoria.currentTextChanged.connect(self._leggi_immobile)
        modulo.addRow("Categoria", self.categoria)
        self.contabile = QCheckBox("Valore contabile, manca la rendita")
        self.contabile.toggled.connect(self._leggi_immobile)
        modulo.addRow("", self.contabile)
        self.nome_importo = QLabel()
        self.importo = QLineEdit(placeholderText="500,00")
        self.importo.textChanged.connect(self._leggi_immobile)
        modulo.addRow(self.nome_importo, self.importo)
        testo("quota", "Quota di possesso", "100", "Percentuale, 33,33, o frazione esatta, 1/3. Vuoto vuol dire 100.")
        self.uso = scelta(USI)
        modulo.addRow("Uso", self.uso)
        self.riduzione = scelta(RIDUZIONI)
        modulo.addRow("Stato del fabbricato", self.riduzione)
        # Le condizioni di legge: compaiono solo se servono. Senza tutte le conferme la riduzione non si applica.
        self.condizioni: dict[tuple[str, str], QCheckBox] = {}
        self.riquadro_condizioni = QFrame(objectName="crema")
        c = QVBoxLayout(self.riquadro_condizioni)
        c.addWidget(etichetta("La riduzione spetta solo se sono vere tutte queste condizioni:", "sezione"))
        for gruppo, voci_gruppo in norme()["condizioni"].items():
            for nome, frase in voci_gruppo.items():
                casella = self.condizioni[gruppo, nome] = QCheckBox()
                casella.setAccessibleName(frase)
                casella.toggled.connect(self._leggi_immobile)
                testo_condizione = etichetta(frase)
                testo_condizione.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
                testo_condizione.mousePressEvent = lambda _, b=casella: b.toggle()
                r = QHBoxLayout()
                r.addWidget(casella, 0, Qt.AlignmentFlag.AlignTop)
                r.addWidget(testo_condizione, 1)
                contenitore = casella.contenitore = QWidget()
                r.setContentsMargins(0, 0, 0, 0)
                contenitore.setLayout(r)
                c.addWidget(contenitore)
        modulo.addRow(self.riquadro_condizioni)
        self.esente = QComboBox(editable=True)
        self.esente.addItems(["", *(e["nome"] for e in norme()["esenzioni"].values())])
        self.esente.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.esente.lineEdit().setPlaceholderText("Non esente. Scegliere o scrivere il motivo")
        self.esente.currentTextChanged.connect(self._leggi_immobile)
        modulo.addRow("Esente, motivo", self.esente)
        modulo.addRow(etichetta("Possesso, solo se non è di tutto l'anno", "sezione"))
        testo("dal", "Dal", "01/03/2027", "Primo giorno di possesso.")
        testo("al", "Al", "30/09/2027", "Ultimo giorno di possesso, cioè il giorno prima della vendita.")
        testo("mesi_acconto", "Mesi gennaio-giugno", "6", "In alternativa alle date.")
        testo("mesi_saldo", "Mesi luglio-dicembre", "6", "In alternativa alle date.")
        self.stesso = QCheckBox("È un altro periodo dell'immobile precedente")
        self.stesso.toggled.connect(self._leggi_immobile)
        modulo.addRow("", self.stesso)
        modulo.addRow(etichetta("Aliquote, solo se mancano nella scheda Aliquote", "sezione"))
        testo("aliquota", "Aliquota dell'anno, per mille", "10,6")
        testo("aliquota_acconto", "Aliquota dell'anno prima, per mille", "10,6", "Serve per l'acconto.")
        testo("aliquota_comune", "Aliquota particolare", "alloggi_erp", "Nome scritto tra le aliquote particolari del comune.")
        testo("quota_detrazione", "Quota della detrazione", "100", "Solo abitazione principale A/1, A/8 e A/9.")
        return w

    def mostra_caso(self):
        aperto = self.dati is not None
        for w in (self.b_salva, self.b_aggiungi, self.moduli, self.voci):
            w.setEnabled(aperto)
        self.ricalcola()
        self.voci.setCurrentRow(1 if aperto and self.dati["immobili"] else 0 if aperto else -1)
        self._mostra_voce(self.voci.currentRow())

    def _titolo_caso(self):
        if self.dati is None:
            self.titolo_caso.setText("Nessun caso aperto: sceglierne uno nella scheda Clienti")
            return
        c = self.dati["contribuente"]
        nome = f"{c.get('cognome', '')} {c.get('nome', '')}".strip() or self.del_caso.nome
        self.titolo_caso.setText(f"{nome} · IMU {self.dati['anno']}{'  (da salvare)' if self.modificato else ''}")

    def togli_note(self):
        self.note = []
        self._cambiato()

    def aggiungi_immobile(self):
        precedenti = self.dati["immobili"]
        nuovo = {k: precedenti[-1][k] for k in ("comune", "nome_comune") if precedenti and precedenti[-1].get(k)}
        precedenti.append(nuovo | {"categoria": "A/3"})
        self._cambiato()
        self.voci.setCurrentRow(len(precedenti))
        self.campi["descrizione"].setFocus()

    def togli_immobile(self):
        n = self.voci.currentRow() - 1
        if n >= 0:
            del self.dati["immobili"][n]
            self._cambiato()
            self.voci.setCurrentRow(min(n + 1, len(self.dati["immobili"])))
            self._mostra_voce(self.voci.currentRow())

    def _cambiato(self):
        self.modificato = True
        self.ricalcola()

    def _mostra_voce(self, n: int):
        self.b_togli.setEnabled(self.dati is not None and n > 0)
        if self.dati is None or n < 0:
            return
        self._riempio = True
        self.moduli.setCurrentIndex(0 if n == 0 else 1)
        if n == 0:
            for campo, e in self.persona.items():
                e.setText(a_testo(self.dati["contribuente"].get(campo)))
            self.qualita.setCurrentIndex(max(0, self.qualita.findData(self.dati["contribuente"].get("codice_coobbligato"))))
        elif n <= len(self.dati["immobili"]):
            i = self.dati["immobili"][n - 1]
            for campo, e in self.campi.items():
                e.setText(a_testo(i.get(campo)))
            self.categoria.setCurrentText(str(i.get("categoria", "")))
            self.contabile.setChecked("valore" in i and str(i.get("categoria", "")).upper().startswith("D"))
            self.importo.setText(a_testo(next((i[k] for k in ("rendita", "reddito_dominicale", "valore") if k in i), None)))
            for scelta, campo, base in ((self.uso, "uso", "altro"), (self.riduzione, "riduzione", "")):
                scelta.setCurrentIndex(max(0, scelta.findData(i.get(campo) or base)))
            self.stesso.setChecked(bool(i.get("stesso_immobile")))
            self.esente.setCurrentText(str(i.get("esente", "")))
            for (_, nome), casella in self.condizioni.items():
                casella.setChecked(nome in i.get("condizioni", ()))
            self._importo_adatto()
            self._mostra_condizioni()
        self._riempio = False

    def _importo_adatto(self) -> str:
        """Il dato che serve dipende dalla categoria."""
        c = self.categoria.currentText().strip().lower()
        self.contabile.setVisible(c.startswith("d"))
        campo = {"terreno": "reddito_dominicale", "area": "valore"}.get(c, "rendita")
        if c.startswith("d") and self.contabile.isChecked():
            campo = "valore"
        self.nome_importo.setText({"rendita": "Rendita catastale", "reddito_dominicale": "Reddito dominicale",
                                   "valore": "Valore"}[campo] + ", euro")
        return campo

    def _mostra_condizioni(self) -> str | None:
        """Mostra solo le righe che servono per questo immobile. Restituisce la riduzione che chiede conferme."""
        fabbricato = self.categoria.currentText().strip().lower() not in ("terreno", "area")
        for w in (self.uso, self.riduzione):
            self.modulo_immobile.setRowVisible(w, fabbricato)
        scelte = (self.uso.currentData(), self.riduzione.currentData()) if fabbricato else ()
        gruppo = next((x for x in scelte if x in norme()["condizioni"]), None)
        self.modulo_immobile.setRowVisible(self.riquadro_condizioni, gruppo is not None)
        for (di, _), casella in self.condizioni.items():
            casella.contenitore.setVisible(di == gruppo)
        return gruppo

    def _leggi_contribuente(self, *_):
        if self._riempio or self.dati is None:
            return
        nuovi = {campo: da_testo(campo, e.text()) for campo, e in self.persona.items()}
        nuovi["codice_coobbligato"] = self.qualita.currentData()
        self.dati["contribuente"] = {k: v for k, v in nuovi.items() if v is not None}
        self._cambiato()

    def _leggi_immobile(self, *_):
        n = self.voci.currentRow() - 1
        if self._riempio or self.dati is None or not 0 <= n < len(self.dati["immobili"]):
            return
        prima = self.dati["immobili"][n]
        nuovo = {campo: da_testo(campo, e.text()) for campo, e in self.campi.items()}
        nuovo["categoria"] = self.categoria.currentText().strip()
        campo = self._importo_adatto()
        nuovo[campo] = da_testo(campo, self.importo.text())
        gruppo = self._mostra_condizioni()
        if nuovo["categoria"].lower() not in ("terreno", "area"):
            nuovo["uso"] = self.uso.currentData() if self.uso.currentData() != "altro" else None
            nuovo["riduzione"] = self.riduzione.currentData() or None
        nuovo["condizioni"] = [nome for (di, nome), casella in self.condizioni.items() if di == gruppo and casella.isChecked()] or None
        nuovo["esente"] = self.esente.currentText().strip() or None
        nuovo["stesso_immobile"] = self.stesso.isChecked() or None
        if "mesi" in prima and not any(nuovo.get(k) is not None for k in ("dal", "al", "mesi_acconto", "mesi_saldo")):
            nuovo["mesi"] = prima["mesi"]  # solo il totale, dal vecchio sito: va sostituito
        self.dati["immobili"][n] = {k: v for k, v in nuovo.items() if v is not None}
        self._cambiato()

    def ricalcola(self):
        """Rifà il conto e aggiorna l'elenco e il riquadro crema."""
        self.risultato, errore = None, ""
        if self.dati is not None:
            try:
                if testo := primo_errore(self.dati):
                    raise ErroreCaso(testo)
                self.risultato = calcola(caso_da_dati(self.dati), aliquote_dello_studio(self.archivio))
            except (OSError, ValueError) as e:
                errore = str(e)
        r = self.risultato
        self._titolo_caso()
        self.riquadro_note.setVisible(bool(self.note))
        self.testo_note.setText("Da controllare\n" + "\n".join(f"• {n}" for n in self.note))
        self._riempi_voci()
        anno = self.dati["anno"] if self.dati else ""
        scadenze = [f", entro il {s:%d/%m/%Y}" if s >= date.today() else f", scaduto il {s:%d/%m/%Y}: ravvedimento nella scheda F24"
                    for s in r.scadenze] if r else ["", ""]
        self.t_acconto.setText(f"Acconto {anno}{scadenze[0]}")
        self.t_saldo.setText(f"Saldo {anno}{scadenze[1]}")
        self.v_acconto.setText(f"€ {euro(r.totale_acconto)}" if r else "—")
        self.v_saldo.setText(f"€ {euro(r.totale_saldo)}" if r else "—")
        self.dettaglio.setText("\n".join(f"{x.comune}, tributo {x.tributo}: {x.acconto} + {x.saldo} euro" for x in r.f24)
                               if r else "")
        self.b_stampa.setEnabled(bool(r and r.f24))
        self.b_amn.setEnabled(bool(r))
        self.avvisi.setObjectName("errore" if errore else "")
        self.avvisi.style().polish(self.avvisi)
        self.avvisi.setText(errore or ("Da controllare\n" + "\n".join(f"• {a}" for a in r.avvisi) if r and r.avvisi else ""))

    def _riempi_voci(self):
        scelta = self.voci.currentRow()
        self.voci.blockSignals(True)
        immobili = self.dati["immobili"] if self.dati else []
        quante = 0 if self.dati is None else len(immobili) + 1
        while self.voci.count() > quante:
            self.voci.takeItem(self.voci.count() - 1)
        while self.voci.count() < quante:
            self.voci.addItem("")
        for n in range(quante):
            self.voci.item(n).setText("Contribuente" if n == 0 else self._riassunto(n, immobili[n - 1]))
        if 0 <= scelta < quante:
            self.voci.setCurrentRow(scelta)
        self.voci.blockSignals(False)

    def _riassunto(self, n: int, i: dict) -> str:
        quota = a_testo(i.get("quota")) or "100"
        testo = f"{i.get('descrizione') or f'Immobile {n}'}\n{i.get('categoria') or '?'} · {i.get('nome_comune') or i.get('comune') or '?'}"
        testo += f" · quota {quota}{'' if '/' in quota else '%'}"
        if self.risultato:
            x = self.risultato.righe[n - 1]
            testo += f"\nesente, {x.motivo_esenzione}" if x.motivo_esenzione else f"\n€ {euro(x.annua)} all'anno"
        return testo

    # --- Aliquote -------------------------------------------------------------------------------------

    def _pagina_aliquote(self) -> QWidget:
        pagina = QWidget(objectName="pagina")
        colonne = QHBoxLayout(pagina)
        colonne.setContentsMargins(24, 20, 24, 16)
        colonne.setSpacing(24)
        sinistra = QVBoxLayout()
        sinistra.addWidget(etichetta("Comuni", "titolo"))
        self.comuni = QListWidget()
        self.comuni.setAccessibleName("Comuni con aliquote")
        self.comuni.currentItemChanged.connect(self._comune_scelto)
        sinistra.addWidget(self.comuni, 1)
        sinistra.addLayout(riga(pulsante("Altro comune…", self.altro_comune)))
        colonne.addLayout(sinistra, 2)

        destra = QVBoxLayout()
        self.titolo_comune = etichetta("", "titolo")
        destra.addWidget(self.titolo_comune)
        self.anni = tabella("Anno")
        self.anni.cellClicked.connect(lambda r, _: self.anno_aliquote.setValue(int(self.anni.item(r, 0).text())))
        self.anni.setMinimumHeight(150)
        destra.addWidget(self.anni, 1)
        self.fonte_mostrata = etichetta("", "tenue")
        destra.addWidget(self.fonte_mostrata)
        destra.addWidget(etichetta("Aggiungi o correggi un anno, dalla delibera. Aliquote in per mille; vuoto se la delibera non ne parla.",
                                   "sezione"))
        w = QWidget(objectName="modulo")
        due = QHBoxLayout(w)
        due.setContentsMargins(0, 0, 0, 0)
        due.setSpacing(24)
        moduli = [QFormLayout(), QFormLayout()]
        for m in moduli:
            m.setHorizontalSpacing(8)
            m.setVerticalSpacing(6)
            due.addLayout(m, 1)
        self.anno_aliquote = QSpinBox(minimum=2020, maximum=2100, value=anno_da_preparare())
        self.anno_aliquote.setKeyboardTracking(False)   # cambia anno solo a numero finito
        self.anno_aliquote.valueChanged.connect(self._anno_scelto)
        self.nome_comune = QLineEdit()
        self.fonte = QLineEdit(placeholderText="Delibera C.C. n. 8 del 13/04/2027, sito del Ministero")
        moduli[0].addRow("Anno", self.anno_aliquote)
        moduli[0].addRow("Nome del comune", self.nome_comune)
        moduli[0].addRow("Delibera", self.fonte)
        self.aliquote = {k: QLineEdit() for k in FATTISPECIE}
        for n, (k, nome) in enumerate(FATTISPECIE.items()):
            moduli[0 if n < 3 else 1].addRow(nome, self.aliquote[k])
        self.per_categoria = QLineEdit(placeholderText="C/1 = 8,1; A/10 = 9,1")
        self.particolari = QLineEdit(placeholderText="locata_a_residente = 6,8")
        moduli[0].addRow("Diverse per categoria", self.per_categoria)
        moduli[1].addRow("Particolari", self.particolari)
        destra.addWidget(w)
        self.b_aliquote = pulsante("Salva le aliquote", self.salva_anno, principale=True)
        self.b_anno_prima = pulsante("Carica le aliquote dell'anno prima", self.carica_anno_prima,
                                     "Riempie le caselle con le aliquote del comune per l'anno prima. Vanno controllate e poi salvate.")
        destra.addLayout(riga(self.b_aliquote, self.b_anno_prima))
        colonne.addLayout(destra, 5)
        self.codice_comune = ""
        self._anno_mostrato, self._aliquote_lette = self.anno_aliquote.value(), self._aliquote_scritte()
        return pagina

    def aggiorna_comuni(self):
        cartelle = [CARTELLA / "aliquote", aliquote_dello_studio(self.archivio)]
        codici = {p.stem for c in cartelle if c for p in c.glob("*.toml") if CODICE_COMUNE.fullmatch(p.stem)}
        usati = {str(i.get("comune", "")).upper() for i in (self.dati or {}).get("immobili", [])}
        codici |= {c for c in usati if CODICE_COMUNE.fullmatch(c)} | ({self.codice_comune} - {""})
        righe = sorted((self._tabella(c).get("comune", ""), c) for c in codici)
        scelto = self.codice_comune or next((c for _, c in righe if c in usati), righe[0][1])
        self.comuni.blockSignals(True)
        self.comuni.clear()
        for nome, codice in righe:
            voce = QListWidgetItem(f"{nome or 'Aliquote da inserire'}\n{codice}")
            voce.setData(Qt.ItemDataRole.UserRole, codice)
            self.comuni.addItem(voce)
            if codice == scelto:
                self.comuni.setCurrentItem(voce)
        self.comuni.blockSignals(False)
        self.mostra_comune(scelto)

    def _tabella(self, codice: str) -> dict:
        try:
            return tabella_comune(codice, aliquote_dello_studio(self.archivio))
        except (OSError, ValueError) as errore:
            self.statusBar().showMessage(f"Aliquote di {codice} non leggibili: {errore}")
            return {}

    def mostra_comune(self, codice: str):
        self.codice_comune = codice
        t = self._tabella(codice) if codice else {}
        self.titolo_comune.setText(f"{t.get('comune') or 'Comune'} · {codice}")
        anni = sorted((a for a in t if a.isdigit()), reverse=True)
        self.anni.setColumnCount(len(FATTISPECIE) + 1)
        self.anni.setHorizontalHeaderLabels(["Anno", *("Abit. princ. di lusso" if k == "abitazione_lusso" else v
                                                       for k, v in FATTISPECIE.items())])
        self.anni.setRowCount(len(anni))
        for n, a in enumerate(anni):
            for k, x in enumerate([a, *(a_testo(t[a].get(f)) or "—" for f in FATTISPECIE)]):
                self.anni.setItem(n, k, QTableWidgetItem(x))
        self._riempi_aliquote()

    # Le aliquote scritte e non salvate non si perdono cambiando comune, anno, archivio o chiudendo.

    def _aliquote_scritte(self) -> list[str]:
        return [c.text().strip() for c in (self.nome_comune, self.fonte, *self.aliquote.values(), self.per_categoria, self.particolari)]

    def aliquote_da_salvare(self) -> bool:
        return self._aliquote_scritte() != self._aliquote_lette

    def puo_lasciare_le_aliquote(self) -> bool:
        if not self.aliquote_da_salvare():
            return True
        risposta = self.chiedi(f"Le aliquote di {self.nome_comune.text() or self.codice_comune} per il {self._anno_mostrato} non sono "
                               "salvate.", "Salva", "Non salvare")
        if risposta == 0:
            return self.salva_anno()
        if risposta == 1:
            self._riempi_aliquote()   # rimette quelle salvate
        return risposta == 1

    def _comune_scelto(self, voce, prima=None):
        codice = voce.data(Qt.ItemDataRole.UserRole) if voce else ""
        if codice == self.codice_comune:
            return
        if self.aliquote_da_salvare():
            lasciare = self.puo_lasciare_le_aliquote()   # salvando, l'elenco si rifà: la voce si ricerca per codice
            self._segna_comune(codice if lasciare else self.codice_comune)
            if not lasciare:
                return
        self.mostra_comune(codice)

    def _segna_comune(self, codice: str):
        self.comuni.blockSignals(True)
        for n in range(self.comuni.count()):
            if self.comuni.item(n).data(Qt.ItemDataRole.UserRole) == codice:
                self.comuni.setCurrentRow(n)
        self.comuni.blockSignals(False)

    def _segna_anno(self, anno: int):
        self.anno_aliquote.blockSignals(True)
        self.anno_aliquote.setValue(anno)
        self.anno_aliquote.blockSignals(False)

    def _anno_scelto(self, anno: int):
        if self.aliquote_da_salvare():
            self._segna_anno(self._anno_mostrato)   # si salva l'anno a cui si riferiscono le caselle
            if not self.puo_lasciare_le_aliquote():
                return
            self._segna_anno(anno)
        self._riempi_aliquote()

    def _riempi_aliquote(self, *_):
        t = self._tabella(self.codice_comune) if self.codice_comune else {}
        anno = t.get(str(self.anno_aliquote.value()), {})
        self.nome_comune.setText(t.get("comune", ""))
        self.fonte.setText(anno.get("fonte", ""))
        self._scrivi_aliquote(anno)
        self.fonte_mostrata.setText(f"{self.anno_aliquote.value()}: {anno['fonte']}" if anno
                                    else f"{self.anno_aliquote.value()}: aliquote non ancora inserite.")
        self.b_aliquote.setEnabled(bool(self.archivio and self.codice_comune))
        self.b_anno_prima.setEnabled(str(self.anno_aliquote.value() - 1) in t)
        self._anno_mostrato, self._aliquote_lette = self.anno_aliquote.value(), self._aliquote_scritte()

    def carica_anno_prima(self):
        """Copia nelle caselle le aliquote dell'anno prima, senza salvarle: la fonte resta da scrivere."""
        anno = self.anno_aliquote.value()
        prima = self._tabella(self.codice_comune).get(str(anno - 1))
        if prima is None:
            self.errore(f"Per questo comune non ci sono aliquote del {anno - 1}.")
            return
        campi = [*self.aliquote.values(), self.per_categoria, self.particolari]
        if any(c.text().strip() for c in campi) and self.chiedi(
                f"Le caselle sono già riempite. Sostituirle con le aliquote del {anno - 1}?", "Sostituisci") != 0:
            return
        self._scrivi_aliquote(prima)
        self.fonte.clear()
        self.fonte.setFocus()
        self.fonte_mostrata.setText(f"Caricate le aliquote del {anno - 1}, non ancora salvate. Controllarle sulla delibera del "
                                    f"{anno}, scriverla nella casella «Delibera» e premere «Salva le aliquote».")

    def _scrivi_aliquote(self, anno: dict):
        for k, campo in self.aliquote.items():
            campo.setText(a_testo(anno.get(k)))
        self.per_categoria.setText(coppie_in_testo(anno.get("per_categoria", {})))
        self.particolari.setText(coppie_in_testo(anno.get("particolari", {})))

    def altro_comune(self):
        codice, si = QInputDialog.getText(self, NOME, "Codice catastale del comune, ad esempio F604:")
        if si and CODICE_COMUNE.fullmatch(codice.strip().upper()):
            if not self.puo_lasciare_le_aliquote():
                return
            self.codice_comune = codice.strip().upper()
            self.aggiorna_comuni()
        elif si:
            self.errore("Servono una lettera e tre cifre, ad esempio F604.")

    def salva_anno(self) -> bool:
        try:
            aliquote = {k: da_testo("aliquota", e.text()) for k, e in self.aliquote.items()}
            for k, v in aliquote.items():
                if isinstance(v, str):
                    raise ErroreCaso(f"{FATTISPECIE[k]}: «{v}» non si capisce. Scrivere ad esempio 10,6.")
            salva_aliquote(self.archivio, self.codice_comune, self.nome_comune.text(), self.anno_aliquote.value(),
                           self.fonte.text(), aliquote, coppie_da_testo(self.per_categoria.text()),
                           coppie_da_testo(self.particolari.text()))
        except (OSError, ValueError) as errore:
            self.errore(f"Aliquote non salvate. {errore}")
            return False
        self.statusBar().showMessage("Aliquote salvate: valgono per tutti i clienti.", 6000)
        self.aggiorna_comuni()
        self.ricalcola()
        return True

    # --- F24 --------------------------------------------------------------------------------------------

    def _pagina_f24(self) -> QWidget:
        pagina = QWidget(objectName="pagina")
        colonne = QHBoxLayout(pagina)
        colonne.setContentsMargins(24, 20, 24, 16)
        colonne.setSpacing(24)
        sinistra = QVBoxLayout()
        self.titolo_f24 = etichetta("", "titolo")
        sinistra.addWidget(self.titolo_f24)
        self.rate = {k: QRadioButton(NOMI_RATE[k]) for k in RATE}
        oggi = date.today()
        self.rate["saldo" if date(oggi.year, 6, 16) < oggi <= date(oggi.year, 12, 16) else "acconto"].setChecked(True)
        for b in self.rate.values():
            b.toggled.connect(lambda acceso: acceso and self.mostra_f24())
        sinistra.addLayout(riga(*self.rate.values()))
        self.pagamento = QLineEdit(f"{oggi:%d/%m/%Y}", toolTip="Dopo la scadenza si aggiungono da soli sanzione e interessi.")
        self.pagamento.setMaximumWidth(120)
        self.pagamento.setAccessibleName("Giorno del pagamento")
        self.pagamento.textChanged.connect(self.mostra_f24)
        self.erede = QCheckBox("Paga un erede: solo interessi")
        self.erede.setToolTip("La sanzione non passa agli eredi (art. 8 D.Lgs. 472/1997).")
        self.schema_atto = QCheckBox("Il Comune ha già mandato lo schema di atto")
        self.variati = QCheckBox("Immobili variati")
        self.variati.setToolTip("Barra la casella dell'F24: serve se una variazione richiede la dichiarazione IMU.")
        self.ordinario = QCheckBox("Sul modello ordinario")
        self.ordinario.setToolTip("Di solito basta il semplificato: un foglio con due copie.")
        self.con_scadenza = QCheckBox("Scrivi la scadenza in alto")
        self.con_scadenza.setToolTip("In piccolo, come promemoria per chi paga.")
        for b in (self.erede, self.schema_atto, self.variati):
            b.toggled.connect(self.mostra_f24)
        sinistra.addLayout(riga(QLabel("Giorno del pagamento"), self.pagamento, self.variati))
        sinistra.addLayout(riga(self.ordinario, self.con_scadenza))
        sinistra.addWidget(etichetta("Ravvedimento, se si paga in ritardo", "sezione"))
        sinistra.addLayout(riga(self.erede, self.schema_atto))
        self.righe_f24 = tabella("Comune", "Tributo", "Rata", "Dovuto", "Già versato", "Ritardo", "Sanzione", "Interessi", "Da pagare")
        self.righe_f24.setEditTriggers(QTableWidget.EditTrigger.AllEditTriggers)
        self.righe_f24.cellChanged.connect(self._leggi_versato)
        sinistra.addWidget(self.righe_f24, 2)
        sinistra.addWidget(etichetta("Se una parte è già stata pagata, scriverla nella colonna «Già versato»: 0 se non è stato pagato niente.",
                                     "tenue"))
        sinistra.addWidget(etichetta("F24 già stampati per questo cliente", "sezione"))
        self.voci_f24 = []
        self.stampati = QListWidget()
        self.stampati.setAccessibleName("F24 già stampati")
        self.stampati.itemDoubleClicked.connect(lambda _: self.apri_stampato())
        self.stampati.currentRowChanged.connect(lambda n: self.b_apri_f24.setEnabled(n >= 0))
        sinistra.addWidget(self.stampati, 1)
        self.b_apri_f24 = pulsante("Apri il PDF", self.apri_stampato)
        self.b_apri_f24.setEnabled(False)
        sinistra.addLayout(riga(self.b_apri_f24))
        colonne.addLayout(sinistra, 5)
        crema = QFrame(objectName="crema")
        crema.setMinimumWidth(320)
        c = QVBoxLayout(crema)
        c.setContentsMargins(20, 18, 20, 18)
        self.t_f24, self.v_f24 = etichetta(), etichetta("", "totale")
        self.b_crea = pulsante("Crea il PDF", self.stampa, "Salva il caso e mette il PDF nella cartella del cliente.", True)
        self.b_ritocca = pulsante("Cambia a mano…", self.ritocca, "Apre questo F24 nella scheda «Altri F24», dove si può modificare ogni casella.")
        self.b_prospetto = pulsante("Prospetto per il cliente", self.stampa_prospetto,
                                    "Un PDF da dare al cliente: immobili, imposta, quanto pagare ed entro quando.")
        self.note_f24 = etichetta()
        self.note_f24.setAlignment(Qt.AlignmentFlag.AlignTop)
        for w in (self.t_f24, self.v_f24, self.b_crea, self.b_prospetto, self.b_ritocca):
            c.addWidget(w)
        zona = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        zona.setWidget(self.note_f24)
        c.addWidget(zona, 1)
        colonne.addWidget(crema, 3)
        return pagina

    @property
    def rata(self) -> str:
        return next(k for k, b in self.rate.items() if b.isChecked())

    def come_si_paga(self) -> Pagamento:
        giorno = da_testo("dal", self.pagamento.text())
        if not isinstance(giorno, date):
            raise ErroreCaso("Scrivere il giorno del pagamento, ad esempio 30/06/2027.")
        return Pagamento(giorno, self.erede.isChecked(), self.schema_atto.isChecked(), self.variati.isChecked())

    def _leggi_versato(self, n: int, colonna: int):
        if self._riempio or colonna != VERSATO or not 0 <= n < len(self.voci_f24):
            return
        v, importo = self.voci_f24[n], da_testo("importo", self.righe_f24.item(n, colonna).text())
        if isinstance(importo, str):
            self.errore(f"«{importo}» non è un importo. Scrivere ad esempio 120,00.")
        else:
            altri = [x for x in self.dati.get("versamenti", [])
                     if (x["rata"], x["comune"], str(x["tributo"])) != (v.rata, v.comune, v.tributo)]
            if importo is not None:
                altri.append({"rata": v.rata, "comune": v.comune, "tributo": v.tributo, "importo": importo})
            self.dati["versamenti"] = altri
            self._cambiato()
        self.mostra_f24()

    def mostra_f24(self, *_):
        r, righe, testo = self.risultato, [], ""
        self.voci_f24 = []
        self.titolo_f24.setText(self.titolo_caso.text())
        if r:
            try:
                come = self.come_si_paga()
                self.voci_f24 = voci(r, self.rata, come)
                righe = righe_della_rata(r, self.rata, come)
                self.con_scadenza.setText(f"Scrivi la scadenza in alto, {scadenza_di(r, self.rata, come):%d/%m/%Y}")
                testo = "Da controllare\n" + "\n".join(f"• {n}" for n in note_di_stampa(r, self.rata, come))
            except ErroreCaso as errore:
                testo = str(errore)
        elif self.dati is not None:
            testo = "Il calcolo non è completo: vedere la scheda Calcolo."
        self._riempio = True
        self.righe_f24.setRowCount(len(self.voci_f24))
        for n, v in enumerate(self.voci_f24):
            tardi = v.ritardo if v.ritardo.giorni else None
            valori = (v.comune, v.tributo, v.rata, euro(v.dovuto), "" if v.versato is None else euro(v.versato),
                      f"{tardi.giorni} giorni" if tardi else "", euro(tardi.sanzione) if tardi else "",
                      euro(tardi.interessi) if tardi else "", euro(v.totale))
            for k, valore in enumerate(valori):
                cella = QTableWidgetItem(valore)
                if k == VERSATO:
                    cella.setBackground(QColor(CREMA))
                else:
                    cella.setFlags(cella.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.righe_f24.setItem(n, k, cella)
        self._riempio = False
        self.t_f24.setText(f"{NOMI_RATE[self.rata]} {self.dati['anno'] if self.dati else ''}")
        self.v_f24.setText(f"€ {euro(sum(x['importo'] for x in righe))}" if righe else "—")
        self.note_f24.setText(testo)
        for b in (self.b_crea, self.b_ritocca):
            b.setEnabled(bool(righe))
        self.b_prospetto.setEnabled(r is not None)
        self.pdf = [d.percorso for d in self.del_caso.documenti() if d.tipo == "F24"] if self.del_caso else []
        self.stampati.clear()
        self.stampati.addItems([p.stem for p in self.pdf])

    def _modello(self) -> str:
        return "ordinario" if self.ordinario.isChecked() else "semplificato"

    def _entro(self) -> date | None:
        return scadenza_di(self.risultato, self.rata, self.come_si_paga()) if self.con_scadenza.isChecked() else None

    def ritocca(self):
        try:
            self.altri.mostra(modulo_imu(self.risultato, self.rata, self.come_si_paga(), self._modello(), self._entro()))
        except ErroreCaso as errore:
            self.errore(str(errore))

    def stampa(self) -> Path | None:
        if self.modificato and not self.salva():
            return None
        try:
            percorso, fogli = conserva_f24(self.del_caso.cartella, self.risultato, self.rata, self.come_si_paga(), self._modello(), self._entro())
        except (OSError, ValueError) as errore:
            self.errore(f"F24 non creato. {errore}")
            return None
        self.mostra_f24()
        self.statusBar().showMessage(f"F24 salvato: {percorso.name}" + (f", {fogli} fogli da pagare tutti" if fogli > 1 else ""))
        if self.cliente == self.del_caso:
            self.mostra_cliente(self.cliente)
        self._apri_fuori(percorso)
        return percorso

    def chiedi_studio(self) -> str | None:
        """Le righe dell'intestazione, oppure None se si annulla."""
        testo, si = QInputDialog.getMultiLineText(self, "Intestazione dello studio", "Compare in alto nei prospetti per i clienti. La prima riga "
                                                  "è il nome, le altre indirizzi e telefono.\nSi può lasciare vuota.", studio_ricordato() or "")
        return testo if si else None

    def cambia_studio(self) -> bool:
        testo = self.chiedi_studio()
        if testo is None:
            return False
        try:
            ricorda_studio(testo)
        except OSError as errore:
            self.errore(f"Intestazione non salvata. {errore}")
            return False
        self.statusBar().showMessage("Intestazione dei prospetti salvata su questo computer.")
        return True

    def stampa_prospetto(self) -> Path | None:
        if self.modificato and not self.salva():
            return None
        if studio_ricordato() is None and not self.cambia_studio():   # solo la prima volta
            return None
        try:
            percorso = conserva_prospetto(self.del_caso.cartella, self.risultato, self.rata, self.come_si_paga())
        except (OSError, ValueError) as errore:
            self.errore(f"Prospetto non creato. {errore}")
            return None
        self.statusBar().showMessage(f"Prospetto salvato: {percorso.name}")
        if self.cliente == self.del_caso:
            self.mostra_cliente(self.cliente)
        self._apri_fuori(percorso)
        return percorso

    def apri_stampato(self):
        n = self.stampati.currentRow()
        if 0 <= n < len(self.pdf):
            self._apri_fuori(self.pdf[n])


def prepara(app: QApplication):
    """Stesso aspetto su Windows e Linux, sempre chiaro: i colori sono scelti per lo sfondo chiaro."""
    app.setStyle("Fusion")
    colori = QPalette(QColor(GHIACCIO))
    colori.setColor(QPalette.ColorRole.Base, QColor("white"))
    colori.setColor(QPalette.ColorRole.Highlight, QColor(BLU))
    colori.setColor(QPalette.ColorRole.PlaceholderText, QColor("#7A8498"))
    app.setPalette(colori)
    app.setStyleSheet(STILE)
    app.setApplicationName(NOME)
    app.setWindowIcon(QIcon(str(CARTELLA / "icona.ico")))


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    prepara(app)
    finestra = Finestra()
    finestra.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
