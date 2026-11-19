"""Blind contextual review of a strictly ineligible-for-final-QA subset of the matched loss frame."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import random
import re
import socket
import unicodedata

import assemble_selection
import audit_final_selection as audit
import compare_precision_coverage as matched
import explain_matched_precision_losses as attribution
import line_wrap_validation_frame as previous
import precision_policy
import privacy_screen
import refine_selection
import selection_manifest as manifest
import source_snapshot as source

DOCS = Path(__file__).resolve().parents[1] / "docs"
SEED = 20261120041
SUPPLEMENTS = ("genre-supplements", "qualified-topic-supplements", "spelling-supplements",
               "expressive-ending-supplements", "rare-terminal-vowel-candidates")
SUPPLEMENT_DIGEST = "52cdd52f632da9fe1db5f70c2b1cf23e535e0c97a4dbbab8f2fc8259b7e5f733"
HISTORY_DIGEST = "dd65a39155e6bcfd72f89f193020ef424b696f6988a15af3ffd79ae895a25a6c"
ADDRESS = re.compile(r'(?:https?://|www\.|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|(?<![a-z0-9])(?:[a-z0-9-]+\.)+(?:com|jp|org|net|io|info|gov|edu|co|me|tv|biz)(?![a-z0-9]))', re.I)
CODES = {'u':'usable','s':'spam','b':'boundary','i':'interface','n':'non_sentence',
         'm':'malformed','e':'encoding','q':'uncertain','p':'privacy'}


def digest(value):
    return hashlib.sha256(manifest.canonical(value)).hexdigest()


@dataclass
class Case:
    arm: str
    entry: manifest.Entry
    tags: tuple
    passages: tuple
    site: str | None


def known_rows(state):
    base = state / "candidate-02/candidates"
    base_settings, _ = audit.policy(base)
    approvals = assemble_selection.load_supplements([DOCS / (name + ".json") for name in SUPPLEMENTS])
    if digest(approvals) != SUPPLEMENT_DIGEST:
        raise ValueError("Approved supplementary source set changed")
    approved = {item['row'] for item in approvals['entries']}
    reserved = audit.final_review_history(base, base_settings, {'pre_cap_line_wrap': True, 'pre_cap_locality': True},
                                         approvals['entries'])
    if digest(sorted(reserved)) != HISTORY_DIGEST or not approved <= reserved:
        raise ValueError("Final historical reservation changed")
    return reserved, approved, base_settings


def texts_for(record, entries, arm, settings, privacy, counts):
    text = record['text']
    tagged = []
    try:
        for entry in entries:
            surface = entry.recover(text)
            labels = tuple(k for k,p in attribution.PATTERNS.items() if p.search(surface))
            if labels:
                tagged.append((entry, labels))
    except ValueError:
        raise ValueError("Source surface verification failed") from None
    if not tagged:
        return []
    counts['marked_on_metadata_eligible_pages'] += len(tagged)
    parts, hidden = audit.evidence(record)
    if (hidden or privacy.privacy_hold(text) or privacy_screen.private_spans(text) or not audit.allowed_source(text, settings)
            or refine_selection.final_source_hold(text)):
        counts['withheld_by_whole_page_checks'] += len(tagged)
        return []
    positions = {(p.start, p.end): i for i, p in enumerate(parts)}
    cases = []
    for entry, labels in tagged:
        i = positions.get((entry.start, entry.end))
        if i is None or parts[i].text != entry.recover(text):
            raise ValueError("Could not uniquely align the original center")
        left = tuple(p.text for p in parts[max(i-2,0):i])
        right = tuple(p.text for p in parts[i+1:i+3])
        passages = (left, parts[i].text, right)
        window = (*left, parts[i].text, *right)
        if any(ADDRESS.search(piece) or any(unicodedata.category(c) == 'Cc' and c not in '\n\r\t' for c in piece)
               for piece in window):
            counts['withheld_by_display_check'] += 1
            continue
        cases.append(Case(arm, entry, labels, passages, matched.site_hash(record['url'])))
    return cases


def read_group(reader, group, by_row, arm, settings, privacy, counts):
    if reader.groups[group.number] != group:
        raise ValueError("Source group differs from the saved coordinates")
    found = []
    seen = 0
    for row, record in reader.rows(group.number, columns=('text','url')):
        if row != group.first_row + seen:
            raise ValueError("Noncontiguous source group")
        seen += 1
        entries = by_row.pop(row, None)
        if entries:
            found.extend(texts_for(record, entries, arm, settings, privacy, counts))
    if by_row or seen != group.rows:
        raise ValueError("A required source row did not replay")
    return found


def eligible_loss_rows(original, retained, reserved, approved):
    kept_rows = {e.row for e in retained}
    if not set(retained) <= set(original):
        raise ValueError("Precision stage is not a subset of the polished group")
    rows = defaultdict(list)
    for e in original:
        if e.row not in kept_rows and e.row not in approved and e.row not in reserved:
            rows[e.row].append(e)
    return rows


def prepare(state):
    old_path = state / "candidate-04-polished/candidates"
    new_path = state / "candidate-05-precision/candidates"
    old, q4 = audit.policy(old_path)
    new, q5 = audit.policy(new_path)
    study = json.loads(attribution.REFERENCE.read_bytes())
    if (digest(study) != attribution.REFERENCE_DIGEST or (q4,q5) != (study['before_policy'],study['after_policy'])
            or new['rules_sha256'] != precision_policy.rule_hashes()):
        raise ValueError("Pinned matched study changed")
    historical, approved, base = known_rows(state)
    catalog = source.shards()
    privacy = precision_policy.PrecisionPolicy(None)
    counts = {'loss':Counter(), 'control':Counter()}
    pool = {'loss':[], 'control':[]}
    def sealed(shard):
        return audit.frame_group(shard, base, final=True)[0]
    for n in study['shards']:
        shard = catalog[n]
        g = matched.group_number(shard, new)
        if g == sealed(shard) or n in (0, 1):
            counts['loss']['groups_omitted_before_opening'] += 1
            continue
        with (manifest.ShardManifest(old_path, shard, q4, readonly=True) as src,
              manifest.ShardManifest(new_path, shard, q5, readonly=True) as dst):
            a, original = audit.block(src, g)
            b, kept = audit.block(dst, g)
        if a != b:
            raise ValueError("Production stage geometry differs")
        rows = eligible_loss_rows(original, kept, historical, approved)
        if rows:
            with matched.ProjectedShardReader(shard) as reader:
                pool['loss'].extend(read_group(reader, a, rows, 'loss', old, privacy, counts['loss']))
    # Pre-existing 256-row validation reservations within nine predetermined groups.
    # No retained page outside the actual final historical union can enter the control arm.
    candidates = sorted(previous.geometry(), key=lambda x: digest([SEED, "control-group", x[0], x[1].number]))[:9]
    for n,g in candidates:
        shard = catalog[n]
        if g.number == sealed(shard):
            raise ValueError("Control group is reserved for the final rejection draw")
        allowed = previous.sampled_rows(n,g)
        if not allowed <= historical:
            raise ValueError("Proposed control frame is outside the actual final historical union")
        with manifest.ShardManifest(new_path, shard, q5, readonly=True) as dst:
            actual, entries = audit.block(dst,g.number)
        if actual != g:
            raise ValueError("Earlier source reservation geometry differs")
        by_row = defaultdict(list)
        for entry in entries:
            if entry.row in allowed and entry.row not in approved:
                by_row[entry.row].append(entry)
        with matched.ProjectedShardReader(shard) as reader:
            pool['control'].extend(read_group(reader,g,by_row,'control',old,privacy,counts['control']))
    if any(c.entry.row in historical or c.entry.row in approved for c in pool['loss']):
        raise ValueError("A reserved or approved source entered the loss pool")
    if any(c.entry.row not in historical or c.entry.row in approved for c in pool['control']):
        raise ValueError("A control lacks prior reservation")
    return draw(pool,counts)


def draw(pool, counts):
    selected = []
    info = {}
    for arm, limit, seed in (('loss',24,SEED), ('control',12,SEED+1)):
        ordered = sorted(pool[arm], key=lambda c:(c.entry.row,c.entry.start,c.entry.end))
        if len({c.entry for c in ordered}) != len(ordered):
            raise ValueError("Duplicate candidate occurrence")
        chosen = random.Random(seed).sample(ordered, min(len(ordered),limit))
        selected.extend(chosen)
        info[arm] = {**counts[arm], 'eligible_occurrences':len(ordered),'eligible_documents':len({c.entry.row for c in ordered}),
                     'eligible_coarse_sites':len({c.site for c in ordered if c.site}), 'drawn':len(chosen),
                     'drawn_documents':len({c.entry.row for c in chosen}), 'drawn_sites':len({c.site for c in chosen if c.site}),
                     'eligible_by_probe':dict(Counter(k for c in ordered for k in c.tags))}
    orders = []
    for seed in (SEED+2,SEED+3):
        order = list(range(len(selected)))
        random.Random(seed).shuffle(order)
        orders.append(order)
    if {c.entry.row for c in selected if c.arm=='loss'} & {c.entry.row for c in selected if c.arm=='control'}:
        raise ValueError("Review arms overlap by source page")
    return selected, orders, {'frame_sha256':attribution.REFERENCE_DIGEST, 'historical_rows_sha256':HISTORY_DIGEST,
        'approved_web_evidence_sha256':SUPPLEMENT_DIGEST, 'source_revision':source.REVISION,
        'sampling_seed':SEED, 'original_unique_loss_occurrences':67, 'arms':info,
        'ordered_blind_panel_sha256':[digest([selected[i].entry.sentence_id for i in order]) for order in orders]}


def results(items, orders, by_reviewer):
    ratings = [{i:v for i,v in zip(order, votes, strict=True)} for order,votes in zip(orders,by_reviewer,strict=True)]
    out = {}
    for arm in ('loss','control'):
        ids = [i for i,c in enumerate(items) if c.arm==arm]
        out[arm] = {
            'reader_verdict_counts':[dict(Counter(CODES[r[i]] for i in ids)) for r in ratings],
            'two_usable':sum(all(r[i]=='u' for r in ratings) for i in ids),
            'one_usable':sum(sum(r[i]=='u' for r in ratings)==1 for i in ids),
            'zero_usable':sum(all(r[i]!='u' for r in ratings) for i in ids),
            'same_verdict':sum(ratings[0][i]==ratings[1][i] for i in ids),
        }
    return out


def serve(path, items, order):
    votes = [None]*len(order)
    viewed = set()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
        server.bind(str(path))
        path.chmod(0o600)
        server.listen()
        try:
            while True:
                peer,_=server.accept()
                with peer,peer.makefile('rb') as inp:
                    try:
                        raw=inp.readline(4097)
                        if len(raw)>4096: raise ValueError
                        arg=json.loads(raw)
                        action=arg['action']
                        if action=='lock':
                            if any(v is None for v in votes):
                                response={'error':'rate every rank before locking'}
                            else:
                                peer.sendall(b'{"locked":true}\n')
                                return votes
                        else:
                            start=arg['start']-1
                            n=arg['count'] if action=='show' else len(arg['codes'])
                            if not (isinstance(start,int) and isinstance(n,int) and 1<=n<=8 and 0<=start<=len(order)-n):
                                raise ValueError
                            ranks=list(range(start,start+n))
                            if action=='show':
                                response=[{'rank':i+1,'before':items[order[i]].passages[0],
                                    'center':items[order[i]].passages[1],'after':items[order[i]].passages[2]} for i in ranks]
                                viewed.update(ranks)
                            elif action=='rate' and set(arg['codes'])<=set(CODES) and set(ranks)<=viewed and all(votes[i] is None for i in ranks):
                                for i,v in zip(ranks,arg['codes'],strict=True): votes[i]=v
                                response={'recorded':len(ranks)}
                            else: raise ValueError
                        peer.sendall(json.dumps(response,ensure_ascii=False).encode()+b'\n')
                    except (ValueError,KeyError,TypeError,BrokenPipeError,ConnectionResetError):
                        try: peer.sendall(b'{"error":"invalid request or already rated"}\n')
                        except OSError: pass
        finally:
            path.unlink(missing_ok=True)


def publish(path, data):
    manifest._publish(path,(json.dumps(data,sort_keys=True,indent=2)+'\n').encode())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    server=sub.add_parser('serve')
    server.add_argument('state',type=Path)
    server.add_argument('private',type=Path)
    server.add_argument('--eligibility',required=True,type=Path)
    server.add_argument('--output',required=True,type=Path)
    client=sub.add_parser('client')
    client.add_argument('socket',type=Path)
    client.add_argument('command',choices=('show','rate','lock'))
    client.add_argument('start',type=int,nargs='?')
    client.add_argument('value',nargs='?')
    args=parser.parse_args()
    if args.action=='client':
        request={'action':args.command}
        if args.command!='lock':
            request['start']=args.start
            if args.command=='show': request['count']=int(args.value)
            else: request['codes']=args.value
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as sock:
            sock.connect(str(args.socket))
            sock.sendall(json.dumps(request).encode()+b'\n')
            with sock.makefile('r',encoding='utf8') as stream:
                print(stream.readline().strip())
        return
    if args.private.stat().st_mode & 0o077 or any((args.private/f'reader{i}.sock').exists() for i in (1,2)):
        raise ValueError("Use a private directory with no existing review sockets")
    cases, orders, metadata=prepare(args.state)
    metadata['sampler_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    publish(args.eligibility,metadata)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(serve,args.private/f'reader{i}.sock',cases,order) for i,order in enumerate(orders,1)]
        votes=[f.result() for f in futures]
    publish(args.output,{'frame':metadata,'ratings':results(cases,orders,votes)})


if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,RuntimeError,OSError) as error:
        # Source-recovery libraries can include the location of a withheld item in an exception.
        raise SystemExit(f"Matched review failed ({type(error).__name__})") from None
