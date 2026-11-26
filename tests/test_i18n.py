from stagebox.ui import i18n
from tests.test_gui_smoke import win  # noqa: F401 - fixture


def test_portuguese_interface(qapp, win):  # noqa: F811
    try:
        i18n.install(qapp, "pt")
        win.hide()
        win.show()                                           # translated when shown
        qapp.processEvents()
        titles = [a.text() for a in win.menuBar().actions()]
        assert titles[:3] == ["&Ficheiro", "&Editar", "&Ver"]
        assert win.act_save.text() == "Guardar"
        assert win.in_page.model.headerData(1, __import__("PySide6.QtCore", fromlist=["Qt"]).Qt.Orientation.Horizontal) \
            == "Nome do canal"
        win.show_page(1)
        assert "Resumo" in win.crumb.text()
    finally:
        i18n.set_language("en")
