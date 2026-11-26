"""Interface language.

The app is written in English. For another language, every window is translated when it opens:
menus, buttons, labels, tab titles, placeholders and table headers whose text matches the dictionary.
Text built at run time (counts, names) stays as it is, and combo-box items are left alone because
some of them are read back as values. Add a language by adding a dictionary to LANGS.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QComboBox,
    QGroupBox,
    QLabel,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QTabBar,
    QTableWidget,
    QWidget,
)

PT = {
    # menus
    "&File": "&Ficheiro", "&Edit": "&Editar", "&View": "&Ver", "&Tools": "&Ferramentas", "&Help": "&Ajuda",
    "New": "Novo", "Open…": "Abrir…", "Open Recent": "Abrir recente", "New from template": "Novo a partir de modelo",
    "Save": "Guardar", "Save As…": "Guardar como…", "Save as template…": "Guardar como modelo…",
    "Snapshots (this act)…": "Instantâneos (este ato)…", "Festival revisions…": "Revisões do festival…",
    "Import artist rider (PDF)…": "Importar rider do artista (PDF)…", "Import CSV…": "Importar CSV…",
    "Show setup…  (channels & stage boxes)": "Configuração…  (canais e stage boxes)",
    "Share live session…": "Partilhar sessão ao vivo…", "Export PDF…": "Exportar PDF…", "Print…": "Imprimir…",
    "Export TXT…": "Exportar TXT…", "Export CSV…": "Exportar CSV…", "Export for console": "Exportar para a mesa",
    "X32 / M32 scene (names and colours)…": "Cena X32 / M32 (nomes e cores)…",
    "Console channel list (CSV)…": "Lista de canais para a mesa (CSV)…", "Cable labels": "Etiquetas de cabos",
    "Cable label sheet (PDF)…": "Folha de etiquetas (PDF)…",
    "Cable labels for P-touch / DYMO (CSV)…": "Etiquetas para P-touch / DYMO (CSV)…", "Quit": "Sair",
    "Undo": "Anular", "Redo": "Refazer", "Undo history…": "Histórico de alterações…", "Copy cells": "Copiar células",
    "Paste": "Colar", "Clear cells": "Limpar células", "Fill down": "Preencher para baixo",
    "Filter channels": "Filtrar canais", "Auto-patch selected…": "Patch automático dos selecionados…",
    "Quick patch from socket…": "Patch rápido a partir da tomada…", "Unpatch selected": "Desligar selecionados",
    "Auto-name empty channels…": "Nomear canais vazios…", "Insert channel preset": "Inserir predefinição de canais",
    "Go to channel…": "Ir para o canal…", "Insert channel above": "Inserir canal acima",
    "Delete channel (shift up)": "Apagar canal (subir os seguintes)", "Move channel up": "Subir canal",
    "Move channel down": "Descer canal", "Back": "Voltar", "Forward": "Avançar", "Last page": "Última página",
    "Previous act": "Ato anterior", "Next act": "Ato seguinte", "Lock patch": "Bloquear patch",
    "Activity log…": "Registo de atividade…", "Compare two acts…": "Comparar dois atos…",
    "Auto-schedule (fit changeovers)…": "Horário automático (encaixar mudanças)…",
    "Apply pinned channels to all acts": "Aplicar canais fixos a todos os atos",
    "Check patch for problems…": "Verificar problemas no patch…", "Full screen": "Ecrã inteiro",
    "Appearance…  (themes & text size)": "Aparência…  (temas e tamanho do texto)",
    "Switch light / dark theme": "Alternar tema claro / escuro", "Equipment list…": "Lista de material…",
    "Inventory and shortages…": "Inventário e faltas…", "RF list…": "Lista de RF…", "Line check…": "Line check…",
    "Add act from artist library…": "Adicionar ato da biblioteca de artistas…",
    "Save act to artist library": "Guardar ato na biblioteca de artistas",
    "Include stage plots in PDF / print": "Incluir stage plots no PDF / impressão",
    "Keyboard shortcuts": "Atalhos de teclado", "What's new / About…": "Novidades / Sobre…",
    "Open log folder": "Abrir pasta de registos", "Show / hide Inspector": "Mostrar / ocultar Inspetor",
    "Search / run a command…": "Procurar / executar comando…", "Language": "Idioma",
    # pages, areas, tabs
    "Schedule": "Horário", "Event": "Evento", "Overview": "Resumo", "Inputs": "Entradas", "Outputs": "Saídas",
    "Boxes": "Caixas", "Stage plot": "Stage plot", "Stage Plot": "Stage plot", "Changeover": "Mudança de palco",
    "Documents": "Documentos", "Festival": "Festival", "Patch": "Patch", "Deliver": "Entregar",
    "Stage Boxes": "Stage boxes", "Stage boxes": "Stage boxes", "Labels & Reports": "Etiquetas e relatórios",
    "Festival area": "Área Festival", "Patch area": "Área Patch", "Deliver area": "Área Entregar",
    # table headers
    "CH": "CH", "Channel name": "Nome do canal", "Box": "Caixa", "Socket": "Tomada", "Dir": "Dir",
    "Mic / DI": "Micro / DI", "Location": "Local", "Note": "Nota", "Group": "Grupo", "OUT": "SAÍDA",
    "Output name": "Nome da saída", "Type": "Tipo", "Gear": "Material", "Done": "Feito", "Action": "Ação",
    "Switch": "Comutar", "Was (previous act)": "Antes (ato anterior)", "Now (this act)": "Agora (este ato)",
    "Category": "Categoria", "Item": "Item", "Need": "Precisa", "Total": "Total", "Own": "Tem", "When": "Quando",
    "Ch": "Ch", "Name": "Nome", "System": "Sistema", "Frequency (MHz)": "Frequência (MHz)",
    "Group / channel": "Grupo / canal", "Batteries": "Pilhas", "Time": "Hora", "Stage": "Palco", "Status": "Estado",
    "Day": "Dia", "Contact": "Contacto",
    # buttons and labels
    "Close": "Fechar", "Cancel": "Cancelar", "Copy": "Copiar", "Delete": "Apagar", "Restore": "Repor",
    "Compare": "Comparar", "Refresh": "Atualizar", "Import": "Importar", "Clear": "Limpar", "Stop": "Parar",
    "Save CSV…": "Guardar CSV…", "Open folder": "Abrir pasta", "Add to festival": "Adicionar ao festival",
    "Auto-patch": "Patch automático", "Auto-patch…": "Patch automático…", "Auto-name…": "Nomear…",
    "Unpatched only": "Só sem patch", "Hide empty channels": "Ocultar canais vazios", "Start sharing": "Começar a partilhar",
    "Stop sharing": "Parar de partilhar", "Copy link": "Copiar ligação", "New codes": "Novos códigos",
    "Network": "Rede", "Port": "Porta", "Having trouble?": "Problemas?", "Connection help": "Ajuda de ligação",
    "Require an access code to join": "Pedir código de acesso para entrar",
    "Guests can edit (uncheck for view-only event)": "Convidados podem editar (desmarcar para só ver)",
    "Link for guests who can edit": "Ligação para quem pode editar", "Link for view-only guests": "Ligação só para ver",
    "Point a phone camera at the code": "Aponte a câmara do telemóvel ao código", "Not sharing.": "Sem partilha.",
    "Host  ·  this computer": "Anfitrião  ·  este computador", "＋ Add act": "＋ Ato", "＋ Day": "＋ Dia",
    "＋ Pin": "＋ Fixar", "Edit day": "Editar dia", "Auto-align next act": "Alinhar ato seguinte",
    "Only what changes": "Só o que muda", "Everything (incl. kept)": "Tudo (incl. mantidos)", "From": "De", "to": "para",
    "Same gear for both acts.": "Mesmo material nos dois atos.", "Equipment list": "Lista de material",
    "Inventory and shortages": "Inventário e faltas", "You own": "Tem", "RF list": "Lista de RF",
    "Artist library": "Biblioteca de artistas", "Search artists": "Procurar artistas", "Scope": "Âmbito",
    "Whole event": "Evento inteiro", "Line check": "Line check", "Rider import": "Importar rider",
    "Import artist rider": "Importar rider do artista", "Choose PDF…": "Escolher PDF…",
    "Read stage plot": "Ler stage plot", "Force OCR": "Forçar OCR", "Drop a rider PDF here, or": "Largue aqui um PDF, ou",
    "Use my current stage boxes": "Usar as minhas stage boxes", "Use the rider's own box patch": "Usar o patch do rider",
    "Show stage plot afterwards": "Mostrar o stage plot a seguir", "Patch by position": "Patch por posição",
    "Add as a new act": "Adicionar como ato novo", "Update existing act": "Atualizar o ato existente",
    "Show setup": "Configuração", "Appearance": "Aparência", "Theme": "Tema", "Text size": "Tamanho do texto",
    "Event details": "Detalhes do evento", "Snapshots": "Instantâneos", "Festival revisions": "Revisões do festival",
    "Save snapshot…": "Guardar instantâneo…", "Save revision…": "Guardar revisão…", "Compare with now": "Comparar com agora",
    "Activity log": "Registo de atividade", "Undo history": "Histórico de alterações", "Notifications": "Notificações",
    "Clear messages": "Limpar mensagens", "No messages yet": "Sem mensagens", "Compare two acts": "Comparar dois atos",
    "Patch check": "Verificação do patch", "Feeds": "Liga a", "Link": "Ligação", "First console port": "Primeira porta da mesa",
    "Straight to the desk": "Diretamente à mesa", "Connection (sub-box, digital link)…": "Ligação (sub-caixa, link digital)…",
    "Fill free sockets with unpatched named channels": "Preencher tomadas livres com canais sem patch",
    "Unpatch everything in this box": "Desligar tudo nesta caixa",
    "Set switchable sockets back to IN": "Repor tomadas comutáveis em IN", "Unpatch": "Desligar",
    "Replace with another channel…": "Trocar por outro canal…", "Patch channel…": "Ligar canal…",
    "Free spare": "Libertar reserva", "Not patched": "Sem patch", "free · click to patch": "livre · clique para ligar",
    "spare · reserved": "reserva", "Duplicate act": "Duplicar ato", "Delete act": "Apagar ato",
    "Edit act details…": "Editar detalhes do ato…", "Open this act's patch": "Abrir o patch deste ato",
    "Changeover from previous…": "Mudança desde o anterior…", "Match patch to previous act": "Alinhar patch com o ato anterior",
    "Move to day": "Mover para o dia", "Act name": "Nome do ato", "Band / act name": "Nome da banda / ato",
    "Stages:": "Palcos:", "Changeover estimate:": "Estimativa de mudança:",
    "Technical notes (internal only)": "Notas técnicas (só internas)", "Notes (shown to clients)": "Notas (para o cliente)",
    "Load image…": "Carregar imagem…", "Logo (on client documents):": "Logótipo (nos documentos do cliente):",
    "Arrange by": "Organizar por", "Show monitors": "Mostrar monitores", "Reset positions": "Repor posições",
    "Save image…": "Guardar imagem…", "Search commands, pages, acts and channels…": "Procurar comandos, páginas, atos e canais…",
    "Type to filter…": "Escreva para filtrar…", "Filter…   (Ctrl+F)": "Filtrar…   (Ctrl+F)",
    "Tip: Ctrl+K finds any channel, act or command.": "Dica: Ctrl+K encontra qualquer canal, ato ou comando.",
    "Monitor desk on stage (channels next to it go straight in)": "Mesa de monitores em palco (canais próximos ligam direto)",
    "IEM transmitters at the monitor desk": "Emissores IEM na mesa de monitores",
    "Wireless mic receivers at the monitor desk": "Recetores de micros sem fios na mesa de monitores",
    "Place boxes automatically (keep this layout)": "Colocar caixas automaticamente (manter esta disposição)",
    "Forget box positions (auto-place again)": "Esquecer posições das caixas",
    "Re-patch everything by position…": "Refazer patch por posição…",
    "Patch unpatched channels (keep existing patch)": "Ligar canais sem patch (manter o existente)",
    "Search…   Ctrl+K": "Procurar…   Ctrl+K", "Share": "Partilhar", "Lock": "Bloquear",
    "Setup": "Config.", "Look": "Aspeto", "Keys": "Teclas", "CONNECTED": "LIGADOS", "RECENT": "RECENTES",
    "INPUTS": "ENTRADAS", "OUTPUTS": "SAÍDAS", "STAGE BOX LABELS": "ETIQUETAS DAS CAIXAS",
    "Stage box labels": "Etiquetas das caixas",
}

LANGS = {"en": ("English", {}), "pt": ("Português (Portugal)", PT)}
_current: dict = {}
_SRC = "_i18n_src"


def set_language(code: str) -> None:
    global _current
    _current = LANGS.get(code, LANGS["en"])[1]


def tr(text: str) -> str:
    """Translate one string (exact match, ignoring a leading glyph and surrounding spaces)."""
    if not _current or not text:
        return text
    if text in _current:
        return _current[text]
    core = text.strip()
    for i in range(min(3, len(core))):                     # "⌕  Search…   Ctrl+K", "○  Share"
        if not core[i].isalnum() and core[i + 1:].strip() in _current:
            return core[:i + 1] + "  " + _current[core[i + 1:].strip()]
    return text


def _swap(obj: QObject, get, put) -> None:
    src = obj.property(_SRC)
    if src is None or get() != tr(src):        # first time, or the app changed the text since
        src = get()
        obj.setProperty(_SRC, src)
    new = tr(src)
    if new != get():
        put(new)


def translate_tree(root: QWidget) -> None:
    if not _current:
        return
    _swap(root, root.windowTitle, root.setWindowTitle)
    for w in [root] + root.findChildren(QWidget):
        if isinstance(w, QLabel) and not w.text().startswith("<"):
            _swap(w, w.text, w.setText)
        elif isinstance(w, QAbstractButton):
            _swap(w, w.text, w.setText)
        elif isinstance(w, (QLineEdit, QPlainTextEdit)):
            _swap(w, w.placeholderText, w.setPlaceholderText)
        elif isinstance(w, QGroupBox):
            _swap(w, w.title, w.setTitle)
        elif isinstance(w, QMenu):
            _swap(w, w.title, w.setTitle)
        elif isinstance(w, QTabBar):
            for i in range(w.count()):
                w.setTabText(i, tr(w.tabText(i)))
        if isinstance(w, QTableWidget):
            for c in range(w.columnCount()):
                it = w.horizontalHeaderItem(c)
                if it:
                    it.setText(tr(it.text()))
        if isinstance(w, QComboBox):
            continue
        for a in QWidget.actions(w):             # some widgets have their own "actions" attribute
            _swap(a, a.text, a.setText)


class _Translator(QObject):
    """Translates every window when it is shown."""

    def eventFilter(self, obj, ev) -> bool:
        if ev.type() == QEvent.Type.Show and isinstance(obj, QWidget) and obj.isWindow():
            translate_tree(obj)
        return False


_filter: _Translator | None = None


def install(app: QApplication, code: str) -> None:
    global _filter
    set_language(code)
    if _current and _filter is None:
        _filter = _Translator(app)
        app.installEventFilter(_filter)
