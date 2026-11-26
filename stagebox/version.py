"""App name, version, changelog and file-format identifiers."""
from __future__ import annotations

APP_NAME = "Stage Box Manager"
APP_VERSION = "4.0.0"          # major.minor.patch — bump on every release, add a CHANGELOG entry


CHANGELOG = [
    ("4.0.0", "Cleaner app, console export, crew tools", [
        "New minimal look (Minimal Dark / Minimal Light) with colour only where it means something",
        "Export channel names and colours for X32 / M32, and a console channel list for any desk",
        "Phones: pick your own act, changeover checklist to tick off each cable, safer sign-in",
        "Changeover page shows the gear to swap and the shared checklist",
        "RF list with frequency clash check; inventory with shortages per day",
        "Artist library: save an act once and add it to any festival",
        "Sub-boxes and digital links (Dante, MADI, AES50…) with console port numbers",
        "Cable labels: printable sheet and P-touch / DYMO CSV",
        "Re-importing an artist's rider updates their act and lists what changed",
        "Portuguese (Portugal) interface: View › Language",
        "Fixed: pinned channels, show setup, pins and stage colours could not be undone; "
        "your own name synonyms could break built-in ones; sockets on boxes H–Z could not be pasted; "
        "show setup lost box positions; autosave errors were silent",
        "The code is now a package (stagebox/) with automated tests"]),
    ("3.2.0", "Themes", ["24 themes in 12 popular families, each with a dark and a light version: Gruvbox, Catppuccin, Nord, Solarized, Tokyo Night, One, Dracula, Rosé Pine, GitHub, Everforest, Kanagawa, Ayu",
                         "Appearance dialog shows each family as a Dark | Light row",
                         "Ctrl+Shift+T switches between light and dark of the current theme",
                         "Old theme names in saved settings map to the closest new theme"]),
    ("3.1.1", "Notifications and top bar fix", [
        "Problems and messages moved into a notification bell with a badge (red = errors, yellow = warnings)",
        "Click the bell for the problem list (click one to jump to the channel) and recent messages",
        "Page tabs moved to their own row with an Area › Page breadcrumb: the top bar no longer overlaps "
        "on smaller windows",
        "Fixed the Inspector's problem list showing the wrong text"]),
    ("3.1.0", "Navigation and versions", [
        "Back / Forward through pages and acts (Alt+← / Alt+→, the ‹ › buttons)",
        "Previous / next act (Ctrl+PgUp / Ctrl+PgDn, the ◀ ▶ buttons by the act switcher)",
        "Ctrl+Tab jumps back to the last page; Alt+1/2/3 open Festival / Patch / Deliver",
        "Ctrl+1 … 9 follow the order the tabs appear in",
        "App version numbers, this changelog (Help › What's new) and the version on documents and saved files"]),
    ("3.0.0", "New layout", [
        "Workspace rail (Festival · Patch · Deliver) with page tabs in the top bar",
        "Inspector panel: edit the selected channel, or see the act summary and next changeover",
        "Ctrl+K search for channels, acts, pages and commands",
        "Status pills for problems, live sharing and lock; single-line status bar"]),
    ("2.2.0", "Rider import: tables and positions", [
        "Bordered tables with merged cells, SUBBOX patch column, POS column, desk local inputs",
        "Monitor desk position read from the plot; stage left / right follow the performer's view",
        "Better act names, plot labels matched across abbreviations"]),
    ("2.1.0", "Patch by position", [
        "Channels patch to the nearest stage box; boxes placed automatically in channel order",
        "Monitor desk on the plot: IEMs, wireless and nearby line sources go straight into it",
        "⚠ far-patch notes, IN/OUT sockets switched when needed"]),
    ("2.0.0", "Riders and the stage", [
        "Artist rider import (PDF, OCR, stage plots) built into the app",
        "Draggable stage plot, equipment list, line check, Group column, plots in PDFs"]),
    ("1.4.0", "Festival tools", [
        "Stage plot, stage colours, gear column, spare sockets, pinned channels",
        "Auto-schedule, compare acts, logos, festival revisions, collapsible sidebar"]),
    ("1.3.0", "Festivals", [
        "Days, multiple acts, schedule, changeover analysis with name matching, client documents"]),
    ("1.2.0", "Sharing and looks", [
        "Phone hotspot / Wi-Fi live link with QR code, 7 themes and a custom theme editor",
        ".exe / .dmg / Linux builds"]),
    ("1.1.0", "Live and configurable", [
        "Configurable channel and box counts, Overview page, live multi-device editing"]),
    ("1.0.0", "Rebuild", [
        "PySide6 rebuild of the original Tkinter tool: modern UI, undo, quality-of-life features"]),
]


ORG_NAME = "StageBoxManager"


FILE_FORMAT = "stagebox-festival"


FILE_VERSION = 4
