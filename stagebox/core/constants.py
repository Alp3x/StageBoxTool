"""Configuration defaults, limits, column definitions, presets and other fixed tables."""
from __future__ import annotations

DEFAULT_CFG = {"inputs": 52, "outputs": 24, "boxes": 7, "sockets": 12, "fixed": 8}


LIMITS = {"inputs": (1, 256), "outputs": (0, 256), "boxes": (1, 26), "sockets": (1, 64), "fixed": (0, 64)}


NO_BOX = "---"


OUTPUT_TYPES = ["---", "Aux", "Auto-Tune IN", "Record", "Other"]


BOX_COLORS = ["#83a598", "#b8bb26", "#fabd2f", "#fe8019", "#fb4934", "#d3869b", "#8ec07c",
              "#458588", "#d79921", "#b16286", "#689d6a", "#cc7a3d"]


NAME_HINTS_IN = ["Kick In", "Kick Out", "Snare Top", "Snare Bottom", "Hi-Hat", "Tom 1", "Tom 2",
                 "Floor Tom", "OH L", "OH R", "Bass DI", "Bass Mic", "Guitar L", "Guitar R",
                 "Keys L", "Keys R", "Piano L", "Piano R", "Lead Vox", "Backing Vox 1",
                 "Backing Vox 2", "Acoustic DI", "Playback L", "Playback R", "Click", "Talkback"]


NAME_HINTS_OUT = ["Wedge 1", "Wedge 2", "Wedge 3", "Wedge 4", "IEM 1", "IEM 2", "IEM 3",
                  "Side Fill L", "Side Fill R", "Drum Fill", "Record L", "Record R", "Auto-Tune"]


PRESETS = {
    "in": {
        "Drum kit (8)": [("Kick", "Drums"), ("Snare Top", "Drums"), ("Snare Bottom", "Drums"), ("Hi-Hat", "Drums"),
                         ("Tom 1", "Drums"), ("Floor Tom", "Drums"), ("OH L", "Drums"), ("OH R", "Drums")],
        "Drum kit (12)": [("Kick In", "Drums"), ("Kick Out", "Drums"), ("Snare Top", "Drums"), ("Snare Bottom", "Drums"),
                          ("Hi-Hat", "Drums"), ("Tom 1", "Drums"), ("Tom 2", "Drums"), ("Floor Tom", "Drums"),
                          ("OH L", "Drums"), ("OH R", "Drums"), ("Ride", "Drums"), ("Room", "Drums")],
        "Rock band (8)": [("Bass DI", "Stage L"), ("Gtr L", "Stage L"), ("Gtr R", "Stage R"), ("Keys L", "Stage R"),
                          ("Keys R", "Stage R"), ("Lead Vox", "Center"), ("BV 1", "Center"), ("BV 2", "Center")],
        "Vocal group (6)": [(f"Vox {n}", "Center") for n in range(1, 7)],
        "Acoustic duo (4)": [("Acoustic DI", "Stage L"), ("Acoustic Mic", "Stage L"), ("Vox 1", "Center"), ("Vox 2", "Center")],
        "Playback & talkback (4)": [("Playback L", "FOH"), ("Playback R", "FOH"), ("Click", "FOH"), ("Talkback", "FOH")],
    },
    "out": {
        "Wedges (4)": [(f"Wedge {n}", "Stage", "Aux") for n in range(1, 5)],
        "In-ears (6)": [(f"IEM {n}", "Stage", "Aux") for n in range(1, 7)],
        "Side fills + drum fill (3)": [("Side Fill L", "Stage", "Aux"), ("Side Fill R", "Stage", "Aux"), ("Drum Fill", "Drums", "Aux")],
        "Record & mains (5)": [("Main L", "FOH", "Other"), ("Main R", "FOH", "Other"), ("Sub", "FOH", "Other"),
                               ("Record L", "FOH", "Record"), ("Record R", "FOH", "Record")],
    },
}


BUILTIN_TEMPLATES = {
    "Default · 52 in / 24 out / 7 boxes": dict(inputs=52, outputs=24, boxes=7, sockets=12, fixed=8),
    "Small club · 24 in / 12 out / 3 boxes": dict(inputs=24, outputs=12, boxes=3, sockets=12, fixed=8),
    "Theatre · 48 in / 24 out / 5 boxes": dict(inputs=48, outputs=24, boxes=5, sockets=12, fixed=8),
    "Festival stage · 64 in / 32 out / 8 boxes": dict(inputs=64, outputs=32, boxes=8, sockets=12, fixed=8),
}


MAX_SNAPSHOTS = 40


LOC_HINTS = ["Stage L", "Stage R", "Center", "Drums", "Riser", "Pit", "FOH", "Monitor World"]


IN_COLS = [("ch", "CH"), ("name", "Channel name"), ("box", "Box"), ("socket", "Socket"),
           ("dir", "Dir"), ("gear", "Mic / DI"), ("location", "Location"), ("note", "Note"), ("group", "Group")]


OUT_COLS = [("ch", "OUT"), ("name", "Output name"), ("type", "Type"), ("box", "Box"),
            ("socket", "Socket"), ("gear", "Gear"), ("location", "Location"), ("note", "Note")]


GEAR_HINTS = ["SM57", "SM58", "Beta 52", "Beta 91", "D112", "e604", "e904", "e906", "MD421", "KM184",
              "C414", "SM81", "Beta 98", "DI", "Active DI", "Radial DI", "Stereo DI", "XLR", "Condenser"]


# Monitor desk ("monitor world") on the side of the stage. Channels closer to it than to any stage box
# can go straight into its local inputs; FOH talkback goes into the FOH desk.
DEFAULT_DESK = {"on": True, "pos": [0.0, 0.5], "iem": True, "rf": True}


# Where boxes sit on stage until you drag them (x across, y back -> front, 0..1):
# back centre (drum riser), back corners, mid sides, downstage, then fill-ins.
BOX_SPOTS = [(0.5, 0.08), (0.18, 0.2), (0.82, 0.2), (0.08, 0.55), (0.92, 0.55), (0.32, 0.9), (0.68, 0.9),
             (0.5, 0.5), (0.3, 0.45), (0.7, 0.45), (0.5, 0.95), (0.05, 0.92), (0.95, 0.92)]


ACT_STATUSES = ["Planned", "Confirmed", "Tentative", "Cancelled"]


MAX_ACTS = 500


MAX_OPEN_MB = 50


STAGE_PALETTE = ["#83a598", "#fe8019", "#b8bb26", "#d3869b", "#8ec07c", "#fabd2f", "#458588", "#fb4934"]


EVENT_TEXT_FIELDS = [("name", "Event name"), ("client", "Client"), ("venue", "Venue"), ("address", "Address"),
                     ("producer", "Production manager"), ("contact", "Contact (phone / e-mail)"),
                     ("foh", "FOH engineer"), ("monitors", "Monitor engineer"), ("loadin", "Load-in / soundcheck"),
                     ("curfew", "Curfew"), ("prepared_by", "Prepared by"), ("revision", "Revision")]


ACTION_INFO = {"keep": ("KEEP", "green"), "change": ("CHANGE", "red"), "plug": ("PLUG IN", "accent"),
               "unplug": ("UNPLUG", "accent2"), "switch": ("SWITCH", "yellow")}


PLOT_MODES = ["Stage positions", "Location", "Instrument group"]


PLOT_GROUPS = ["Drums", "Percussion", "Bass", "Guitars", "Keys", "Vocals", "Brass/Wind", "Strings",
               "Playback", "Ambience", "Talkback", "Other"]


GROUP_NAMES = ["Drums", "Percussion", "Bass", "Guitars", "Keys", "Vocals", "Brass/Wind", "Strings",
               "Playback", "Ambience", "Talkback", "Other"]


CAT_ORDER = ["Microphones", "DI boxes", "Wireless", "Lines", "Provided by artist", "Power", "Stands",
             "In-ear mixes", "Wedges", "Side / drum fills", "Subs", "Line outputs", "Other outputs"]
