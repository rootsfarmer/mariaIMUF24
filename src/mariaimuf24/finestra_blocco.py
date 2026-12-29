"""Le due finestre dell'anno nuovo per tutti i clienti: che cosa rifare, ed elenco di quello che è stato fatto."""
from __future__ import annotations

from collections import Counter

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QHeaderView, QTableWidget, QTableWidgetItem, QVBoxLayout

from .blocco import CREATO, DA_COMPLETARE, NON_CREATO, PRESENTE, Blocco
from .pezzi import etichetta, pulsante, riga
from .resoconto import euro


class SceltaBlocco(QDialog):
    CAMBIA = 2   # l'utente vuole un'altra cartella

    def __init__(self, padre, anno: int, origine, conti: Counter):
        super().__init__(padre)
        self.setWindowTitle(f"Rifare tutti per il {anno}")
        self.setMinimumWidth(560)
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(24, 20, 24, 20)
        colonna.setSpacing(12)
        colonna.addWidget(etichetta(f"Calcoli {anno} per tutti", "titolo"))
        colonna.addWidget(etichetta(f"Cartella dei calcoli vecchi:\n{origine}", "tenue"))
        colonna.addLayout(riga(pulsante("Cambia cartella…", lambda: self.done(self.CAMBIA))))
        self.dal = QComboBox()
        self.dal.setAccessibleName("Quali clienti rifare")
        totale = 0
        for a in sorted(conti, reverse=True):
            totale += conti[a]
            quali = f"Chi ha un calcolo del {a}" if a == anno - 1 else f"Chi ha un calcolo dal {a} in poi"
            self.dal.addItem(f"{quali}: {totale} client{'e' if totale == 1 else 'i'}", a)
        colonna.addWidget(self.dal)
        self.amn = QCheckBox("Crea anche il file .amn per il vecchio sito")
        self.amn.setChecked(True)
        colonna.addWidget(self.amn)
        colonna.addWidget(etichetta("I vecchi file non vengono toccati. Chi ha già il caso dell'anno nuovo resta com'è.", "tenue"))
        self.b_crea = pulsante(f"Crea i calcoli {anno}", self.accept, principale=True)
        self.b_crea.setEnabled(bool(conti))
        if not conti:
            self.dal.addItem("Nessun calcolo trovato in questa cartella")
        colonna.addLayout(riga(self.b_crea, pulsante("Annulla", self.reject)))


class ElencoBlocco(QDialog):
    def __init__(self, padre, blocco: Blocco):
        super().__init__(padre)
        self.blocco, self.scelto = blocco, None
        self.setWindowTitle(f"Calcoli {blocco.anno}")
        self.resize(1020, 600)
        colonna = QVBoxLayout(self)
        colonna.setContentsMargins(24, 20, 24, 20)
        colonna.setSpacing(12)
        conta = blocco.conta()
        colonna.addWidget(etichetta(f"Calcoli {blocco.anno} creati adesso: {blocco.nuovi()}", "titolo"))
        testo = [f"{nome}: {conta[e]}" for e, nome in ((NON_CREATO, "Non creati"), (DA_COMPLETARE, "Da completare"),
                                                       (CREATO, "Calcolati"), (PRESENTE, "C'erano già")) if conta[e]]
        if blocco.non_letti:
            testo.append(f"Vecchi file non leggibili: {len(blocco.non_letti)}, scritti in fondo all'elenco")
        colonna.addWidget(etichetta(" · ".join(testo)))
        if any(r.provvisorio for r in blocco.righe):
            colonna.addWidget(etichetta(f"* Saldo provvisorio, con le aliquote {blocco.anno - 1}. Quando ci sono quelle del {blocco.anno}, "
                                        "scriverle nella scheda Aliquote e premere di nuovo il pulsante.", "tenue"))
        colonna.addWidget(etichetta("Prima di stampare gli F24 controllare con una visura che gli immobili siano ancora gli stessi.", "tenue"))
        colonne = ("Cliente", "Esito", "Acconto", "Saldo", "Da controllare")
        self.tabella = t = QTableWidget(len(blocco.righe), len(colonne))
        t.setHorizontalHeaderLabels(colonne)
        t.verticalHeader().hide()
        t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        t.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        t.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        t.horizontalHeader().setStretchLastSection(True)
        t.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        for n, r in enumerate(blocco.righe):
            importi = ["" if x is None else euro(x) for x in (r.acconto, r.saldo)]
            note = [x for x in r.note if not x.startswith("immobili ripresi")]   # vale per tutti: è già scritto sopra
            for k, x in enumerate((r.cliente.nome, r.esito, importi[0], importi[1] + " *" * r.provvisorio, " · ".join(note))):
                voce = QTableWidgetItem(x)
                if k == 4 and note:
                    voce.setToolTip("<br>".join(f"• {y}" for y in note).replace("«", "&laquo;"))
                t.setItem(n, k, voce)
        t.cellDoubleClicked.connect(lambda *_: self.apri())
        colonna.addWidget(t, 1)
        self.b_apri = pulsante("Apri il cliente", self.apri, principale=True)
        self.b_elenco = pulsante("Apri l'elenco con Excel", self.apri_elenco, "Si apre con Excel o LibreOffice.")
        colonna.addLayout(riga(self.b_apri, self.b_elenco, pulsante("Chiudi", self.reject)))
        if blocco.righe:
            t.selectRow(0)

    def apri(self):
        n = self.tabella.currentRow()
        if n >= 0:
            self.scelto = self.blocco.righe[n]
            self.accept()

    def apri_elenco(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.blocco.elenco)))
