"""TODO"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from stagebox.live.net import lan_addresses, new_pin
from stagebox.ui.theme import T

if TYPE_CHECKING:
    from stagebox.ui.main_window import MainWindow


def qr_pixmap(text: str, size: int = 190):
    """QR code via the optional `segno` package (pip install segno). Returns None if unavailable."""
    try:
        import segno
    except ImportError:
        return None
    matrix = segno.make(text, error="m").matrix
    n, border = len(matrix), 2
    scale = max(1, size // (n + 2 * border))
    side = (n + 2 * border) * scale
    img = QImage(side, side, QImage.Format.Format_RGB32)
    img.fill(QColor("#ffffff"))
    p = QPainter(img)
    for y, row in enumerate(matrix):
        for x, v in enumerate(row):
            if v:
                p.fillRect((x + border) * scale, (y + border) * scale, scale, scale, QColor("#000000"))
    p.end()
    return QPixmap.fromImage(img)


class ShareDialog(QDialog):
    """One screen: start sharing, show a big QR + link, pick the network address, and
    see who is connected. Works for same-Wi-Fi and phone-hotspot alike."""

    def __init__(self, win: "MainWindow") -> None:
        super().__init__(win)
        self.win, self.live = win, win.live
        self.setWindowTitle("Share with phones & other computers")
        self.setMinimumWidth(680)
        s = win.settings
        self.live.allow_edit = str(s.value("live/allow_edit", "true")) == "true"
        self.live.require_code = str(s.value("live/require_code", "true")) == "true"
        self.edit_pin = str(s.value("live/edit_pin", "")) or new_pin()
        self.view_pin = str(s.value("live/view_pin", "")) or new_pin()
        lay = QVBoxLayout(self)
        lay.setSpacing(12)

        head = QHBoxLayout()
        self.toggle = QPushButton("Start sharing")
        self.toggle.setObjectName("Primary")
        self.toggle.setMinimumHeight(38)
        self.toggle.clicked.connect(self._toggle)
        self.status = QLabel("")
        self.status.setTextFormat(Qt.TextFormat.RichText)
        head.addWidget(self.toggle)
        head.addSpacing(12)
        head.addWidget(self.status)
        head.addStretch(1)
        lay.addLayout(head)

        body = QHBoxLayout()
        body.setSpacing(18)
        # left: QR
        qr_col = QVBoxLayout()
        self.qr = QLabel("")
        self.qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr.setFixedSize(260, 260)
        self.qr.setObjectName("Card")
        qr_col.addWidget(self.qr)
        self.scan_hint = QLabel("Point a phone camera at the code")
        self.scan_hint.setObjectName("Dim")
        self.scan_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_col.addWidget(self.scan_hint)
        body.addLayout(qr_col)

        # right: options
        right = QVBoxLayout()
        right.setSpacing(8)
        right.addWidget(QLabel("Network"))
        self.addr = QComboBox()
        self.addr.currentIndexChanged.connect(self._update_link)
        right.addWidget(self.addr)
        self.addr_hint = QLabel("")
        self.addr_hint.setObjectName("Dim")
        self.addr_hint.setWordWrap(True)
        right.addWidget(self.addr_hint)

        right.addSpacing(6)
        self.mode = QComboBox()
        self.mode.addItems(["Link for guests who can edit", "Link for view-only guests"])
        self.mode.currentIndexChanged.connect(self._update_link)
        right.addWidget(self.mode)
        self.link = QLineEdit()
        self.link.setReadOnly(True)
        right.addWidget(self.link)
        btns = QHBoxLayout()
        copy = QPushButton("Copy link")
        copy.clicked.connect(lambda: (QApplication.clipboard().setText(self.link.text()), win.toast("Link copied")))
        refresh = QPushButton("Refresh")
        refresh.setToolTip("Re-detect addresses after switching Wi-Fi / hotspot")
        refresh.clicked.connect(self._sync)
        trouble = QPushButton("Having trouble?")
        trouble.clicked.connect(self._help)
        btns.addWidget(copy)
        btns.addWidget(refresh)
        btns.addWidget(trouble)
        btns.addStretch(1)
        right.addLayout(btns)

        right.addSpacing(6)
        self.require = QCheckBox("Require an access code to join")
        self.require.setChecked(self.live.require_code)
        self.require.toggled.connect(self._require_toggled)
        right.addWidget(self.require)
        self.code_lbl = QLabel("")
        self.code_lbl.setTextFormat(Qt.TextFormat.RichText)
        self.code_lbl.setWordWrap(True)
        right.addWidget(self.code_lbl)
        self.newc = QPushButton("New codes")
        self.newc.clicked.connect(self._new_codes)
        self.allow = QCheckBox("Guests can edit (uncheck for view-only event)")
        self.allow.setChecked(self.live.allow_edit)
        self.allow.toggled.connect(self._allow_toggled)
        right.addWidget(self.newc)
        right.addWidget(self.allow)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Port"))
        self.port = QSpinBox()
        self.port.setRange(1024, 65535)
        self.port.setValue(int(s.value("live/port", 8765)))
        row2.addWidget(self.port)
        row2.addStretch(1)
        right.addLayout(row2)
        right.addStretch(1)
        body.addLayout(right, 1)
        lay.addLayout(body)

        cap = QLabel("CONNECTED")
        cap.setObjectName("Caption")
        lay.addWidget(cap)
        self.users = QListWidget()
        self.users.setMaximumHeight(110)
        lay.addWidget(self.users)
        note = QLabel("On the same Wi-Fi, guests just scan the code. Using a phone's hotspot works too — connect this "
                      "computer to the hotspot first, then pick the “Phone hotspot” address. Traffic on the local "
                      "network isn't encrypted, so only share with your crew. Your firewall may ask to allow the app "
                      "the first time.")
        note.setWordWrap(True)
        note.setObjectName("Dim")
        lay.addWidget(note)

        self.live.clientsChanged.connect(self._refresh_users)
        self.live.runningChanged.connect(self._sync)
        self._sync()

    def _toggle(self) -> None:
        if self.live.running:
            self.live.stop()
            return
        try:
            self.live.start(self.port.value(), self.edit_pin, self.view_pin, self.require.isChecked())
        except OSError as ex:
            QMessageBox.warning(self, "Could not start", f"Port {self.port.value()} is not available.\n\n{ex}")
            return
        self.win.settings.setValue("live/port", self.port.value())
        self.win.settings.setValue("live/edit_pin", self.edit_pin)
        self.win.settings.setValue("live/view_pin", self.view_pin)

    def _allow_toggled(self, v: bool) -> None:
        self.win.settings.setValue("live/allow_edit", "true" if v else "false")
        self.live.set_allow_edit(v)

    def _require_toggled(self, v: bool) -> None:
        self.win.settings.setValue("live/require_code", "true" if v else "false")
        self.live.set_require_code(v)
        self._update_link()

    def _new_codes(self) -> None:
        self.edit_pin, self.view_pin = new_pin(), new_pin()
        self.win.settings.setValue("live/edit_pin", self.edit_pin)
        self.win.settings.setValue("live/view_pin", self.view_pin)
        if self.live.running:
            self.live.set_pins(self.edit_pin, self.view_pin)
        self._update_link()

    def _sync(self) -> None:
        run = self.live.running
        self.toggle.setText("Stop sharing" if run else "Start sharing")
        self.port.setEnabled(not run)
        self.addr.blockSignals(True)
        self.addr.clear()
        if run:
            for ip, label in lan_addresses():
                self.addr.addItem(f"{label}   ({ip})", ip)
            hot = next((i for i in range(self.addr.count()) if "hotspot" in self.addr.itemText(i).lower()), -1)
            if hot >= 0:
                self.addr.setCurrentIndex(hot)
        self.addr.blockSignals(False)
        self.status.setText(f'<span style="color:{T["green"] if run else T["dim"]};font-weight:700">'
                            f'{"●  Sharing is ON" if run else "○  Not sharing yet"}</span>')
        self._update_link()
        self._refresh_users()

    def _update_link(self) -> None:
        run = self.live.running
        for w in (self.mode, self.addr, self.link, self.require, self.allow, self.newc):
            w.setEnabled(run)
        need = self.require.isChecked()
        editing = self.mode.currentIndex() == 0
        pin = self.edit_pin if editing else self.view_pin
        ip = self.addr.currentData() or ""
        base = f"http://{ip}:{self.live.port}/" if run and ip else ""
        url = base + (f"#pin={pin}" if base and (need or editing) else "")
        self.link.setText(url)
        lbl = self.addr.currentText().lower()
        if "hotspot" in lbl:
            self.addr_hint.setText("Phones joined to this hotspot can reach the laptop at this address.")
        elif run and ip.startswith("127."):
            self.addr_hint.setText("Only this computer can open this address. Connect to Wi-Fi or a hotspot to let "
                                   "others join.")
        else:
            self.addr_hint.setText("Guests must be on this same Wi-Fi / network.")
        if need:
            self.code_lbl.setText(f'Edit code <b style="font-size:15pt;letter-spacing:2px">{self.edit_pin}</b> '
                                  f'&nbsp;·&nbsp; View code <b style="font-size:15pt;letter-spacing:2px">{self.view_pin}</b>')
            self.scan_hint.setText("Scan to join — no typing. Or share the link + code.")
        else:
            self.code_lbl.setText(f'<span style="color:{T["yellow"]}">Anyone on this network can view without a code. '
                                  'Editing needs the edit code.</span>')
            self.scan_hint.setText("Scan to join and edit. Without the code, guests can only view.")
        pm = qr_pixmap(url, 250) if url else None
        if pm:
            self.qr.setPixmap(pm)
        elif url:
            self.qr.setPixmap(QPixmap())
            self.qr.setText("QR needs the “segno” package\n(pip install segno)\n\nUse the link below instead.")
        else:
            self.qr.setPixmap(QPixmap())
            self.qr.setText("Press “Start sharing”\nto show a QR code")

    def _help(self) -> None:
        ip = self.addr.currentData() or "192.168.43.x"
        port = self.live.port or self.port.value()
        html_txt = f"""<b>If a device can't open the page</b><br><br>
        <b>1 · Use the right address.</b> Pick the one marked “use this”. On a phone hotspot it's the
        <b>Phone hotspot</b> address (iPhone 172.20.10.x, Android 192.168.43.x), not the Wi-Fi one. Current: <b>{ip}:{port}</b>.<br><br>
        <b>2 · Everyone on the same hotspot.</b> The laptop AND every guest must be joined to the <i>same</i> hotspot's
        Wi-Fi. On a guest phone, being on its own mobile data instead of the hotspot is the usual reason the page won't load.<br><br>
        <b>3 · Allow it through the firewall (most common cause).</b><br>
        • Windows: when the “Windows Security Alert” appeared the first time you shared, you must click <b>Allow access</b>
        and tick the network type shown (a hotspot is usually “Public”). If you dismissed it, remove and re-add the app
        under Windows Defender Firewall → Allow an app, or allow TCP port {port}.<br>
        • Linux: if you run a firewall (ufw / firewalld), allow the port, e.g. <tt>sudo ufw allow {port}/tcp</tt>.<br>
        • macOS: System Settings → Network → Firewall → allow incoming for the app.<br><br>
        <b>4 · Test from the hosting phone itself.</b> Open <tt>http://{ip}:{port}</tt> in the browser of the phone that's
        sharing the hotspot. If that works but other devices don't, the hotspot has “client isolation” / “AP isolation”
        turned on — turn it off in the hotspot settings (some Android phones have this).<br><br>
        <b>5 · Still nothing?</b> Try a different port (some are blocked), or fall back to real Wi-Fi or a small travel
        router — those never isolate devices."""
        box = QMessageBox(self)
        box.setWindowTitle("Connection help")
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(html_txt)
        box.exec()

    def _refresh_users(self) -> None:
        self.users.clear()
        if not self.live.running:
            self.users.addItem("Not sharing.")
            return
        self.users.addItem("Host  ·  this computer")
        for c in self.live._client_list():
            where = "following you" if not c.act else (self.win.doc.act_by_id(c.act).name
                                                        if self.win.doc.act_by_id(c.act) else "")
            self.users.addItem(f"{c.name}   ·   {'can edit' if c.role == 'edit' else 'view only'}   ·   {where}   ·   {c.addr}")
