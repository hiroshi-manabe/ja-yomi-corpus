"""Compare surfaces with explicitly identified publisher body regions without storing page text."""
import json
import re
from html.parser import HTMLParser

MIN_SIGNIFICANT = 12
NAROU = {'novel18', 'novel18-short', 'syosetu-other'}
VOID = frozenset('area base br col embed hr img input link meta param source track wbr'.split())
HIDDEN = {'head', 'script', 'style', 'title', 'template', 'noscript', 'svg', 'math'}
UI_TAGS = {'nav', 'footer', 'form', 'button', 'select', 'textarea', 'dialog', 'menu'}
UI_ROLES = {'navigation', 'button', 'menu', 'toolbar', 'contentinfo', 'alert', 'dialog', 'search'}
UI_MARKERS = {'breadcrumb', 'breadcrumbs', 'pagination', 'notice', 'site-notice', 'copyright'}
HEADINGS = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'header'}
TITLE_MARKERS = {'widget-episodeTitle', 'episode-title', 'novel_subtitle', 'p-novel__title', 'p-novel__subtitle'}
INVISIBLE_STYLE = re.compile(r'(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\s*(?:!important\s*)?(?:;|$)', re.I)
RUBY_ANNOTATIONS = {'rt', 'rp', 'rtc'}


def _marked(kind, tag, attrs, classes):
    ident = attrs.get('id')
    if kind == 'kakuyomu-episode':
        return 'widget-episodeBody' in classes
    if kind == 'hameln':
        return ident == 'honbun'
    if kind == 'alphapolis':
        return ident == 'novelBody'
    if kind == 'aozora':
        return 'main_text' in classes
    if kind == 'hoshizora-work':
        return (tag == 'section' and 'data-text' in attrs and
                re.fullmatch(r'chapter[0-9]+', ident or '') is not None)
    if kind in NAROU:
        # Modern Narou also uses p-novel__text for the author's preface and afterword.
        return ident == 'novel_honbun' or ('p-novel__text' in classes and not
                {'p-novel__text--preface', 'p-novel__text--afterword'}.intersection(classes))
    return False


def _chapter_json(raw):
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        return set()
    roots = data if isinstance(data, list) else [data]
    novels = set()
    for root in roots:
        if not isinstance(root, dict):
            continue
        nodes = [root]
        graph = root.get('@graph')
        if isinstance(graph, list):
            nodes.extend(graph)
        for node in nodes:
            if not isinstance(node, dict):
                continue
            types = node.get('@type')
            types = types if isinstance(types, list) else [types]
            chapter = any(isinstance(t, str) and re.fullmatch(r'(?:https?://schema\.org/)?(?:Chapter|Novel)', t)
                          for t in types)
            value = node.get('articleBody')
            if chapter and isinstance(value, str) and value.strip() and not re.search(r'</?[A-Za-z][^>]*>', value):
                novels.add(''.join(value.split()))
    return novels


class _BodyHTML(HTMLParser):
    def __init__(self, kind):
        super().__init__(convert_charrefs=True)
        self.kind = kind
        self.stack = []
        self.runs = []
        self.current = None
        self.json_bodies = set()
        self.json_chunks = []
        self.has_body = False

    def _region(self):
        return self.stack[-1][1] if self.stack else 'unmarked'

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        classes = set((attrs.get('class') or '').split())
        markers = classes | {attrs.get('id')}
        parent = self._region()
        region = parent
        if (tag == 'script' and (attrs.get('type') or '').split(';')[0].strip().lower() == 'application/ld+json'
                and parent in {'unmarked', 'head', 'body'}):
            region = 'json'
            self.json_chunks = []
        elif parent in {'hidden', 'ruby', 'head', 'json'}:
            region = parent
        elif tag in RUBY_ANNOTATIONS:
            region = 'ruby'
        elif tag == 'head':
            region = 'head'
        elif (tag in HIDDEN or 'hidden' in attrs or (attrs.get('aria-hidden') or '').lower() == 'true'
              or INVISIBLE_STYLE.search(attrs.get('style') or '')):
            region = 'hidden'
        elif tag in UI_TAGS or attrs.get('role') in UI_ROLES or UI_MARKERS.intersection(markers):
            region = 'known_ui'
        elif parent in {'known_ui', 'heading'}:
            region = parent
        elif tag in HEADINGS or TITLE_MARKERS.intersection(markers):
            region = 'heading'
        elif _marked(self.kind, tag, attrs, classes):
            region = 'body'
        if region != parent and region != 'ruby':
            self.current = None
        if tag not in VOID:
            self.stack.append((tag, region))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                region = self._region()
                closing = self.stack[index:]
                del self.stack[index:]
                if any(t == 'script' and r == 'json' for t, r in closing):
                    self.json_bodies.update(_chapter_json(''.join(self.json_chunks)))
                    self.json_chunks = []
                if region != self._region() and region != 'ruby':
                    self.current = None
                break

    def handle_data(self, data):
        region = self._region()
        if region == 'json':
            self.json_chunks.append(data)
        if region not in {'body', 'unmarked', 'known_ui', 'heading'}:
            return
        raw = ''.join(data.split())
        if not raw:
            return
        if region == 'body':
            self.has_body = True
        if self.current is None or self.current[0] != region:
            self.current = (region, [])
            self.runs.append(self.current)
        self.current[1].append(raw)


LAYOUT_WORD = re.compile(r"[A-Z]+(?=[A-Z][a-z]|[^A-Za-z]|$)|[A-Z]?[a-z]+")
BLOCKS = {"article", "aside", "br", "div", "footer", "h1", "h2", "h3", "hr", "li", "nav", "p", "section"}
NOTES = {"afterword", "annotation", "author", "description", "foreword", "intro", "introduction",
         "note", "notes", "preface", "review", "reviews", "summary", "synopsis", "notice"}
VIEWER_CHAIN = (("viewer",), ("main",), ("main", "body"), ("body",), ("content",))


class _VerifiedLayout(_BodyHTML):
    """Visible single-line evidence inside one complete Éverystar reader structure."""
    def __init__(self, kind):
        super().__init__(kind)
        self.names = []

    def handle_starttag(self, tag, attributes):
        if tag in BLOCKS:
            self.current = None
        parent = self._region()
        super().handle_starttag(tag, attributes)
        if tag in VOID:
            return
        attrs = dict(attributes)
        classes = (attrs.get("class") or "").split()
        # Require an entire class token for each selector, preserving the observed
        # visual structure. A similarly named class with extra words is insufficient.
        named = {tuple(w.lower() for w in LAYOUT_WORD.findall(c)) for c in classes
                 if re.fullmatch(r"[A-Za-z_-]+", c)} if tag == "div" else set()
        self.names.append(named)
        previous = self._region()
        if previous in {"hidden", "head", "json", "ruby", "heading", "known_ui"}:
            return
        words = {w.lower() for c in [*classes, attrs.get("id") or ""] for w in LAYOUT_WORD.findall(c)}
        under = self.names[-len(VIEWER_CHAIN):]
        region = previous
        if parent in {"comment", "nonstory"}:
            region = parent
        elif words & {"comment", "comments"}:
            region = "comment"
        elif tag == "aside" or words & NOTES:
            region = "nonstory"
        elif self.kind == "estar" and len(under) == len(VIEWER_CHAIN) and all(
                marker in present for marker, present in zip(VIEWER_CHAIN, under)):
            region = "body"
        elif previous == "body" and parent != "body":
            region = "unmarked"
        if region != previous:
            self.current = None
            self.stack[-1] = (tag, region)

    def handle_endtag(self, tag):
        super().handle_endtag(tag)
        del self.names[len(self.stack):]
        if tag in BLOCKS:
            self.current = None

    def handle_data(self, data):
        region = self._region()
        if region not in {"comment", "nonstory"}:
            return super().handle_data(data)
        text = "".join(data.split())
        if text:
            if self.current is None or self.current[0] != region:
                self.current = (region, [])
                self.runs.append(self.current)
            self.current[1].append(text)


def classify_with_regions(kind, html, surfaces, *, verified_layout=False):
    """Return body marker status, match statuses, and the positive evidence region for each input."""
    parser = _VerifiedLayout(kind) if verified_layout else _BodyHTML(kind)
    parser.feed(html)
    parser.close()
    texts = {'body': [], 'known_ui': [], 'unmarked': []}
    if verified_layout:
        texts.update(comment=[], nonstory=[])
    for region, chunks in parser.runs:
        texts['unmarked' if region == 'heading' else region].append(''.join(chunks))
    if not verified_layout and not parser.has_body and len(parser.json_bodies) == 1:
        texts['body'].extend(parser.json_bodies)
    status = 'marked' if texts['body'] else 'no_marked_body'
    matches, regions = [], []
    for surface in surfaces:
        needle = ''.join(surface.split())
        if sum(c.isalnum() for c in needle) < MIN_SIGNIFICANT:
            matches.append('short')
            regions.append('none')
            continue
        found = [name for name, runs in texts.items() if any(needle in run for run in runs)]
        if verified_layout and 'body' in found and (
                len(found) != 1 or sum(s.count(needle) for s in texts["body"]) != 1):
            matches.append("ambiguous")
            regions.append("none")
        elif 'body' in found:
            matches.append('body')
            regions.append('body')
        elif found:
            matches.append('outside_body')
            regions.append(found[0] if len(found) == 1 else 'unmarked')
        else:
            matches.append('absent')
            regions.append('none')
    return status, matches, regions


def classify(kind, html, surfaces):
    """Outside-body matches on unmarked pages locate only visible text, unless a UI region is verified."""
    status, matches, _ = classify_with_regions(kind, html, surfaces)
    return status, matches
