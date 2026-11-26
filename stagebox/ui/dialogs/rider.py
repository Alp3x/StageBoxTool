"""TODO"""
from __future__ import annotations

import html
import os
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from stagebox.core.constants import BOX_COLORS, GROUP_NAMES, MAX_ACTS, NO_BOX
from stagebox.core.diff import diff_states
from stagebox.core.event import Act
from stagebox.core.state import blank_input, blank_output, norm_desk
from stagebox.logs import log
from stagebox.rider_support import RI
from stagebox.ui.theme import T

if TYPE_CHECKING:
    from stagebox.ui.main_window import MainWindow


class RiderWorker(QThread):
    progress = Signal(str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, path: str, force_ocr: bool, read_plot: bool) -> None:
        super().__init__()
        self.path, self.force_ocr, self.read_plot = path, force_ocr, read_plot
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            res = RI.import_rider(self.path, force_ocr=self.force_ocr, read_plot=self.read_plot,
                                  progress=self.progress.emit, cancelled=lambda: self._cancel)
            self.done.emit(res)
        except RI.ImportCancelled:
            self.failed.emit("")
        except (ValueError, SystemExit) as ex:
            self.failed.emit(str(ex))
        except Exception as ex:                                     # noqa: BLE001 - shown to the user
            log.exception("rider import")
            self.failed.emit(f"Could not read this PDF ({type(ex).__name__}: {ex})")


class RiderImportDialog(QDialog):
    IN_COLS = ["", "Ch", "Name", "Mic / DI", "Group", "Location", "Player", "Note"]
    OUT_COLS = ["", "Out", "Name", "Gear", "Player", "Note"]

    def __init__(self, win: "MainWindow", path: str | None = None) -> None:
        super().__init__(win)
        self.win, self.worker, self.result, self.path = win, None, None, None
        self.setWindowTitle("Import artist rider")
        self.setAcceptDrops(True)
        self.resize(1040, 720)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 14)
        lay.setSpacing(10)
        head = QLabel("Import artist rider")
        head.setObjectName("PageTitle")
        sub = QLabel("Reads the input list, monitor outputs, instrument groups and the stage plot from a rider PDF. "
                     "Nothing is added until you press Import — and it can be undone.")
        sub.setObjectName("Dim")
        sub.setWordWrap(True)
        lay.addWidget(head)
        lay.addWidget(sub)

        # file picker / drop zone
        self.drop = QFrame()
        self.drop.setObjectName("Card")
        dl = QHBoxLayout(self.drop)
        dl.setContentsMargins(14, 12, 14, 12)
        self.file_lbl = QLabel("Drop a rider PDF here, or")
        self.file_lbl.setWordWrap(True)
        self.btn_browse = QPushButton("Choose PDF…")
        self.btn_browse.clicked.connect(self._browse)
        self.opt_plot = QCheckBox("Read stage plot")
        self.opt_ocr = QCheckBox("Force OCR")
        s = win.settings
        self.opt_plot.setChecked(str(s.value("rider/plot", "true")) == "true")
        self.opt_ocr.setChecked(str(s.value("rider/ocr", "false")) == "true")
        self.opt_plot.setToolTip("Look for a STAGE PLOT page and place each channel where the plot shows it.")
        self.opt_ocr.setToolTip("Read the pages as images. Use for scanned riders (slower).")
        ok, msg = RI.ocr_status() if RI else (False, "")
        self.ocr_lbl = QLabel(("● " if ok else "○ ") + msg)
        self.ocr_lbl.setObjectName("Dim")
        self.ocr_lbl.setToolTip("OCR is only needed for scanned riders and stage plots drawn as pictures.")
        if not ok:
            self.opt_ocr.setEnabled(False)
        dl.addWidget(self.file_lbl, 1)
        dl.addWidget(self.btn_browse)
        dl.addSpacing(12)
        dl.addWidget(self.opt_plot)
        dl.addWidget(self.opt_ocr)
        dl.addWidget(self.ocr_lbl)
        lay.addWidget(self.drop)

        # progress
        prow = QHBoxLayout()
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setMaximumHeight(8)
        self.bar.setTextVisible(False)
        self.status = QLabel("")
        self.status.setObjectName("Dim")
        self.btn_stop = QPushButton("Stop")
        self.btn_stop.clicked.connect(self._stop)
        prow.addWidget(self.status)
        prow.addWidget(self.bar, 1)
        prow.addWidget(self.btn_stop)
        self.prog = QWidget()
        self.prog.setLayout(prow)
        self.prog.hide()
        lay.addWidget(self.prog)

        # result
        self.res = QWidget()
        rl = QVBoxLayout(self.res)
        rl.setContentsMargins(0, 0, 0, 0)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.TextFormat.RichText)
        self.warn = QLabel("")
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet(f"color: {T['yellow']};")
        rl.addWidget(self.summary)
        rl.addWidget(self.warn)
        form = QHBoxLayout()
        self.name = QLineEdit()
        self.name.setMaxLength(60)
        self.day = QComboBox()
        for i in range(len(win.doc.days)):
            self.day.addItem(win.doc.day_label(i))
        self.day.setCurrentIndex(min(win.doc.act.day, self.day.count() - 1))
        self.stage = QComboBox()
        self.stage.addItems(list(win.doc.ev.get("stages") or ["Main Stage"]))
        self.stage.setCurrentText(win.doc.act.stage)
        self.target = QComboBox()
        self.target.addItems(["Add as a new act", f"Replace channels of “{win.doc.act.name}”"])
        for lbl, w in (("Act", self.name), ("Day", self.day), ("Stage", self.stage), ("Import as", self.target)):
            form.addWidget(QLabel(lbl))
            form.addWidget(w, 2 if w is self.name else 1)
        rl.addLayout(form)
        self.tabs = QTabWidget()
        self.t_in = self._table(self.IN_COLS)
        self.t_out = self._table(self.OUT_COLS)
        self.tabs.addTab(self.t_in, "Inputs")
        self.tabs.addTab(self.t_out, "Outputs")
        rl.addWidget(self.tabs, 1)
        legend = QLabel("Untick rows you don't want. Every cell can be edited. "
                        "<span style='color:%s'>■</span> rows worth a second look (no mic/DI, unclear group, or not on the plot)."
                        % T["yellow"])
        legend.setObjectName("Dim")
        legend.setTextFormat(Qt.TextFormat.RichText)
        rl.addWidget(legend)
        self.res.hide()
        lay.addWidget(self.res, 1)
        self.empty = QLabel("📄\n\nNo rider loaded yet")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setObjectName("Dim")
        lay.addWidget(self.empty, 1)

        # bottom
        bottom = QHBoxLayout()
        self.opt_boxes = QCheckBox("Use my current stage boxes")
        self.opt_boxes.setToolTip("Keep the box layout of the current act. Untick to use the box layout "
                                  "the importer suggests for this rider.")
        self.opt_rpatch = QCheckBox("Use the rider's own box patch")
        self.opt_rpatch.setToolTip("The rider has a SUBBOX / BOX column (A1, B5…): patch those channels exactly there.")
        self.opt_rpatch.setChecked(True)
        self.opt_rpatch.hide()
        self.opt_patch = QCheckBox("Auto-patch")
        self.opt_open = QCheckBox("Show stage plot afterwards")
        bottom.addWidget(self.opt_rpatch)
        for w, key, default in ((self.opt_boxes, "boxes", "true"), (self.opt_patch, "patch", "true"),
                                (self.opt_open, "open", "true")):
            w.setChecked(str(s.value(f"rider/{key}", default)) == "true")
            bottom.addWidget(w)
        bottom.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self.btn_import = QPushButton("Import")
        self.btn_import.setObjectName("Primary")
        self.btn_import.setEnabled(False)
        self.btn_import.clicked.connect(self._import)
        bottom.addWidget(cancel)
        bottom.addWidget(self.btn_import)
        lay.addLayout(bottom)
        if RI is None:
            self.file_lbl.setText("The rider importer isn't available: rider_import.py or pdfplumber is missing.\n"
                                  "Install with:  pip install pdfplumber")
            self.btn_browse.setEnabled(False)
        elif path:
            QTimer.singleShot(0, lambda: self.load(path))

    def _table(self, cols: list) -> QTableWidget:
        t = QTableWidget(0, len(cols))
        t.setHorizontalHeaderLabels(cols)
        t.verticalHeader().setVisible(False)
        t.setAlternatingRowColors(True)
        t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        h = t.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        h.setStretchLastSection(True)
        return t

    # ---- loading ----
    def _browse(self) -> None:
        start = str(self.win.settings.value("rider/dir", self.win._last_dir()))
        path, _f = QFileDialog.getOpenFileName(self, "Choose a rider PDF", start, "PDF files (*.pdf);;All files (*)")
        if path:
            self.load(path)

    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasUrls() and any(u.toLocalFile().lower().endswith(".pdf") for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:
        for u in e.mimeData().urls():
            if u.toLocalFile().lower().endswith(".pdf"):
                self.load(u.toLocalFile())
                break

    def load(self, path: str) -> None:
        if RI is None or (self.worker and self.worker.isRunning()):
            return
        self.path = path
        self.win.settings.setValue("rider/dir", os.path.dirname(path))
        self.file_lbl.setText(f"<b>{html.escape(os.path.basename(path))}</b>")
        self.btn_import.setEnabled(False)
        self.btn_browse.setEnabled(False)
        self.status.setText("Starting…")
        self.prog.show()
        self.worker = RiderWorker(path, self.opt_ocr.isChecked(), self.opt_plot.isChecked())
        self.worker.progress.connect(self.status.setText)
        self.worker.done.connect(self._loaded)
        self.worker.failed.connect(self._failed)
        self.worker.finished.connect(lambda: (self.prog.hide(), self.btn_browse.setEnabled(True)))
        self.worker.start()

    def _stop(self) -> None:
        if self.worker:
            self.worker.cancel()
            self.status.setText("Stopping…")

    def _failed(self, msg: str) -> None:
        if msg:
            QMessageBox.warning(self, "Rider import", msg)

    def _loaded(self, res: dict) -> None:
        self.result = res
        p = res["parsed"]
        names = {a.name.lower() for a in self.win.doc.acts}
        self.name.setText(res["name"])
        plot = p.get("plot") or {}
        chips = [f"<b>{len(p['inputs'])}</b> inputs", f"<b>{len(p['outputs'])}</b> outputs"]
        groups: dict = {}
        for r in p["inputs"]:
            groups[r.get("group") or "Other"] = groups.get(r.get("group") or "Other", 0) + 1
        chips.append(" · ".join(f"{g} {c}" for g, c in sorted(groups.items(), key=lambda kv: -kv[1])))
        if plot.get("page"):
            chips.append(f"stage plot on page {plot['page']} → {plot['placed_in']} inputs placed")
        else:
            chips.append("no stage plot read — positions come from instrument groups")
        if res.get("ocr"):
            chips.append("read with OCR — check spelling")
        if res["name"].lower() in names:
            chips.append(f"“{html.escape(res['name'])}” is already in this festival: importing offers to update it")
        if plot.get("players"):
            chips.append("musicians: " + html.escape(", ".join(plot["players"])))
        self.summary.setText(" &nbsp;•&nbsp; ".join(chips))
        self.warn.setText("\n".join("⚠ " + w for w in res["warnings"]))
        self.warn.setVisible(bool(res["warnings"]))
        self._fill(self.t_in, [[r["ch"], r["name"], r["gear"], r.get("group", ""), r.get("location", ""),
                                r.get("player", ""), r.get("note", "")] for r in p["inputs"]],
                   [not r["gear"] or r.get("group") in ("", "Other") or (plot.get("page") and not r.get("pos"))
                    for r in p["inputs"]], group_col=4)
        self._fill(self.t_out, [[r.get("n", i + 1), r["name"], r["gear"], r.get("player", ""), r.get("note", "")]
                                for i, r in enumerate(p["outputs"])], [False] * len(p["outputs"]))
        has_sbox = any(r.get("sbox") for r in p["inputs"])
        self.opt_rpatch.setVisible(has_sbox)
        if has_sbox:
            chips.append("the rider gives its own stage box patch")
            self.summary.setText(" &nbsp;•&nbsp; ".join(chips))
        if plot.get("desk"):
            self.summary.setText(self.summary.text() + " &nbsp;•&nbsp; monitor desk position read from the plot")
        self.tabs.setTabText(0, f"Inputs ({len(p['inputs'])})")
        self.tabs.setTabText(1, f"Outputs ({len(p['outputs'])})")
        self.empty.hide()
        self.res.show()
        self.btn_import.setEnabled(bool(p["inputs"] or p["outputs"]))

    def _fill(self, t: QTableWidget, rows: list, flags: list, group_col: int = -1) -> None:
        t.setRowCount(0)
        t.setRowCount(len(rows))
        warn = QColor(T["yellow"])
        warn.setAlpha(40)
        for i, (vals, flag) in enumerate(zip(rows, flags)):
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            chk.setCheckState(Qt.CheckState.Checked)
            t.setItem(i, 0, chk)
            for c, v in enumerate(vals, start=1):
                it = QTableWidgetItem(str(v))
                if c == 1:
                    it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                    it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if c == group_col and v:
                    col = QColor(BOX_COLORS[GROUP_NAMES.index(v) % len(BOX_COLORS)] if v in GROUP_NAMES else T["dim"])
                    it.setForeground(col)
                if flag:
                    it.setBackground(warn)
                t.setItem(i, c, it)
        t.resizeColumnsToContents()
        for c in range(t.columnCount()):
            t.setColumnWidth(c, min(t.columnWidth(c) + 12, 260))

    # ---- importing ----
    def _rows(self, t: QTableWidget, src: list, keys: list) -> list:
        out = []
        for i, r in enumerate(src):
            if i >= t.rowCount() or t.item(i, 0).checkState() != Qt.CheckState.Checked:
                continue
            r = dict(r)
            for c, k in enumerate(keys, start=2):
                it = t.item(i, c)
                r[k] = (it.text() if it else "").strip()[:80]
            if r["name"]:
                out.append(r)
        return out

    def _import(self) -> None:
        if not self.result or not self.win._unlocked():
            return
        p = self.result["parsed"]
        ins = self._rows(self.t_in, p["inputs"], ["name", "gear", "group", "location", "player", "note"])
        outs = self._rows(self.t_out, p["outputs"], ["name", "gear", "player", "note"])
        if not ins and not outs:
            QMessageBox.information(self, "Rider import", "Nothing is ticked.")
            return
        name = self.name.text().strip() or "Imported act"
        data = RI.make_act(name, {**p, "inputs": ins, "outputs": outs})
        data["day"], data["stage"] = self.day.currentIndex(), self.stage.currentText()
        new = Act.from_json(data)
        doc, s = self.win.doc, self.win.settings
        if self.opt_boxes.isChecked():                 # keep the user's real stage boxes
            cur = doc.state
            snap = cur.snapshot()
            snap["show"] = name
            snap["cfg"] = dict(cur.cfg, inputs=max(cur.cfg["inputs"], new.state.cfg["inputs"]),
                               outputs=max(cur.cfg["outputs"], new.state.cfg["outputs"]))
            pad = lambda rows, n, blank: [dict(r, box=NO_BOX, socket=0) for r in rows] + \
                [blank() for _ in range(n - len(rows))]
            snap["inputs"] = pad(new.state.inputs, snap["cfg"]["inputs"], blank_input)
            snap["outputs"] = pad(new.state.outputs, snap["cfg"]["outputs"], blank_output)
            if data["patch"].get("desk"):
                snap["desk"] = norm_desk(data["patch"]["desk"])       # the rider's plot shows monitor world
            new.state.restore(snap)
            if self.opt_rpatch.isVisible() and self.opt_rpatch.isChecked():
                st_ = new.state                            # put the rider's own patch onto my boxes
                for i, r in enumerate(ins):
                    sb = r.get("sbox")
                    k = r["ch"] - 1
                    if not sb or not 0 <= k < len(st_.inputs) or sb[0] not in st_.boxes or not 1 <= sb[1] <= st_.n_sockets:
                        continue
                    if st_.mode(sb[0], sb[1]) != "IN" and sb[1] > st_.fixed_in:
                        st_.boxes[sb[0]]["socket_mode"][sb[1] - 1] = "IN"
                    if st_.socket_free("in", sb[0], sb[1], me=("in", k)):
                        st_.patch("in", k, sb[0], sb[1])
        elif not (self.opt_rpatch.isVisible() and self.opt_rpatch.isChecked()):
            for r in new.state.inputs:                       # rider patch not wanted: start unpatched
                if not r.get("direct"):
                    r["box"], r["socket"] = NO_BOX, 0
        if self.opt_patch.isChecked():
            st = new.state
            st.auto_patch("in", [i for i, r in enumerate(st.inputs) if r["name"]], switch_sockets=True, desk=True)
            st.auto_patch("out", [i for i, r in enumerate(st.outputs) if r["name"]], switch_sockets=True, desk=True)
        same = next((a for a in doc.acts if a.name.strip().lower() == name.lower()), None) \
            if self.target.currentIndex() == 0 else None
        if same is not None:                      # a newer rider for an act we already have
            lines = diff_states(same.state, new.state)
            box = QMessageBox(self)
            box.setWindowTitle("Rider import")
            box.setIcon(QMessageBox.Icon.Question)
            box.setText(f"“{same.name}” is already in this festival.")
            box.setInformativeText(f"Update it with this rider? {len(lines)} change(s) — see Show Details. "
                                   "Its time, notes and changeover ticks stay. You can undo.")
            box.setDetailedText("\n".join(lines) or "No differences in the channel lists.")
            b_upd = box.addButton("Update existing act", QMessageBox.ButtonRole.AcceptRole)
            b_new = box.addButton("Add as a new act", QMessageBox.ButtonRole.ActionRole)
            box.addButton(QMessageBox.StandardButton.Cancel)
            box.exec()
            if box.clickedButton() not in (b_upd, b_new):
                return
            if box.clickedButton() is b_upd:
                snap = new.state.snapshot()
                snap["show"] = same.name
                doc.edit(f"update “{same.name}” from rider", lambda st: st.restore(snap), act_id=same.id)
                doc.select_act(same.id)
                self.win.toast(f"Updated “{same.name}” from the new rider ({len(lines)} change(s)) · Ctrl+Z to undo")
                self.accept()
                return
        if self.target.currentIndex() == 0:
            if len(doc.acts) >= MAX_ACTS:
                QMessageBox.warning(self, "Rider import", f"A show can hold at most {MAX_ACTS} acts.")
                return
            if not doc.edit_project(f"import rider “{name}”", lambda d: d.acts.append(new)):
                return
            doc.select_act(new.id)
        else:
            snap = new.state.snapshot()
            snap["show"] = doc.state.show_name
            doc.edit("import rider channels", lambda st: st.restore(snap))
        for key, w in (("plot", self.opt_plot), ("ocr", self.opt_ocr), ("boxes", self.opt_boxes),
                       ("patch", self.opt_patch), ("open", self.opt_open)):
            s.setValue(f"rider/{key}", "true" if w.isChecked() else "false")
        st = doc.state
        unpatched = sum(1 for r in st.inputs + st.outputs
                        if r["name"] and not r.get("direct") and (r["box"] == NO_BOX or not r["socket"]))
        self.win.toast(f"Imported {len(ins)} inputs and {len(outs)} outputs from the rider"
                       + (f" · {unpatched} not patched (no free sockets)" if self.opt_patch.isChecked() and unpatched
                          else "") + " · Ctrl+Z to undo")
        if self.opt_open.isChecked():
            self.win.plot_page._auto = True
            self.win.show_page(self.win.pages.index(self.win.plot_page))
        self.accept()

    def done(self, r: int) -> None:          # closing while reading: stop the worker first
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(20000)
        super().done(r)
