"""Cheap source-level shortlisting before local embedding of suspected paraphrases."""

import re
import unicodedata
from collections import defaultdict

JAPANESE_RUN = re.compile(r'[ぁ-んァ-ヺ一-龯々ー]+')
LEXICAL_CHAR = re.compile(r'[ァ-ヺ一-龯々]')


class SeedPrefilter:
    def __init__(self, seed_windows, width=6):
        from ahocorasick_rs import AhoCorasick, Implementation
        self.width = width
        witnessed = defaultdict(set)
        for row, windows in seed_windows.items():
            for i, text in enumerate(windows):
                for run in JAPANESE_RUN.findall(unicodedata.normalize('NFKC', text)):
                    for j in range(len(run)-width+1):
                        part = run[j:j+width]
                        if len(LEXICAL_CHAR.findall(part)) >= 2:
                            witnessed[part].add((row,i))
        # A snippet found in multiple seed passages cannot identify one particular witness.
        anchors = sorted(key for key, refs in witnessed.items() if len(refs) == 1)
        self.witness = [next(iter(witnessed[key])) for key in anchors]
        self.matcher = AhoCorasick(anchors, implementation=Implementation.ContiguousNFA) if anchors else None

    def evidence(self, text):
        if self.matcher is None:
            return {}
        masks = defaultdict(set)
        last = {}
        for index,start,_ in self.matcher.find_matches_as_indexes(unicodedata.normalize('NFKC',text),overlapping=True):
            source, window = self.witness[index]
            if window in masks[source] or start < last.get(source,-32)+20:
                continue
            masks[source].add(window)
            last[source] = start
        return {r:len(windows) for r,windows in masks.items()}
