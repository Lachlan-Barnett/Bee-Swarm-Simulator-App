import re
from collections import Counter, namedtuple
from difflib import SequenceMatcher, get_close_matches

import quest_panel

from bee_ocr import read_lines

ZOOM = 2
FIELDS = {
    "Sunflower Field": "White", "Dandelion Field": "White", "Mushroom Field": "Red", "Blue Flower Field": "Blue",
    "Clover Field": "Mixed", "Spider Field": "White", "Strawberry Field": "Red", "Bamboo Field": "Blue",
    "Pineapple Patch": "White", "Stump Field": "Blue", "Cactus Field": "Mixed", "Pumpkin Patch": "White",
    "Pine Tree Forest": "Blue", "Rose Field": "Red", "Mountain Top Field": "Mixed", "Pepper Patch": "Red",
    "Coconut Field": "White",
}
FIELD_KEYS = {name.lower().replace(" field", "").replace(" patch", "").replace(" forest", ""): name for name in FIELDS}
# The reader sometimes drops "Tree"
FIELD_KEYS["pine forest"] = "Pine Tree Forest"
COLOUR_WORDS = {"blue": "Blue", "red": "Red", "white": "White"}
DONE = re.compile(r"\b(complete|completed|done|100\s*%)\b", re.IGNORECASE)
GOAL = re.compile(r"\b(collect|gather|defeat|kill|use|feed|craft|make|convert|earn|hatch|plant|pop|claim|"
                  r"discover|find|obtain|bring|spend|buy|donate|activate|summon|catch|smash)\b", re.IGNORECASE)
FIELD_CUTOFF = 0.8
EDGE_MARGIN = 6
PROGRESS = re.compile(r"\d[\d,.]*\s*/\s*\d[\d,.]*")
SAME_LINE_RATIO = 0.9
CLOSE_WORDS_RATIO = 0.75
# Pieces lined up between two photos average a pattern difference under this when they're the same pieces
OVERLAP_MEAN_DIFF = 5.5
# With no clean overlap, a line is only taken as already seen if it's among the log's last few (one photo's worth)
MERGE_LOOKBACK = 16
# Quest text starts well inside the log panel; lines starting further right are the game world behind it (1080-high)
PANEL_TEXT_MAX_X = 380
REFERENCE_SCREEN_HEIGHT = 1080
# A wrapped goal's next line sits closer below it than this many line heights, and isn't indented less than it
WRAP_GAP = 0.9
WRAP_INDENT_SLACK = 1.5

Goal = namedtuple("Goal", "text field colour")
Entry = namedtuple("Entry", "kind text done field colour")
MIN_TITLE_LETTERS = 4


def field_in(text):
    lowered = text.lower()
    for key, name in sorted(FIELD_KEYS.items(), key=lambda item: -len(item[0])):
        if key in lowered:
            return name
    words = re.sub(r"[^a-z ]", " ", lowered).split()
    for size in (3, 2, 1):
        for start in range(len(words) - size + 1):
            chunk = " ".join(words[start:start + size])
            match = get_close_matches(chunk, list(FIELD_KEYS), n=1, cutoff=FIELD_CUTOFF)
            if match:
                return FIELD_KEYS[match[0]]
    return None


def colour_in(text):
    lowered = text.lower()
    return next((colour for word, colour in COLOUR_WORDS.items() if f"{word} pollen" in lowered), None)


def read_goals(image, everything=False, whole_lines=False):
    """Unfinished goals that name a field or pollen colour; with everything=True, any goal line at all.

    whole_lines skips lines touching the top or bottom edge, which a scrolled photo may have cut in half."""
    goals = []
    for line in read_lines(image, ZOOM):
        if whole_lines and (line.box[1] < EDGE_MARGIN or line.box[3] > image.height - EDGE_MARGIN):
            continue
        text = " ".join(line.text.split())
        if not GOAL.search(text):
            continue
        if everything:
            goals.append(Goal(text, None, None))
            continue
        if DONE.search(text):
            continue
        field, colour = field_in(text), colour_in(text)
        if field or colour:
            goals.append(Goal(text, field, colour))
    return goals


def read_log(image, whole_lines=False):
    """Every quest title and goal in the picture, top to bottom."""
    return read_photo(image, from_game=whole_lines)[0]


def read_photo(image, from_game=True, patterns=None):
    """(entries, marks): the titles and goals in one picture, and (box, kind, text) for each piece found, for the
    debug picture. With a patterns list, each entry's text pattern is added to it, for stitching photos together. The log is read by its colours (see quest_panel); if none of its pieces show, every line of text is
    read and sorted by its words instead."""
    pieces = quest_panel.find_pieces(image, whole_screen=from_game)
    if not pieces:
        marked = classify(image, whole_lines=from_game, panel_only=from_game)
        entries = entries_from(marked)
        if not any(e.kind == "goal" for e in entries):
            # No goals means no quest log in the picture, just the game's other text
            entries = []
        return entries, [(line.box, kind, text) for line, text, kind in marked]
    entries, marks = [], []
    for piece in pieces:
        if from_game and not piece.whole:
            # Cut off by the edge of the log; the next photo shows it whole
            marks.append((piece.box, "cut", "cut off"))
            continue
        if not from_game and not (piece.whole or piece.at_edge):
            # In a pasted screenshot, something green out in the game rather than in the log
            continue
        quest_panel.read_piece(image, piece)
        text = proper_field_names(piece.text)
        if not text:
            marks.append((piece.box, piece.kind, "nothing read"))
            continue
        kind = piece.kind
        if kind == "other":
            # Colours this hasn't seen: told apart by its words, the way a plain screenshot is
            kind = "goal" if GOAL.search(text) else "title"
        if kind == "title":
            entries.append(Entry("title", text, False, None, None))
        else:
            entries.append(Entry("goal", text, piece.done or bool(DONE.search(text)), field_in(text), colour_in(text)))
        marks.append((piece.box, "done" if piece.done else piece.kind, text))
        if patterns is not None:
            patterns.append(quest_panel.text_pattern(image, piece.box))
    return entries, marks


def proper_field_names(text):
    """Field names as the game spells them ("stump Field" is read for "Stump Field")."""
    for name in FIELDS:
        text = re.sub(re.escape(name), name, text, flags=re.IGNORECASE)
    return text


def classify(image, whole_lines=False, panel_only=False):
    """Each line the text reader found, with what it was taken as: goal, title, wrap (the rest of the goal above it),
    or skipped as edge (cut off by the photo's edge), numbers (progress counts) or outside (with panel_only, right of
    where the quest panel's text can start).

    A goal is a line with a goal word (collect, defeat ...); any other line with enough letters is taken as the title
    of the quest whose goals follow it, unless it sits right under a goal, which means the goal wrapped onto it."""
    panel_right = PANEL_TEXT_MAX_X * image.height / REFERENCE_SCREEN_HEIGHT
    marked, last_goal = [], None
    for line in sorted(read_lines(image, ZOOM), key=lambda l: (round(l.box[1] / 4), l.box[0])):
        text = " ".join(line.text.split())
        if panel_only and line.box[0] > panel_right:
            marked.append((line, text, "outside"))
        elif whole_lines and (line.box[1] < EDGE_MARGIN or line.box[3] > image.height - EDGE_MARGIN):
            marked.append((line, text, "edge"))
            last_goal = None
        elif GOAL.search(text):
            marked.append((line, text, "goal"))
            last_goal = line
        elif sum(c.isalpha() for c in text) < MIN_TITLE_LETTERS:
            marked.append((line, text, "numbers"))
        elif last_goal is not None and wraps_onto(last_goal, line):
            marked.append((line, text, "wrap"))
            last_goal = line
        else:
            marked.append((line, text, "title"))
            last_goal = None
    return marked


def wraps_onto(goal, line):
    height = max(goal.height, 1)
    gap = line.box[1] - goal.box[3]
    return gap < WRAP_GAP * height and line.box[0] >= goal.box[0] - WRAP_INDENT_SLACK * height


def entries_from(marked):
    entries = []
    for _, text, kind in marked:
        if kind == "wrap" and entries and entries[-1].kind == "goal":
            text = f"{entries.pop().text} {text}"
            kind = "goal"
        if kind == "goal":
            entries.append(Entry("goal", text, bool(DONE.search(text)), field_in(text), colour_in(text)))
        elif kind == "title":
            entries.append(Entry("title", text, False, None, None))
    return entries


def open_goals(entries):
    return [Goal(e.text, e.field, e.colour) for e in entries
            if e.kind == "goal" and not e.done and (e.field or e.colour)]


def key(entry):
    """What a line is matched on between photos: its words and small plain numbers (the 3 in "Collect 3 Oils").
    Big numbers and progress are left out; they're the parts the reader gets wrong most, and progress can tick up."""
    words = []
    for token in PROGRESS.sub("", DONE.sub("", entry.text.lower())).split():
        token = token.strip(".,!:;")
        if not token or re.search(r"[.,/]", token) or (any(c.isdigit() for c in token) and not token.isdigit()):
            continue
        words.append(token)
    return " ".join(words)


def same(a, b):
    """The same title or goal seen in two photos, allowing for a letter or two read differently."""
    return a.kind == b.kind and SequenceMatcher(None, key(a), key(b)).ratio() >= SAME_LINE_RATIO


def merge_photo(log, last_patterns, more, patterns):
    """Add the next photo's lines, matching the ones it shares with the photo before by their text patterns, so a goal
    read a little differently in each photo still counts as the same one. The better reading of each is kept. If no
    patterns line up, the lines are matched on their words instead."""
    def same_piece(old_entry, old_pattern, new_entry, new_pattern):
        difference = quest_panel.pattern_difference(old_pattern, new_pattern)
        if difference <= quest_panel.SAME_PATTERN_DIFF:
            return True
        return (old_entry.kind == new_entry.kind and difference <= quest_panel.CLOSE_PATTERN_DIFF
                and SequenceMatcher(None, key(old_entry), key(new_entry)).ratio() >= CLOSE_WORDS_RATIO)

    def lines_up(overlap):
        """The photo before's last pieces against this photo's first: each the same piece, or all of them close
        (a line the reader dropped in one photo can leave a piece's words and pattern both a little off)."""
        pairs = list(zip(log[-overlap:], last_patterns[-overlap:], more[:overlap], patterns[:overlap]))
        if all(same_piece(*pair) for pair in pairs):
            return True
        differences = [quest_panel.pattern_difference(pa, pb) for _, pa, _, pb in pairs]
        return (all(a.kind == b.kind for a, _, b, _ in pairs) and max(differences) <= quest_panel.CLOSE_PATTERN_DIFF
                and sum(differences) / len(differences) <= OVERLAP_MEAN_DIFF)

    for overlap in range(min(len(last_patterns), len(patterns)), 0, -1):
        if lines_up(overlap):
            start = len(log) - overlap
            cleaner = [b if quest_panel.garbled(b.text) < quest_panel.garbled(a.text) else a
                       for a, b in zip(log[start:], more[:overlap])]
            return log[:start] + cleaner + more[overlap:]
    return merge(log, more)


def merge(log, more):
    """Add the next photo's lines, skipping the ones it shares with the end of the log so far."""
    for overlap in range(min(len(log), len(more)), 0, -1):
        if all(same(a, b) for a, b in zip(log[-overlap:], more[:overlap])):
            start = len(log) - overlap
            cleaner = [b if quest_panel.garbled(b.text) < quest_panel.garbled(a.text) else a for a, b in zip(log[start:], more[:overlap])]
            return log[:start] + cleaner + more[overlap:]
    recent = log[-MERGE_LOOKBACK:]
    return log + [e for e in more if not any(same(e, old) for old in recent)]


def helped(goals, field):
    return sum(1 for g in goals if g.field == field or (g.field is None and g.colour == FIELDS[field]))


def best_fields(goals):
    scores = Counter()
    for goal in goals:
        if goal.field:
            scores[goal.field] += 2
            if goal.colour is None:
                continue
        if goal.colour:
            for name, colour in FIELDS.items():
                if colour == goal.colour:
                    scores[name] += 1
    return scores.most_common()
