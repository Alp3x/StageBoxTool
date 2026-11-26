"""Decides whether two channel names describe the same source."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

# Each group lists words that mean the same source; the first entry is the canonical form.
ALIAS_GROUPS = [
    ["kick", "bd", "bass drum", "bassdrum", "kick drum", "kickdrum", "kik", "bombo"],
    ["snare", "snr", "sn", "caixa", "tarola"],
    ["hihat", "hi hat", "high hat", "hh", "hat", "hats", "choques", "pratos de choque"],
    ["floortom", "floor tom", "ftom", "fl tom", "floor", "timbalao de chao", "surdo"],
    ["tom", "toms", "timbalao", "timbal"],
    ["overhead", "oh", "over head", "overheads", "ohs"],
    ["ride", "ride cymbal"],
    ["bass", "bass guitar", "bass gtr", "bass git", "bs", "bgtr", "baixo", "bx", "bajo"],
    ["gtr", "guitar", "git", "guit", "gt", "electric guitar", "e gtr", "eg", "guitarra", "guit elect", "guitarra eletrica"],
    ["acgtr", "acoustic guitar", "acoustic gtr", "acoustic git", "ac gtr", "acoustic", "acou", "ac", "gac", "guit acust", "guitarra acustica"],
    ["keys", "keyboard", "keyboards", "kbd", "kb", "piano", "synth", "synthesizer", "keybd", "key", "teclas", "teclado", "sintetizador", "synt"],
    ["bv", "bvox", "bvx", "bgv", "backing vocal", "backing vocals", "backing vox", "back vocal", "back vocals",
     "backing", "harmony", "harmonies", "coro", "coros"],
    ["playback", "pb", "backing track", "backing tracks", "track", "tracks", "stems", "laptop", "bkt", "backtrack", "backtracks"],
    ["vox", "vocal", "vocals", "voc", "vx", "singer", "vocalist", "lead vocal", "lead vocals", "voz", "vozes"],
    ["click", "metronome", "clk", "metronomo"],
    ["talkback", "talk back", "tb"],
    ["di", "d i", "direct", "direct box"],
    ["bottom", "bot", "bttm"],
    ["sax", "saxophone"], ["trumpet", "trpt", "tpt"], ["trombone", "tbn"], ["violin", "vln"],
    ["perc", "percussion", "congas", "conga"],
    ["wedge", "monitor", "mon", "foldback"],
    ["iem", "in ear", "inear", "in ears", "ear"],
    ["fx", "effects"],
    ["l", "left", "esq", "esquerda"], ["r", "right", "dir", "direita"],
]


SIM_STOP = {"mic", "microphone", "channel", "ch", "input", "the", "a", "and", "feed", "line"}


SIM_VARIANTS = {"in", "out", "top", "bottom", "di", "amp", "lead", "low", "high", "mid", "inside", "outside"}


SIM_SIDES = {"l", "r"}


class Similarity:
    """Decides whether two channel names describe the same source ("Kick" ≈ "BD" ≈ "Bass Drum",
    "Gtr L" ≈ "Guitar Left"), tolerating typos. Extra equivalent words can be supplied as text,
    one comma-separated group per line."""

    def __init__(self, alias_text: str = "") -> None:
        self.key = alias_text
        self._tok: dict = {}
        self._score: dict = {}
        groups = [list(g) for g in ALIAS_GROUPS]
        for line in (alias_text or "").splitlines():
            items = [x.strip() for x in line.split(",") if x.strip()]
            if len(items) >= 2:
                groups.append(items)
        words: dict = {}
        phrases: dict = {}
        n_builtin = len(ALIAS_GROUPS)
        for gi, g in enumerate(groups):
            canon = self._basic(g[0]).replace(" ", "")
            if gi >= n_builtin:
                # a user line that shares a word with an existing group joins it instead of replacing it
                known = next((m for m in ((words if " " not in self._basic(x) else phrases).get(self._basic(x))
                                         for x in g) if m), None)
                canon = known or canon
            if not canon:
                continue
            for item in g:
                b = self._basic(item)
                if b:
                    (phrases if " " in b else words)[b] = canon
            words.setdefault(canon, canon)
        self._words = words
        self._phrases = sorted(phrases.items(), key=lambda kv: -len(kv[0]))

    @staticmethod
    def _basic(text: str) -> str:
        t = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(text))
        t = t.lower()
        t = re.sub(r"(?<=[a-z])(?=[0-9])|(?<=[0-9])(?=[a-z])", " ", t)
        return re.sub(r"[^a-z0-9]+", " ", t).strip()

    def tokens(self, name: str) -> tuple:
        got = self._tok.get(name)
        if got is not None:
            return got
        t = " " + self._basic(name) + " "
        for phrase, canon in self._phrases:
            t = re.sub(rf"(?<!\S){re.escape(phrase)}(?!\S)", canon, t)
        out = []
        for w in t.split():
            w = self._words.get(w, w)
            if w.isdigit():
                w = str(int(w))
            if w not in SIM_STOP:
                out.append(w)
        res = tuple(out)
        self._tok[name] = res
        return res

    @staticmethod
    def _teq(x: str, y: str) -> bool:
        return x == y or (min(len(x), len(y)) >= 4 and SequenceMatcher(None, x, y).ratio() >= 0.82)

    def score(self, a: str, b: str) -> float:
        """0..1: 1 = same source, ~0.9 = same source with extra detail ("Kick" / "Kick In"),
        0.5 = same instrument but different detail ("Kick In" / "Kick Out"), 0 = unrelated."""
        ta, tb = self.tokens(a), self.tokens(b)
        if not ta or not tb:
            return 0.0
        if ta == tb:
            return 1.0
        key = (ta, tb) if ta <= tb else (tb, ta)
        got = self._score.get(key)
        if got is not None:
            return got
        sa, sb = set(ta), set(tb)

        def cats(s: set) -> tuple:
            nums = {t for t in s if t.isdigit()}
            sides = s & SIM_SIDES
            var = s & SIM_VARIANTS
            return nums, sides, var, s - nums - sides - var

        ca, cb = cats(sa), cats(sb)
        left, inter = list(cb[3]), 0
        for t in ca[3]:
            for j, u in enumerate(left):
                if self._teq(t, u):
                    inter += 1
                    del left[j]
                    break
        union = len(ca[3]) + len(cb[3]) - inter
        base = inter / union if union else 0.0
        conflict, extra = False, False
        for x, y in zip(ca[:3], cb[:3]):
            if x and y and x != y:
                conflict = True
            elif bool(x) != bool(y):
                extra = True
        if base >= 0.999:
            score = 0.9 if extra else 1.0
        else:
            seq = SequenceMatcher(None, " ".join(ta), " ".join(tb)).ratio()
            score = max(base * 0.8, seq * 0.85)
        if conflict:
            score = min(score, 0.5)
        self._score[key] = score
        return score
