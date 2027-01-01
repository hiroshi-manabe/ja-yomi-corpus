import assert from "node:assert/strict";
import {test} from "node:test";
import {registrationStillUsed, registeredHeadwords, registrationKey, candidateKey, insideNamePart, nameDisplay, selectCandidateReading, allocateCandidateSplit, candidateSplitState, dictionaryVotes, editReplayBase, firstMissingRuby, freezeDictionaryVotes,
  dictionaryMismatch, isDictionaryCandidateUnit, learnedBoundaryGroup, linkedLayoutAtCuts, numberedGroups, prepareSubmission, readingAdditionMatches, readingSplits, readingSplitEdit, splitOffsets,
  reconcileSubmissions, rejoinRepeated, repeatedChanges, repeatedDefaults, repeatedGroup, repeatedReadingCandidates, repeatedReviewOffsets, repeatedUnits, toggleRepeatedReview,
  pendingReturn, replaySession, returnedReviewState, returnedSession, reviewMarkOperation, votingDocuments} from "../review-app/review-sessions.js";
import {allowsNoReading, alwaysHighlightReading, indexedSearch, parseUnits, printUnits, rememberRangeReadings, repartitionDetail, requiresReading, searchMatcher, validReading} from "../review-app/syntax.js";

test("historical kana use modern readings without changing source spelling or search", () => {
  for (const [surface, reading] of [["よゐこ", "ヨイコ"], ["ヰ", "イ"], ["ゑ", "エ"], ["ヱビス", "エビス"]]) {
    const [unit] = parseUnits(surface + "/" + surface);
    assert.deepEqual(unit, {surface, reading});
    assert.equal(validReading(unit), true);
    assert.equal(requiresReading(surface), false);
    assert.equal(reviewMarkOperation({...unit, target: false}), "mark_kana");
  }
  assert.equal(indexedSearch("よゐこ").matches("よゐこ"), true);
  assert.equal(indexedSearch("よいこ").matches("よゐこ"), false);
  assert.equal(indexedSearch("よゐこ/よいこ").matches([["よゐこ", "ヨイコ"]]), true);
  assert.equal(indexedSearch("よいこ/よいこ").matches([["よゐこ", "ヨイコ"]]), false);
});

test("counter ケ and ヶ permit こ without treating hiragana け as a counter", () => {
  for (const counter of ["ケ", "ヶ"]) {
    assert.ok(parseUnits("2 " + counter + "口/こぐち").every(validReading));
    assert.ok(parseUnits(counter + "/こ 口/ぐち").every(validReading));
    for (const reading of ["ガ", "カ", "ケ"]) {
      assert.ok(validReading({surface: counter + "口", reading: reading + "グチ"}));
    }
    assert.equal(validReading({surface: counter + "口", reading: "キグチ"}), false);
  }
  assert.equal(validReading({surface: "け口", reading: "コグチ"}), false);
});

test("detail cuts preserve modern readings for historical kana and mixed spans", () => {
  for (const [word, parts] of [["よゐこ/ヨイコ", "よ/ヨ ゐ/イ こ/コ"], ["ヱビス駅/エビスエキ", "ヱビス/エビス 駅/エキ"]]) {
    const original = parseUnits(word);
    const split = parseUnits(parts);
    assert.ok(original.every(validReading));
    const history = rememberRangeReadings(original);
    assert.deepEqual(repartitionDetail(split.map(u => u.surface), original, original, history, {}),
      {ambiguous: false, units: split});
    assert.deepEqual(repartitionDetail([original[0].surface], split, original, history, {}),
      {ambiguous: false, units: original});
  }
  assert.equal(validReading({surface: "ヱビス駅", reading: "イビスエキ"}), false);
});

test("at signs in kana words carry ruby, standalone signs remain symbols", () => {
  for (const sign of ["@", "＠"]) {
    const surface = sign + "コスメ";
    assert.equal(requiresReading(sign), false);
    assert.equal(requiresReading(surface), true);
    assert.equal(validReading({surface, reading:"アットコスメ"}), true);
    assert.equal(validReading({surface, reading:"コスメ"}), false);
  }
});

test("circle-only runs use symbol controls, mixed numerals retain optional readings", () => {
  for (const surface of ["〇〇", "○○", "○〇◯", "〇️◯"]) {
    assert.equal(requiresReading(surface), false);
    assert.equal(allowsNoReading(surface), false);
    assert.equal(reviewMarkOperation({surface, target: false, reading: null}), "mark_symbol");
  }
  for (const surface of ["二〇二六", "一○八"]) assert.equal(allowsNoReading(surface), true);
});

function unit(surface, reading, alternate, start = 0) {
  return {start, end: start + [...surface].length, surface, reading, target: true,
    choices: [reading, alternate].filter(Boolean).map(reading => ({reading}))};
}

function sentence(number, ...units) {
  return {number, text: units.map(unit => unit.surface).join(""), status: "draft", units};
}

test("Latin word readings may be shorter than their spelling", () => {
  for (const surface of ["MEN'S", "MEN’S", "ＭＥＮ’Ｓ"]) {
    assert.equal(validReading({surface, reading: "メンズ"}), true);
  }
  assert.equal(validReading({surface: "NEO", reading: "ネオ"}), true);
  assert.equal(validReading({surface: "NEO", reading: null}), false);
  assert.equal(validReading({surface: "NEOの店", reading: "ネオノミセ"}), true);
  assert.equal(validReading({surface: "NEOの店", reading: "ネオミセ"}), false);
  assert.equal(validReading({surface: "東西", reading: "ヒ"}), false);
});

test("readable symbols retain their original glyph and need a reading in review edits", () => {
  for (const surface of "㎜㎡℃℉№㈱㈲㈳㈶㈿㈻㈹㈾㊑㊒㊓㊖㍿㋿㍻㍼㍽㍾㎝㎞㎥㏄ℓ〼") {
    assert.equal(requiresReading(surface), true, surface);
    assert.equal(validReading({surface, reading: null}), false, surface);
  }
  const parts = parseUnits("㈱/かぶ ㈾/し ㍿/カブ ㋿/レイワ ㎥/リュウベイ ㏄/シーシー ℓ/リットル いただき〼/イタダキマス");
  assert.equal(parts.every(validReading), true);
  assert.deepEqual(parseUnits(printUnits(parts)), parts);
  assert.equal(validReading({surface: "いただき〼", reading: "イタダキ"}), false);
});

test("weekday symbols accept ruby but require it only in date context", () => {
  for (const surface of "㈪㈫㈬㈭㈮㈯㈰㊊㊋㊌㊍㊎㊏㊐") {
    assert.equal(requiresReading(surface), false, surface);
  }
  const parts = parseUnits("10 日/カ ㊍/モク");
  assert.equal(parts.every(validReading), true);
  const date = doc("r", sentence(10, {...unit("10", null), target: false}, unit("日", "カ", null, 2), unit("㊍", "モク", null, 3)));
  const op = {doc: 1, sentence: 10, op: "replace_units", units: parts};
  assert.equal(firstMissingRuby(date, [op]), undefined);
  op.units = parseUnits("10 日/カ ㊍");
  assert.deepEqual(firstMissingRuby(date, [op]), {sentence: 10, surface: "㊍"});
  assert.equal(firstMissingRuby(doc("r", sentence(10, ...parseUnits("DE/ディーイー ㊍ RU/アールユー"))), []), undefined);
});

test("only the confirmed scope of a returned review waits for import", () => {
  const receipt = {returned: [{doc: 1}, {doc: 2}, {doc: 3}, {doc: 4, child: "forwarded"}]};
  const session = {phase: "prepared", docs: [{number: 1}], payload: {
    return_of: "parent", submission: "resubmission", drop_returned: [2],
  }};
  const state = sessions => returnedReviewState("parent", receipt, sessions);
  assert.deepEqual(state([session]).reviewable.map(item => item.doc), [1, 2, 3]);
  const submitted = {...session, phase: "submitted"};
  assert.deepEqual(state([submitted]).waiting, [{session: submitted, documents: [1, 2]}]);
  assert.deepEqual(state([submitted]).reviewable.map(item => item.doc), [3]);
  assert.deepEqual(reconcileSubmissions([submitted], {resubmission: {status: "returned"}}), []);
  const rejected = reconcileSubmissions([submitted], {resubmission: {status: "rejected"}});
  assert.deepEqual(state(rejected).waiting, []);
  assert.deepEqual(state(rejected).reviewable.map(item => item.doc), [1, 2, 3]);
});

test("a returned detail approval reopens on the latest revision and stays linked after editing", () => {
  const approval = {op: "approve_details", doc: 2201};
  const original = {submission: "parent", operations: [approval, {op: "approve_details", doc: 2202}]};
  const item = {doc: 2201, revision: "current", replay: [0]};
  const row = {...sentence(31499, unit("6つ子", "ムツゴ")), detail: [{span: [0, 3]}]};
  const doc = {number: 2201, revision: "current", state: "detail", sentences: [row]};
  const session = returnedSession(original, item, doc);
  assert.equal(session.queue, "detail");
  assert.deepEqual(session.edits, []);
  assert.deepEqual(session.unapplied, []);
  const submit = ops => prepareSubmission(session, new Set([2201]), ops).payload;
  assert.deepEqual(submit([]).operations, [approval]);
  const comment = {op: "review_comment", doc: 2201, sentence: 31499, comment: "読みを確認"};
  const payload = submit([comment]);
  assert.equal(payload.return_of, original.submission);
  assert.deepEqual(payload.revisions, {2201: "current"});
  assert.deepEqual(payload.operations, [comment, approval]);
  const receipt = {returned: [item]};
  const index = {submission_receipts: {parent: receipt}};
  assert.ok(pendingReturn(session, index));
  receipt.returned = [{...item, child: "sent"}];
  assert.equal(pendingReturn(session, index), false);
  assert.equal(pendingReturn({docs: session.docs, payload}, index), false);
  assert.equal(pendingReturn(session, {}), false);
});

test("returned sessions restore only verified operations, including range edits and comments", () => {
  const range = {doc: 1, sentence: 4, op: "replace_range", span: [0, 1], units: [{surface: "日", reading: "ニチ"}]};
  const comment = {doc: 1, sentence: 5, op: "review_comment", comment: "再確認"};
  const conflict = {doc: 1, sentence: 6, op: "skip"};
  const original = {submission: "parent", operations: [{doc: 2, op: "skip"}, range, conflict, comment]};
  const item = {doc: 1, revision: "current", replay: [1, 3]};
  const doc = {number: 1, revision: "current", state: "detail", sentences: [4, 5, 6].map(n =>
    ({...sentence(n, unit("日", "ヒ")), detail: [{span: [0, 1]}]}))};
  const draft = returnedSession(original, item, doc);
  const edits = new Map(draft.edits);
  assert.deepEqual(edits.get("1:4:0:review-range").units, range.units);
  assert.equal(edits.get("1:5:review-comment").comment, comment.comment);
  assert.deepEqual(draft.unapplied, [conflict]);
  assert.equal(edits.size, 2);
  const changed = returnedSession(original, item, {...doc, revision: "changed"});
  assert.deepEqual(changed.edits, []);
  assert.deepEqual(changed.unapplied, [range, conflict, comment]);
  assert.throws(() => returnedSession(original, item, {...doc, state: "excluded"}));
});

test("a returned bulk edit uses ordinary boundary, reading and dictionary controls", () => {
  const parts = [unit("年", "ネン"), unit("生", "セイ", "ウマレ", 1)];
  const row = sentence(4, {...unit("年生", "ネンセイ"), split_suggestions: [{units: parts}]});
  const proposal = {lemma: "年生", reading: "ネンセイ", pos: "普通名詞"};
  row.dictionary = [{kind: "candidate", surface: "年生", reading: "ネンセイ", decision: {proposal}}];
  const split = {doc: 1, sentence: 4, op: "split_reading", span: [0, 2], choice: 0};
  const reading = {doc: 1, sentence: 4, op: "reading", span: [1, 2], prior: "セイ", reading: "ウマレ"};
  const original = {submission: "parent", operations: [split, reading, {doc: 1, op: "approve_bulk"}],
                    dictionary_review: {disabled: [], enabled: {}}};
  const item = {doc: 1, revision: "current", replay: [0, 1, 2]};
  const doc = {number: 1, revision: "current", state: "bulk", sentences: [row]};
  const session = returnedSession(original, item, doc);
  const edits = new Map(session.edits);
  assert.equal(edits.get("1:4:0:split").op, "split_reading");
  assert.equal(edits.get('1:4:1:{"split":0,"choice":0}').reading, "ウマレ");
  assert.equal(session.dictionaryDecisions['["年生","ネンセイ"]'].enabled, false);
  const {payload} = prepareSubmission(session, new Set([1]), session.edits.map(([, {layout, replayBase, ...op}]) => op));
  assert.deepEqual(payload.operations, original.operations);
});

test("a returned completed correction stays a free edit and excludes unrelated operations", () => {
  const change = {doc: 1, sentence: 7, op: "replace_units", units: [{surface: "方", reading: "カタ"}]};
  const override = {...change, sentence: 8, override_ranges: [[0, 1]]};
  const original = {submission: "parent", operations: [change, override, {doc: 2, op: "approve_bulk"}]};
  const item = {doc: 1, revision: "current", replay: [0, 1]};
  const doc = {number: 1, revision: "current", state: "completed",
    sentences: [7, 8].map(n => sentence(n, unit("方", "ホウ")))};
  const session = returnedSession(original, item, doc);
  assert.equal(session.mode, "completed");
  assert.deepEqual(session.unapplied, [override]);
  assert.deepEqual(session.edits.map(([k]) => k), ["1:7:line"]);
  assert.deepEqual(prepareSubmission(session, new Set([1]), [change]).payload.operations, [change]);
});

test("a provisional B starts joined and only its proposed cuts toggle independently", () => {
  const parts = [unit("一", "イッ"), unit("価", "カ"), unit("関数", "カンスウ")];
  const item = {...unit("一価関数", "イッカカンスウ"), provisional_b: true,
    split_suggestions: [{kind: "provisional_b", units: parts}]};
  const [option] = readingSplits(item, "bulk");
  assert.deepEqual(readingSplits(item, "completed"), []);
  assert.deepEqual(readingSplits(item, "detail"), []);
  assert.deepEqual(splitOffsets(option.parts), [1, 2]);
  const edit = (cut, active) => readingSplitEdit(option, cut, active, active.includes(cut) ? "/" : "=", "bulk");
  const split = {op: "split_reading", choice: 0};
  assert.deepEqual(edit(2, []), {...split, cuts: [2]});
  assert.deepEqual(edit(1, [2]), split);
  assert.deepEqual(edit(2, [1, 2]), {...split, cuts: [1]});
  assert.equal(edit(1, [1]), null);
  const row = {...sentence(1, item), dictionary: [{...item, kind: "candidate", span: [0, 4]}]};
  assert.equal(isDictionaryCandidateUnit(row, item), false);
  const group = repeatedGroup({number: 1, sentences: [row]}, {surface: item.surface, occurrences: [[1, 0, 4]]}, new Map());
  assert.deepEqual(group.members, []);
  const kana = {...unit("カナだけ", "カナダケ"), target: false, provisional_b: true,
    split_suggestions: [{kind: "provisional_b", units: [unit("カナ", "カナ"), unit("だけ", "ダケ")]}]};
  assert.deepEqual(readingSplitEdit(readingSplits(kana, "bulk")[0], 2, [], "=", "bulk"), split);
});

test("dictionary candidate cuts use an anchored suffix and leave ambiguous readings for review", () => {
  const candidate = unit("輝匠建業", "キショウケンギョウ");
  assert.deepEqual(allocateCandidateSplit(candidate, [2], candidate.reading, {建業: ["ケンギョウ"]}),
    [{surface: "輝匠", reading: "キショウ"}, {surface: "建業", reading: "ケンギョウ"}]);
  assert.equal(allocateCandidateSplit(candidate, [2], candidate.reading, {}), null);
  assert.equal(allocateCandidateSplit(candidate, [1, 3], candidate.reading, {}), null);
  assert.deepEqual(allocateCandidateSplit(candidate, [1, 2], candidate.reading,
    {輝: ["キ"], 匠: ["ショウ"], 建業: ["ケンギョウ"]}).map(part => part.reading), ["キ", "ショウ", "ケンギョウ"]);
});

test("indexed search preserves literal characters and requires exact adjacent units", () => {
  const row = sentence(7, unit("ε=┏( ρ_-)┛", "カオモジ"), unit("顔", "ガオ"));
  const tokens = row.units.map(({surface, reading}) => [surface, reading]);
  for (const [query, layer, expected] of [
    ["ρ", "text", true],
    ["┛顔", "text", true],
    ["p", "text", false],
    [String.raw`ε=┏(\ ρ_-)┛ 顔/がお`, "tokens", true],
    [String.raw`ε=┏(\ ρ_-)┛ 顔/かお`, "tokens", false],
    ["ρ 顔", "tokens", false],
  ]) {
    const search = indexedSearch(query);
    assert.equal(search.layer, layer);
    assert.equal(search.matches(layer === "text" ? row.text : tokens), expected);
    assert.equal(searchMatcher(query)(row), expected);
    assert.equal(searchMatcher(query)({...row, status: "excluded"}), false);
  }
});

test("numeric homophones switch independently, replay, and retain whole-span detailed review", () => {
  const row = sentence(7, unit("一杯", "イッパイ"), unit("一", "イッ", null, 2), unit("杯", "パイ", null, 3));
  row.learned_boundaries = [
    {contextual: true, span: [0, 2], alternatives: [[unit("一", "イッ"), unit("杯", "パイ", null, 1)]]},
    {contextual: true, span: [2, 4], alternatives: [[unit("一杯", "イッパイ", null, 2)]]},
  ];
  const current = {...doc("old", row), state: "bulk"};
  const edits = new Map();
  const at = i => learnedBoundaryGroup(current, row, row.learned_boundaries[i], edits);
  const set = changes => changes.forEach(([key, op]) => op ? edits.set(key, op) : edits.delete(key));
  for (let i = 0; i < 2; i++) {
    const {group, member} = at(i);
    assert.equal(group.contextual, true);
    set(repeatedChanges(current, group, member, group.layouts[1]));
    assert.equal(edits.size, i + 1);
  }
  assert.deepEqual([...edits.values()].map(op => op.units.map(p => p.surface)), [["一", "杯"], ["一杯"]]);
  set(toggleRepeatedReview(current, at(1).group, at(1).member));
  const draft = {...session(current, [...edits]), mode: "in-progress", queue: "bulk"};
  const fresh = {...current, revision: "new"};
  const replayed = replaySession(draft, {documents: [fresh]}, [fresh]);
  const {payload} = prepareSubmission(replayed, new Set([1]), replayed.edits.map(([, {replayBase, ...op}]) => op));
  assert.deepEqual(payload.operations, [
    {op: "replace_range", doc: 1, sentence: 7, span: [0, 2], learned_boundary: true,
      units: [{surface: "一", reading: "イッ"}, {surface: "杯", reading: "パイ"}]},
    {op: "mark_group", doc: 1, sentence: 7, span: [2, 4], learned_boundary: true},
    {op: "approve_bulk", doc: 1},
  ]);
  set(toggleRepeatedReview(current, at(1).group, at(1).member));
  assert.deepEqual(at(1).member.edit.units, [{surface: "一杯", reading: "イッパイ"}]);
});

test("a remembered split keeps the original joined layout available for submission", () => {
  const row = sentence(7, unit("私", "ワタシ"), unit("的", "テキ", null, 1));
  row.learned_boundaries = [{span: [0, 2], alternatives: [[unit("私的", "ワタシテキ")]]}];
  const doc = {number: 6, state: "bulk", sentences: [row]};
  const {group, member} = learnedBoundaryGroup(doc, row, row.learned_boundaries[0], new Map());
  assert.deepEqual(repeatedUnits(group, member).map(part => part.surface), ["私", "的"]);
  const [[key, op]] = repeatedChanges(doc, group, member, group.layouts[1]);
  assert.equal(key, "6:7:0:repeated");
  assert.deepEqual(op, {op: "replace_range", doc: 6, sentence: 7, span: [0, 2], learned_boundary: true,
    units: [{surface: "私的", reading: "ワタシテキ"}]});
});

function doc(revision, ...sentences) {
  return {number: 1, revision, state: "completed", sentences};
}

function session(old, edits, editors = []) {
  return {docs: [{number: old.number, revision: old.revision}], mode: "completed",
    edits: edits.map(([key, edit]) => [key, {...edit, replayBase: editReplayBase(old, edit)}]), editors};
}

test("a saved proposal enters the ballot only while its skip is undone", () => {
  const proposal = {lemma: "子張", reading: "シチョウ", pos: ["名詞", "固有名詞"]};
  const restorable = {...sentence(10, unit("子張", "シチョウ")), dictionary: [
    {kind: "candidate", surface: "子張", reading: "シチョウ", decision: {proposal}}
  ]};
  const docs = [{number: 1, state: "bulk", revision: "new", sentences: [
    {number: 10, status: "skip_source", text: "子張", restorable}
  ]}];
  const edits = new Map();
  const active = {mode: "in-progress", queue: "bulk", docs, dictionaryDecisions: {}};
  const submit = () => prepareSubmission(active, new Set([1]), [...edits.values()], new Set(),
    dictionaryVotes(votingDocuments(docs, edits))).payload;
  assert.equal(submit().dictionary_review, undefined);
  edits.set("1:10:scope", {doc: 1, sentence: 10, op: "unskip"});
  assert.deepEqual(Object.values(submit().dictionary_review.enabled), [proposal]);
  edits.clear();
  assert.equal(submit().dictionary_review, undefined);
  assert.equal(docs[0].sentences[0].status, "skip_source");
});

test("an automatic reading-addition proposal defaults on and can be turned off", () => {
  const proposal = {lemma: "施術", reading: "セジュツ", pos: ["名詞", "普通名詞", "サ変可能", "*", "*", "*"]};
  const row = {...sentence(10, unit("施術", "セジュツ", "シジュツ")), dictionary: [
    {kind: "candidate", surface: "施術", reading: "セジュツ", decision: {proposal}, reading_addition: {origin: "assigned"}}
  ]};
  const documents = [1, 2].map(number => ({...doc("now", row), number, state: "bulk"}));
  const votes = dictionaryVotes(documents);
  const [key, vote] = votes.entries().next().value;
  assert.deepEqual(vote.proposal, proposal);
  assert.equal(vote.enabled, true);
  const active = {mode: "in-progress", queue: "bulk", docs: documents};
  assert.deepEqual(prepareSubmission(active, new Set([1, 2]), [], new Set(), votes).payload.dictionary_review.enabled, {[key]: proposal});
  const optedOut = {...active, dictionaryOverrides: {[key]: false}};
  assert.deepEqual(prepareSubmission(optedOut, new Set([1, 2]), [], new Set(), votes).payload.dictionary_review.enabled, {});
});

test("changing a reading withdraws its reading-addition vote only for that occurrence", () => {
  const proposal = {lemma: "施術", reading: "セジュツ", pos: ["名詞", "普通名詞", "サ変可能", "*", "*", "*"]};
  const entry = {kind: "candidate", surface: proposal.lemma, reading: proposal.reading, span: [0, 2],
    decision: {proposal}, reading_addition: {origin: "assigned"}};
  const documents = [10, 20].map((number, i) => ({...doc("r1", {
    ...sentence(number, unit("施術", "セジュツ", "シジュツ")), dictionary: [entry],
  }), number: i + 1, state: "bulk"}));
  const key = JSON.stringify(["施術", "セジュツ"]);
  const initialVotes = dictionaryVotes(documents);
  const session = {mode: "in-progress", queue: "bulk", docs: documents,
    dictionaryDecisions: freezeDictionaryVotes(initialVotes, documents)};
  const select = new Set([1, 2]);
  const alt = {op: "reading", reading: "シジュツ"};
  const clear = {op: "clear"};
  const vote = (first, second) => dictionaryVotes(documents, (doc, _, entry) =>
    readingAdditionMatches(entry, doc.number === 1 ? first : second));
  assert.equal(vote(alt).get(key).documents.size, 1);
  assert.equal(vote(alt, clear).size, 0);
  assert.equal(prepareSubmission(session, select, [], new Set(), vote(alt, alt)).payload.dictionary_review, undefined);
  const restored = vote(undefined, alt);
  assert.deepEqual(prepareSubmission(session, select, [], new Set(), restored).payload.dictionary_review.enabled,
    {[key]: proposal});
  assert.deepEqual(prepareSubmission({...session, dictionaryOverrides: {[key]: false}}, select, [], new Set(),
    restored).payload.dictionary_review.enabled, {});
  assert.equal(readingAdditionMatches(entry, {op: "replace_units", units: [{surface: "施術", reading: "シジュツ"}]}), false);
});

test("required ruby blocks approval and allows supplying a reading, clearing it for review, or skipping", () => {
  const missing = {...unit("甲", null, "コウ"), review: ["missing_required_ruby"]};
  const optional = {...unit("w", null), choices: [{reading: null}], review: []};
  const current = doc("now", sentence(10, missing), sentence(20, optional));
  const approve = {doc: 1, op: "approve_bulk"};
  const base = {doc: 1, sentence: 10, span: [0, 1]};
  assert.deepEqual(firstMissingRuby(current, [approve]), {sentence: 10, surface: "甲"});
  for (const op of [{...base, op: "reading", reading: "コウ"}, {...base, op: "clear"},
    {...base, op: "skip"}, {...base, op: "replace_units", units: [{surface: "甲", reading: "コウ"}]}]) {
    assert.equal(firstMissingRuby(current, [op, approve]), undefined);
  }
  assert.ok(firstMissingRuby(current, [{...base, op: "replace_units", units: [{surface: "甲", reading: null}]}, approve]));
});

test("detail review restores the exact split after joining, even with no dictionary", () => {
  const original = parseUnits("露天/ロテン 風呂/ブロ");
  const one = repartitionDetail(["露天風呂"], original, original, undefined, {});
  assert.deepEqual(one, {ambiguous: false, units: parseUnits("露天風呂/ロテンブロ")});
  const split = ["露天", "風呂"];
  assert.deepEqual(repartitionDetail(split, one.units, original, undefined, {}), {ambiguous: false, units: original});
  const history = rememberRangeReadings(original);
  assert.deepEqual(repartitionDetail(split, parseUnits("露天風呂/ロテンフロ"), original, history, {}).units,
    parseUnits("露天/ロテン 風呂/フロ"));
  assert.equal(repartitionDetail(split, parseUnits("露天風呂/アイウエオ"), original, history, {}).ambiguous, true);
});

test("remembered detail edits beat the original and dictionary only when compatible with the current reading", () => {
  const original = parseUnits("一/イチ 行/コウ");
  const edited = parseUnits("一/イッ 行/コウ");
  const history = rememberRangeReadings(edited);
  const words = {一: ["イチ", "イ"], 行: ["チコウ", "ッコウ"]};
  assert.deepEqual(repartitionDetail(["一", "行"], parseUnits("一行/イッコウ"), original, history, words).units, edited);
  assert.deepEqual(repartitionDetail(["一", "行"], parseUnits("一行/イチコウ"), original, history, words).units, original);
  const changed = repartitionDetail(["一", "行"], parseUnits("一行/イチギョウ"), original, history, words);
  assert.deepEqual(changed.units, parseUnits("一/イチ 行/ギョウ"));
  const joined = parseUnits("露天風呂/ロテンブロ");
  assert.deepEqual(repartitionDetail(["露天", "風呂"], joined, joined, undefined, {露天: ["ロテン"]}).units,
    parseUnits("露天/ロテン 風呂/ブロ"));
});

test("a manually moved kana boundary takes priority even when the full reading stays identical", () => {
  const original = parseUnits("井/イ 上/ノウエ");
  const edited = parseUnits("井/イノ 上/ウエ");
  const merged = parseUnits("井上/イノウエ");
  const history = rememberRangeReadings(edited, rememberRangeReadings(original));
  const words = {井: ["イ"], 上: ["ノウエ"]};
  assert.deepEqual(repartitionDetail(["井", "上"], merged, original, history, words).units, edited);
});

test("detail reading offsets survive a different order of merges, draft serialization and a new grouping", () => {
  const original = parseUnits("東京都庁/トウキョウトチョウ");
  let units = parseUnits("東/トウ 京/キョウ 都/ト 庁/チョウ");
  let history;
  for (const layout of ["東 京都 庁", "東京都 庁", "東京都庁", "東京 都庁"]) {
    history = JSON.parse(JSON.stringify(rememberRangeReadings(units, history)));
    const next = repartitionDetail(layout.split(" "), units, original, history, {});
    assert.equal(next.ambiguous, false);
    units = next.units;
  }
  assert.deepEqual(units, parseUnits("東京/トウキョウ 都庁/トチョウ"));
});

test("repeated surfaces, supplementary characters and silent numbers retain their own positions on a failed split", () => {
  const original = parseUnits("𠮷/ヨシ 2 一/イチ 露天風呂/ロテンブロ 一/イツ");
  const history = rememberRangeReadings(original);
  const result = repartitionDetail(["𠮷", "2", "一", "露天", "風呂", "一"], original, original, history, {});
  assert.equal(result.ambiguous, true);
  assert.deepEqual(result.units, parseUnits("𠮷/ヨシ 2 一/イチ 露天 風呂 一/イツ"));
  assert.deepEqual(repartitionDetail(["𠮷", "2", "一", "露天風呂", "一"], original, original, history, {}).units, original);
});

test("detail history follows compatible revisions but stays out of issue operations", () => {
  const row = {...sentence(7, unit("露天風呂", "ロテンブロ")), detail: [{span: [0, 4]}]};
  const old = {...doc("old", row), state: "detail"};
  const history = rememberRangeReadings(parseUnits("露天/ロテン 風呂/ブロ"));
  const local = {historyOnly: true, history, replayBase: editReplayBase(old, {op: "replace_range", sentence: 7, span: [0, 4]})};
  const draft = {...session(old, [], [["1:7:0:review-range", local]]), mode: "in-progress", queue: "detail"};
  const fresh = {...old, revision: "fresh"};
  const replay = doc => replaySession(draft, {documents: [doc]}, [doc]);
  const kept = replay(fresh);
  assert.deepEqual(kept.editors, draft.editors);
  const {payload} = prepareSubmission(kept, new Set([1]), []);
  assert.deepEqual(payload.operations, [{op: "approve_details", doc: 1}]);
  assert.deepEqual(replay({...fresh, sentences: [{...row, units: [unit("露天風呂", "ロテンフロ")]}]}).editors, []);
});

test("detailed review submits explicit registrations without repeating bulk votes", () => {
  const scope = {mode: "in-progress", queue: "detail", docs: [{number: 1, revision: "r1"}]};
  const explicit = {op: "replace_range", doc: 1, sentence: 8884, span: [0, 2],
    units: [{surface: "水底", reading: "ミズソコ"}], register: [[0, 2]]};
  const votes = new Map([['["今にも","イマニモ"]', {enabled: true}]]);
  const {payload} = prepareSubmission(scope, new Set([1]), [explicit], new Set(), votes);
  assert.deepEqual(payload.operations, [explicit, {op: "approve_details", doc: 1}]);
  assert.equal(Object.hasOwn(payload, "dictionary_review"), false);
});

test("splitting unread kana and a numeral clears only that span's submission warning", () => {
  const mixed = {...unit("ポリ2", null), review: ["missing_required_ruby"], split_suggestions: [{
    kind: "missing_kana_number", units: [{surface: "ポリ", reading: "ポリ"}, {surface: "2", reading: null}],
  }]};
  const other = {...unit("甲", null), review: ["missing_required_ruby"], start: 3, end: 4};
  const split = {op: "split_reading", doc: 1, sentence: 10, span: [0, 3], choice: 0};
  assert.equal(firstMissingRuby(doc("r", sentence(10, mixed)), [])?.surface, "ポリ2");
  assert.equal(firstMissingRuby(doc("r", sentence(10, mixed)), [split]), undefined);
  assert.equal(firstMissingRuby(doc("r", sentence(10, mixed, other)), [split])?.surface, "甲");
});

test("a valid sibling survives while a changed reading and changed full line fail", () => {
  const old = doc("old", sentence(10, unit("甲", "コウ", "キノエ")), sentence(20, unit("乙", "オツ", "キノト")));
  const current = doc("new", old.sentences[0], sentence(20, unit("乙", "キノト", "オツ")));
  const saved = session(old, [
    ["1:10:0", {op: "reading", doc: 1, sentence: 10, span: [0, 1], prior: "コウ", reading: "キノエ"}],
    ["1:20:0", {op: "reading", doc: 1, sentence: 20, span: [0, 1], prior: "オツ", reading: "キノト"}],
    ["1:20:line", {op: "replace_units", doc: 1, sentence: 20, units: [{surface: "乙", reading: "オト"}]}],
  ]);
  const replayed = replaySession(saved, {documents: [current]}, [current]);
  assert.deepEqual(replayed.docs, [{number: 1, revision: "new"}]);
  assert.deepEqual(replayed.edits.map(([id]) => id), ["1:10:0"]);
  assert.deepEqual(replayed.replayWarning, {documents: [1], failed: 2});
});

test("legacy full-line drafts require their old annotation in the browser cache", () => {
  const old = doc("old", sentence(10, unit("甲", "コウ", "キノエ")));
  const current = {...old, revision: "new"};
  const saved = {docs: [{number: 1, revision: "old"}], mode: "completed", edits: [
    ["1:10:line", {op: "replace_units", doc: 1, sentence: 10, units: [{surface: "甲", reading: "キノエ"}]}],
  ]};
  assert.equal(replaySession(saved, {documents: [current]}, [current]).replayWarning.failed, 1);
  assert.equal(replaySession(saved, {documents: [current]}, [current], new Map([[1, old]])).edits.length, 1);
});

test("a dictionary merge preserves edits on unchanged units after reload", () => {
  const old = {...doc("old", sentence(10,
    unit("甲", "コウ", "カブト"), unit("乙", "オツ", "オト", 1), unit("丙", "ヘイ", "ヒノエ", 2))), state: "bulk"};
  const current = {...old, revision: "new", sentences: [sentence(10, unit("甲乙", "コウオツ"), old.sentences[0].units[2])]};
  const saved = {...session(old, [
    ["1:10:0", {op: "reading", doc: 1, sentence: 10, span: [0, 1], prior: "コウ", reading: "カブト"}],
    ["1:10:2", {op: "reading", doc: 1, sentence: 10, span: [2, 3], prior: "ヘイ", reading: "ヒノエ"}],
  ]), mode: "in-progress", queue: "bulk"};
  const replayed = replaySession(saved, {documents: [current]}, [current]);
  assert.deepEqual(replayed.edits.map(([key]) => key), ["1:10:2"]);
  assert.deepEqual(replayed.replayWarning, {documents: [1], failed: 1});
});

test("an exclusion only carries forward for the same source", () => {
  const old = doc("old", sentence(10, unit("甲", "コウ")));
  const sameSource = doc("new", sentence(10, unit("甲", "キノエ")));
  const changedSource = doc("new", sentence(10, unit("乙", "オツ")));
  const saved = session(old, [["1:0:scope", {op: "exclude", doc: 1}]]);
  assert.equal(replaySession(saved, {documents: [sameSource]}, [sameSource]).edits.length, 1);
  assert.equal(replaySession(saved, {documents: [changedSource]}, [changedSource]).replayWarning.failed, 1);
});

test("a kana mark replays against the same reading and boundaries", () => {
  const kana = {...unit("またして", "マタシテ"), target: false};
  assert.equal(reviewMarkOperation({...kana, surface: "ー", reading: "ー"}), "mark_kana");
  const mo = {...unit("も", "モ", undefined, 4), target: false};
  const old = {...doc("old", sentence(10, kana, mo)), state: "bulk"};
  const current = {...old, revision: "new"};
  const merged = {...current, sentences: [sentence(10, {...kana, surface: "またしても", end: 5, reading: "マタシテモ"})]};
  const key = "1:10:0:kana-review";
  const saved = {...session(old, [[key, {op: "mark_kana", doc: 1, sentence: 10, span: [0, 4], prior: "マタシテ"}]]),
    mode: "in-progress", queue: "bulk"};
  assert.equal(replaySession(saved, {documents: [current]}, [current]).edits.length, 1);
  assert.equal(replaySession(saved, {documents: [merged]}, [merged]).replayWarning.failed, 1);
});

test("a numeric mark replays alongside cleared ruby without giving the number a reading", () => {
  const number = {...unit("１００", null), target: false};
  const equal = unit("均", "キン", undefined, 3);
  const old = {...doc("old", sentence(10, number, equal)), state: "bulk"};
  const current = {...old, revision: "new"};
  const saved = {...session(old, [
    ["1:10:0:number-review", {op: "mark_number", doc: 1, sentence: 10, span: [0, 3], prior: null}],
    ["1:10:3", {op: "clear", doc: 1, sentence: 10, span: [3, 4], prior: "キン"}],
  ]), mode: "in-progress", queue: "bulk"};
  assert.equal(reviewMarkOperation(number), "mark_number");
  assert.equal(reviewMarkOperation({...number, surface: "1,000.5"}), "mark_number");
  assert.equal(reviewMarkOperation({...number, surface: "〇"}), null);
  assert.equal(reviewMarkOperation({...number, target: true}), null);
  const replayed = replaySession(saved, {documents: [current]}, [current]);
  assert.equal(replayed.edits.length, 2);
  const {payload} = prepareSubmission(replayed, new Set([1]), replayed.edits.map(([, edit]) => edit));
  assert.deepEqual(payload.operations.map(op => op.op), ["mark_number", "clear", "approve_bulk"]);
  assert.equal(payload.operations[0].prior, null);
});

test("an unannotated symbol can be marked alongside an adjacent clear in a completed document", () => {
  const plus = {...unit("＋", null), target: false};
  const alpha = unit("α", "アルファ", undefined, 1);
  const old = {...doc("old", sentence(10, plus, alpha)), state: "completed"};
  const current = {...old, revision: "new"};
  const saved = {...session(old, [
    ["1:10:0:symbol-review", {op: "mark_symbol", doc: 1, sentence: 10, span: [0, 1], prior: null}],
    ["1:10:1", {op: "clear", doc: 1, sentence: 10, span: [1, 2], prior: "アルファ"}],
  ]), mode: "completed"};
  assert.equal(reviewMarkOperation(plus), "mark_symbol");
  assert.equal(reviewMarkOperation({...plus, surface: "⁉️"}), "mark_symbol");
  for (const surface of [" ", "〇", "a+", "️"]) assert.equal(reviewMarkOperation({...plus, surface}), null);
  const replayed = replaySession(saved, {documents: [current]}, [current]);
  assert.equal(replayed.edits.length, 2);
  const {payload} = prepareSubmission(replayed, new Set([1]), replayed.edits.map(([, edit]) => edit));
  assert.deepEqual(payload.operations.map(edit => edit.op), ["mark_symbol", "clear"]);
});

test("an explicit no-reading choice stays separate from a cancelled reading", () => {
  const celebration = unit("七五三", "シチゴサン");
  celebration.choices.push({reading: null});
  const old = {...doc("old", sentence(10, celebration)), state: "bulk"};
  const current = {...old, revision: "new"};
  for (const op of ["reading", "clear"]) {
    const saved = {...session(old, [["1:10:0", {op, doc: 1, sentence: 10,
      span: [0, 3], prior: "シチゴサン", reading: null}]]), mode: "in-progress", queue: "bulk"};
    const replayed = replaySession(saved, {documents: [current]}, [current]);
    const {payload} = prepareSubmission(replayed, new Set([1]), replayed.edits.map(([, edit]) => edit));
    assert.equal(payload.operations[0].op, op);
    assert.equal(payload.operations[0].reading, null);
  }
});

test("a selected boundary and its dependent reading fail as a group", () => {
  const option = {units: [{surface: "年", reading: "ネン"}, {surface: "生", reading: "ウマレ"}]};
  const joined = {...unit("年生", "ネンウマレ"), split_suggestions: [option]};
  const old = doc("old", sentence(10, joined, unit("早", "ハヤ", undefined, 2)));
  const siblingChanged = doc("new", sentence(10, joined, unit("早", "ソウ", undefined, 2)));
  const current = doc("new", sentence(10, {...joined, choices: [{reading: "ネンウマレ"}, {reading: "ネンセイ"}]}));
  const saved = session(old, [
    ["1:10:0:split", {op: "split_reading", doc: 1, sentence: 10, span: [0, 2], choice: 0}],
    ["1:10:1:saved-layout", {op: "reading", doc: 1, sentence: 10, span: [1, 2], prior: "ウマレ",
                             reading: "セイ", layout: {split: 0, choice: 0}}],
  ]);
  assert.equal(replaySession(saved, {documents: [siblingChanged]}, [siblingChanged]).edits.length, 2);
  const replayed = replaySession(saved, {documents: [current]}, [current]);
  assert.deepEqual(replayed.edits, []);
  assert.equal(replayed.replayWarning.failed, 2);
});


test("tentative repeated names share a joined default, with independent opt-out", () => {
  const entry = {surface:"水戸泉", occurrences:[[10,0,3], [11,0,3]]};
  const rows = [sentence(10, unit("水戸泉","ミトイズミ")),
    sentence(11, unit("水戸","ミト"), unit("泉","イズミ",null,2))];
  for (const row of rows) Object.assign(row, {status:"boundary_review", tentative_boundary:{spans:[[0,3]]}});
  const current = {...doc("now", ...rows), state:"bulk", repeated_expressions:[entry]};
  const edits = new Map();
  const linked = numberedGroups(current, edits);
  const {group, member} = linked.get("11:0");
  assert.equal(linked.get("10:0").number, linked.get("11:0").number);
  assert.equal(repeatedUnits(group, member)[0].surface, "水戸泉");
  assert.deepEqual(repeatedDefaults(current, group).map(op => op.sentence), [11]);
  assert.equal(repeatedChanges(current, group, member, rows[1].units).length, 2);
  assert.equal(repeatedChanges(current, group, member, rows[1].units, true).length, 1);
  rows[1].tentative_boundary.joins = [{cut:2}];
  assert.equal(numberedGroups(current, edits).size, 0);
});

test("repeated edits use an observed layout and keep a detached occurrence independent", () => {
  const group = {surface: "露天風呂", occurrences: [[10, 0, 4], [11, 0, 4], [12, 0, 4]]};
  const joined = [unit("露天風呂", "ロテンブロ")];
  const split = [unit("露天", "ロテン"), unit("風呂", "ブロ", "フロ", 2)];
  const current = {...doc("now", sentence(10, ...joined), sentence(11, ...split), sentence(12, ...split)),
    state: "bulk", repeated_expressions: [group]};
  const edits = new Map();
  let review = repeatedGroup(current, group, edits);
  assert.deepEqual(repeatedDefaults(current, review).map(op => op.sentence), [11, 12]);
  assert.equal(repeatedUnits(review, review.members[2]).length, 1);
  for (const [key, op] of repeatedChanges(current, review, review.members[2], split, true)) edits.set(key, op);
  review = repeatedGroup(current, group, edits);
  const changed = repeatedChanges(current, review, review.members[0], [unit("露天風呂", "ロテンフロ")]);
  assert.deepEqual(changed.map(([, op]) => op.sentence), [10, 11]);
  assert.equal(changed[1][1].units[0].reading, "ロテンフロ");
  assert.equal(repeatedUnits(review, review.members[2])[1].reading, "ブロ");
  assert.equal(repeatedDefaults(current, review).some(op => op.sentence === 12), false);
});

test("linked detail marks follow the displayed units, including after detaching and reloading", () => {
  const entry = {surface: "かぼちゃの種オイル", occurrences: [[10, 1, 10], [11, 0, 9]]};
  const parts = start => [
    {...unit("かぼちゃ", "カボチャ", null, start), target: false},
    {...unit("の", "ノ", null, start + 4), target: false},
    unit("種", "タネ", "グサ", start + 5),
    {...unit("オイル", "オイル", null, start + 6), target: false},
  ];
  const current = {...doc("old", sentence(10, {...unit("🎃", null), target: false}, ...parts(1)),
    sentence(11, ...parts(0))), state: "bulk", repeated_expressions: [entry]};
  const edits = new Map();
  const group = () => repeatedGroup(current, entry, edits);
  const mark = (i, selected, individual = false) => {
    const g = group(), member = g.members[i];
    for (const [key, op] of repeatedChanges(current, g, member, repeatedUnits(g, member), individual, selected)) {
      edits.set(key, op);
    }
  };
  mark(0, new Set([5]));
  assert.deepEqual([...edits.values()].map(op => op.marks), [[[6, 7]], [[5, 6]]]);
  mark(1, undefined, true);
  assert.deepEqual(repeatedReviewOffsets(group().members[1]), new Set([5]));
  mark(0, new Set([0, 1, 2, 3, 4, 5]));
  const detached = group().members[1];
  assert.deepEqual(detached.edit.marks, [[5, 6]]);
  const joined = rejoinRepeated(current, group(), detached);
  assert.equal(joined.changed, true);
  edits.set(detached.key, joined.edit);
  const draft = {...session(current, [...edits]), mode: "in-progress", queue: "bulk"};
  const fresh = {...current, revision: "new"};
  const replayed = replaySession(draft, {documents: [fresh]}, [fresh]);
  const {payload} = prepareSubmission(replayed, new Set([1]), replayed.edits.map(([, op]) => op));
  const marks = payload.operations.filter(op => op.op === "mark_group");
  assert.deepEqual(marks.map(op => op.marks), [[[1, 5], [5, 6], [6, 7]], [[0, 4], [4, 5], [5, 6]]]);
  for (const op of marks) {
    assert.equal(op.individual, false);
    assert.deepEqual(op.units, parts(0).map(({surface, reading}) => ({surface, reading})));
  }
  const g = group(), member = g.members[0];
  assert.equal(repeatedChanges(current, g, member, [unit(entry.surface, "カボチャノタネオイル")]), null);
  const merged = repeatedChanges(current, g, member, [unit("かぼちゃの種", "カボチャノタネ"), parts(0)[3]]);
  assert.deepEqual(merged.map(([, op]) => op.marks), [[[1, 7]], [[0, 6]]]);
  mark(1, new Set());
  assert.ok([...edits.values()].every(op => op.op === "replace_range" && !op.marks));
});

test("a legacy linked V6 review sends each whole span and survives reload, detaching and rejoining", () => {
  const entry = {surface: "V6", occurrences: [[10, 0, 2], [11, 0, 2]]};
  const parts = [unit("V", "ブイ"), {...unit("6", null, null, 1), target: false}];
  const current = {...doc("old", sentence(10, ...parts), sentence(11, ...parts)), state: "bulk",
    repeated_expressions: [entry]};
  const edits = new Map();
  const group = () => repeatedGroup(current, entry, edits);
  const set = changes => changes.forEach(([key, op]) => op ? edits.set(key, op) : edits.delete(key));
  const toggle = i => set(toggleRepeatedReview(current, group(), group().members[i]));
  toggle(0);
  const draft = {...session(current, [...edits]), mode: "in-progress", queue: "bulk"};
  const fresh = {...current, revision: "new"};
  const replayed = replaySession(draft, {documents: [fresh]}, [fresh]);
  const {payload} = prepareSubmission(replayed, new Set([1]), replayed.edits.map(([, op]) => op));
  assert.deepEqual(payload.operations, [
    ...[10, 11].map(sentence => ({op: "mark_group", doc: 1, sentence, span: [0, 2], group: "V6", individual: false})),
    {op: "approve_bulk", doc: 1},
  ]);
  const lost = {...fresh, repeated_expressions: []};
  assert.equal(replaySession(draft, {documents: [lost]}, [lost]).replayWarning.failed, 2);
  assert.deepEqual(repeatedDefaults(current, group()), []);
  toggle(1);
  assert.equal(edits.size, 0);
  set(repeatedChanges(current, group(), group().members[1], parts, true));
  toggle(1);
  assert.deepEqual([...edits.values()].map(op => [op.op, op.sentence, op.individual]), [["mark_group", 11, true]]);
  toggle(0);
  toggle(1);
  const detached = group().members[1];
  const restored = rejoinRepeated(current, group(), detached);
  assert.equal(restored.changed, true);
  assert.equal(restored.edit.op, "mark_group");
  assert.equal(restored.edit.individual, false);
});

test("undoing group review restores edited readings and leaves independent candidate splits alone", () => {
  const entry = {surface: "白夜", occurrences: [[10, 0, 2], [11, 0, 2], [12, 0, 2]]};
  const original = unit("白夜", "ビャクヤ", "ハクヤ");
  const current = {...doc("old", ...[10, 11, 12].map(n => sentence(n, original))), state: "bulk"};
  const edits = new Map([["1:12:0:split", {op: "split_dictionary_candidate"}]]);
  const group = () => repeatedGroup(current, entry, edits);
  for (const [k, op] of repeatedChanges(current, group(), group().members[0], [unit("白夜", "ハクヤ")])) edits.set(k, op);
  const before = structuredClone(edits);
  for (const [k, op] of toggleRepeatedReview(current, group(), group().members[0])) edits.set(k, op);
  assert.deepEqual([...edits.values()].map(op => op.op), ["split_dictionary_candidate", "mark_group", "mark_group"]);
  for (const [k, op] of toggleRepeatedReview(current, group(), group().members[1])) edits.set(k, op);
  assert.deepEqual(edits, before);
});

test("crossing linked cuts use the first occurrence when the whole readings agree", () => {
  const group = {surface: "御朱印帳", occurrences: [[10, 0, 4], [11, 0, 4]]};
  const current = {...doc("now", sentence(10, unit("御朱印", "ゴシュイン"), unit("帳", "チョウ", null, 3)),
    sentence(11, unit("御", "ゴ"), unit("朱印帳", "シュインチョウ", null, 1))), state: "bulk"};
  const review = repeatedGroup(current, group, new Map());
  assert.deepEqual(review.defaultUnits, current.sentences[0].units);
  const defaults = repeatedDefaults(current, review);
  assert.deepEqual(defaults.map(op => op.sentence), [11]);
  assert.deepEqual(defaults[0].units.map(u => u.surface), ["御朱印", "帳"]);
  let parts = review.defaultUnits;
  for (const [cuts, readings] of [[[1, 3], ["ゴ", "シュイン", "チョウ"]], [[1], ["ゴ", "シュインチョウ"]],
    [[], ["ゴシュインチョウ"]], [[3], ["ゴシュイン", "チョウ"]]]) {
    parts = linkedLayoutAtCuts(parts, review.layouts, cuts);
    assert.deepEqual(parts.map(u => u.reading), readings);
  }
  current.sentences[1].units[0].reading = "オ";
  const conflict = repeatedGroup(current, group, new Map());
  assert.equal(conflict.defaultUnits, null);
  assert.deepEqual(repeatedDefaults(current, conflict), []);
  const sameLayout = {...current, sentences: [sentence(10, unit("白夜", "ビャクヤ")), sentence(11, unit("白夜", "ハクヤ"))]};
  const reading = {surface: "白夜", occurrences: [[10, 0, 2], [11, 0, 2]]};
  assert.equal(repeatedGroup(sameLayout, reading, new Map()).defaultUnits, null);
});


test("linked readings retain a saved split suggestion even if every occurrence is joined", () => {
  const surface = "天然樹ホーム";
  const parts = [unit("天然", "テンネン"), unit("樹", "ジュ", null, 2), unit("ホーム", "ホーム", null, 3)];
  const joined = {...unit(surface, "テンネンジュホーム"),
    split_suggestions: [{kind: "dictionary_candidate", units: parts}]};
  const group = {surface, occurrences: [[10, 0, 6], [11, 0, 6]]};
  const current = {...doc("now", sentence(10, joined), sentence(11, joined)), state: "bulk"};
  const review = repeatedGroup(current, group, new Map());
  assert.deepEqual(review.defaultUnits, [joined]);
  assert.deepEqual(review.suggestedLayouts[0], {parts, existingCuts: []});
  assert.deepEqual(repeatedChanges(current, review, review.members[0], parts).map(([, op]) => op.sentence), [10, 11]);
});


test("rejoining inherits the linked edit and leaves the other occurrences unchanged", () => {
  const group = {surface: "白夜", occurrences: [[10, 0, 2], [11, 0, 2], [12, 0, 2]]};
  const original = unit("白夜", "ビャクヤ", "ハクヤ");
  const current = {...doc("now", sentence(10, original), sentence(11, original), sentence(12, original)),
    state: "bulk"};
  const edits = new Map();
  let review = repeatedGroup(current, group, edits);
  const [key, detached] = repeatedChanges(current, review, review.members[1], [original], true)[0];
  edits.set(key, detached);
  review = repeatedGroup(current, group, edits);
  const same = rejoinRepeated(current, review, review.members[1]);
  assert.equal(same.changed, false);
  assert.equal(same.edit, null);
  const otherEdits = repeatedChanges(current, review, review.members[0], [unit("白夜", "ハクヤ")]);
  for (const [editKey, op] of otherEdits) edits.set(editKey, op);
  review = repeatedGroup(current, group, edits);
  const rejoined = rejoinRepeated(current, review, review.members[1]);
  assert.equal(rejoined.changed, true);
  assert.equal(rejoined.edit.individual, false);
  assert.equal(rejoined.edit.sentence, 11);
  assert.equal(rejoined.edit.units[0].reading, "ハクヤ");
  edits.set(key, rejoined.edit);
  review = repeatedGroup(current, group, edits);
  assert.equal(prepareSubmission({docs: [current]}, new Set([current.number]), [...edits.values()])
    .payload.operations.filter(op => op.individual).length, 0);
  assert.deepEqual(otherEdits.map(([editKey]) => edits.get(editKey)), otherEdits.map(([, op]) => op));
});

test("rejoining a group with no common reading preserves the other readings", () => {
  const a = unit("白夜", "ビャクヤ");
  const b = unit("白夜", "ハクヤ");
  const group = {surface: "白夜", occurrences: [[10, 0, 2], [11, 0, 2], [12, 0, 2]]};
  const current = {...doc("now", sentence(10, a), sentence(11, b), sentence(12, a)), state: "bulk"};
  const review = repeatedGroup(current, group, new Map());
  const [key, edit] = repeatedChanges(current, review, review.members[2], [b], true)[0];
  const edits = new Map([[key, edit]]);
  assert.deepEqual(rejoinRepeated(current, repeatedGroup(current, group, edits), {...review.members[2], edit}),
    {units: [a], changed: true, edit: null});
  assert.equal(edits.size, 1);
});


test("linked reading candidates use the selected part offsets across the group", () => {
  const first = [unit("安国", "アンコク"), unit("殿", "デン", "トノ", 2)];
  const second = [unit("安国", "アンコク"), unit("殿", "デン", "ドノ", 2)];
  const joined = [unit("安国殿", "アンコクデン", "アンコクトノ")];
  const part = repeatedReadingCandidates([first, second, joined], 2, 3, "デン");
  assert.equal(part.preferred, "デン");
  assert.deepEqual(part.choices.map(choice => choice.reading), ["デン", "トノ", "ドノ"]);
  assert.deepEqual(repeatedReadingCandidates([first, second, joined], 0, 3).choices.map(choice => choice.reading),
    ["アンコクデン", "アンコクトノ"]);
});

function provisionalDocument() {
  const b = {...unit("三国志", "サンゴクシ"), provisional_b: true};
  const first = {...b, split_suggestions: [{kind: "provisional_b", units: [unit("三国", "サンゴク"), unit("志", "シ")]}]};
  return {...doc("v1", sentence(14, unit("歴史", "レキシ")),
    sentence(11, first, unit("中国", "チュウゴク", null, 3)), sentence(12, b), sentence(13, b),
    sentence(10, unit("中国", "チュウゴク"), unit("歴史", "レキシ", null, 2)),
    sentence(15, {...b, reading: "ベツ"})), state: "bulk", repeated_expressions: [
      {surface: "中国", occurrences: [[11, 3, 5], [10, 0, 2]]},
      {surface: "三国志", occurrences: [[11, 0, 3], [12, 0, 3]]},
      {surface: "歴史", occurrences: [[10, 2, 4], [14, 0, 2]]},
    ]};
}

test("one document order for linked expressions and exact provisional B pairs", () => {
  const current = provisionalDocument();
  const edits = new Map();
  const links = numberedGroups(current, edits);
  assert.deepEqual([...links].map(([key, item]) => [key, item.number]),
    [["10:2", 1], ["14:0", 1], ["11:0", 2], ["12:0", 2], ["13:0", 2], ["11:3", 3], ["10:0", 3]]);
  const {group, member} = links.get("12:0");
  assert.deepEqual(group.provisional, ["三国志", "サンゴクシ"]);
  assert.equal(group.suggestedLayouts.length, 1);
  assert.equal(group.layouts.length, 1);
  assert.equal(repeatedUnits(group, member)[0].split_suggestions, undefined);
  assert.deepEqual(repeatedDefaults(current, group), []);
  assert.equal(numberedGroups({...current, state: "completed"}, edits).size, 0);
  edits.set("1:14:scope", {op: "skip"});
  assert.equal(numberedGroups(current, edits).get("12:0").number, 2);
  edits.set("1:11:0:split", {op: "split_reading"});
  assert.equal(numberedGroups(current, edits).has("11:0"), false);
});

test("provisional B edits use the pair, respect exceptions and replay only against matching tags", () => {
  const current = provisionalDocument();
  const edits = new Map();
  let {group, member} = numberedGroups(current, edits).get("11:0");
  const [detached] = repeatedChanges(current, group, member, member.units, true);
  edits.set(...detached);
  group = numberedGroups(current, edits).get("12:0").group;
  const selected = repeatedChanges(current, group, group.members[1], group.suggestedLayouts[0].parts);
  assert.deepEqual(selected.map(([, op]) => op.sentence), [12, 13]);
  for (const [key, op] of selected) {
    assert.deepEqual(op.provisional_b, ["三国志", "サンゴクシ"]);
    assert.equal(op.group, undefined);
    assert.equal(op.individual, false);
    edits.set(key, op);
  }
  ({group, member} = numberedGroups(current, edits).get("11:0"));
  assert.equal(repeatedUnits(group, member).length, 1);
  assert.equal(rejoinRepeated(current, group, member).edit.units.length, 2);
  const saved = {...session(current, [...edits]), mode: "in-progress", queue: "bulk"};
  const newer = {...provisionalDocument(), revision: "v2"};
  const replay = () => replaySession(saved, {documents: [newer]}, [newer]);
  assert.equal(replay().edits.length, 3);
  delete newer.sentences[1].units[0].provisional_b;
  assert.equal(replay().edits.length, 0);
});

test("a declined adjective supplies its lemma only when explicitly enabled", () => {
  const proposal = {lemma: "取れ辛い", reading: "トレヅライ", pos: ["形容詞", "一般", "*", "*", "形容詞", "終止形-一般"]};
  const entry = {kind: "candidate", surface: "取れ辛く", reading: "トレヅラク", decision: {register: false, proposal}};
  const documents = [1, 2].map(number => ({number, revision: "a", state: "bulk",
    sentences: [{status: "draft", dictionary: [entry]}]}));
  const votes = dictionaryVotes(documents);
  const [key, vote] = votes.entries().next().value;
  assert.equal(vote.enabled, false);
  assert.deepEqual(vote.proposal, proposal);
  const session = {mode: "in-progress", queue: "bulk", docs: documents, dictionaryDecisions: freezeDictionaryVotes(votes, documents)};
  const submit = () => prepareSubmission(session, new Set([1, 2]), [], new Set(), votes).payload.dictionary_review.enabled;
  assert.deepEqual(submit(), {});
  session.dictionaryOverrides = {[key]: true};
  assert.deepEqual(submit(), {[key]: proposal});
  documents[0].sentences[0].dictionary = [{...entry, decision: {proposal}}];
  assert.equal(dictionaryVotes(documents).get(key).enabled, false);
});

test("linked boundaries can be merged independently without a dictionary layout", () => {
  const parts = [unit("分光", "ブンコウ"), {...unit("エリプソ", "エリプソ", null, 2), target: false},
    {...unit("メーター", "メーター", null, 6), target: false}];
  const entry = {surface: "分光エリプソメーター", occurrences: [[10, 0, 10], [11, 0, 10]]};
  const current = {...doc("now", sentence(10, ...parts), sentence(11, ...parts)), state: "bulk",
    repeated_expressions: [entry]};
  const edits = new Map();
  const review = () => repeatedGroup(current, entry, edits);
  function change(cuts, individual = false) {
    const group = review(), member = group.members[0];
    const next = linkedLayoutAtCuts(repeatedUnits(group, member), group.layouts, cuts, member.edit?.linkedHistory);
    for (const [key, op] of repeatedChanges(current, group, member, next, individual)) edits.set(key, op);
    return next;
  }
  assert.deepEqual(change([2]).map(p => p.surface), ["分光", "エリプソメーター"]);
  assert.deepEqual(change([]), [{surface: entry.surface, reading: "ブンコウエリプソメーター"}]);
  assert.deepEqual(change([6]).map(p => p.reading), ["ブンコウエリプソ", "メーター"]);
  assert.deepEqual([...edits.values()].map(op => op.units.length), [2, 2]);
  assert.deepEqual(change([2, 6], true).map(p => p.reading), parts.map(p => p.reading));
  assert.deepEqual([...edits.values()].map(op => op.units.length), [3, 2]);
  const {payload} = prepareSubmission({mode: "in-progress", queue: "bulk", docs: [current]},
    new Set([1]), [...edits.values()]);
  assert.ok(payload.operations.every(op => !("linkedHistory" in op)));
});

test("splitting a linked merge restores edited readings after session serialization", () => {
  const original = [unit("白", "ビャク"), unit("夜", "ヤ", null, 1)];
  const edited = [unit("白", "シロ"), unit("夜", "ヨル", null, 1)];
  const merged = linkedLayoutAtCuts(edited, [original], []);
  const history = JSON.parse(JSON.stringify(rememberRangeReadings(edited)));
  assert.deepEqual(linkedLayoutAtCuts(merged, [original], [1], history).map(p => p.reading), ["シロ", "ヨル"]);
});

test("alternate POS replaces the inherited vote and requires explicit detail approval", () => {
  const row = sentence(10, unit("新開", "シンガイ"));
  const proposal = {lemma: "新開", reading: "シンガイ", pos: ["名詞", "普通名詞"]};
  row.dictionary = [{kind: "candidate", surface: "新開", reading: "シンガイ", span: [0,2],
    reading_addition: {existing: []}, decision: {proposal}}];
  const docs = [{number: 1, revision: "a", state: "bulk", sentences: [row]}];
  const votes = dictionaryVotes(docs), key = [...votes.keys()][0];
  const session = {mode: "in-progress", queue: "bulk", docs, reclassify: [key]};
  const submit = () => prepareSubmission(session, new Set([1]), [], new Set(), votes).payload;
  assert.deepEqual(submit().dictionary_review.enabled, {});
  assert.deepEqual(submit().operations[0].reclassify, [key]);
  session.dictionaryOverrides = {[key]: false};
  assert.equal(submit().operations[0].reclassify, undefined);
  session.queue = "detail";
  assert.equal(submit().operations[0].accept_pos, undefined);
  session.acceptPos = {1: ["id"]};
  assert.deepEqual(submit().operations[0].accept_pos, ["id"]);
});

test("ambiguous 表す forms and both layouts of 何か always get a review point", () => {
  for (const surface of ["表す", "表し", "表したい", "表さない", "表せば", "表そう", "何か"])
    assert(alwaysHighlightReading({surface}), surface);
  for (const surface of ["発表した", "表紙", "表", "何かしら"])
    assert(!alwaysHighlightReading({surface}), surface);
  for (const reading of ["ナニ", "ナン"]) {
    const first = unit("何", reading);
    assert(alwaysHighlightReading(first, [first, unit("か", null, null, 1)]));
    assert(!alwaysHighlightReading(first, [first, unit("から", null, null, 1)]));
    assert(!alwaysHighlightReading(first, [first, unit("か", null, null, 2)]));
  }
});

{
    const confirmed = {surface: "行って", reading: "イッテ", blind_confirmation: "イッテ"};
    assert(!alwaysHighlightReading(confirmed));
    assert(alwaysHighlightReading({...confirmed, reading: "オコナッテ"}));
}

test("name brackets preserve component boundaries and distinguish web searches", () => {
  const row = {known_names: [{span: [28, 32], parts: [[28, 30, "ウズイ"], [30, 32, "テンゲン"]]}],
    units: [{start: 28, end: 30}, {start: 30, end: 32}]};
  const wiki = nameDisplay({known_names: [{...row.known_names[0], kind: "wikipedia"}]});
  assert.deepEqual(wiki.nameRanges, [[28, 32, "wikipedia"]]);
  const known = nameDisplay(row);
  assert.deepEqual(known.nameRanges, [[28, 32, "known"]]);
  assert(insideNamePart(known, 29));
  assert(!insideNamePart(known, 30));
  assert(insideNamePart(known, 31));
  const searched = nameDisplay(row, [[28, 32, false]]);
  assert.deepEqual(searched.nameRanges, [[28, 32, false]]);
  assert(insideNamePart(searched, 29));
  assert(!insideNamePart(searched, 30));
});

test("detail splits fill literal kana independently of the number's pronunciation", () => {
  for (const reading of ["ニジュウイチ", "トゥエンティワン"]) {
    const original = parseUnits("みなとみらい21/ミナトミライ" + reading);
    const history = rememberRangeReadings(original);
    const split = repartitionDetail(["みなとみらい", "21"], original, original, history, {});
    assert.deepEqual(split, {ambiguous: false, units: parseUnits("みなとみらい/ミナトミライ 21")});
    rememberRangeReadings(split.units, history);
    assert.deepEqual(repartitionDetail(["みなとみらい21"], split.units, original, history, {}).units, original);
  }
  const blank = parseUnits("みなとミライ２１");
  assert.deepEqual(repartitionDetail(["みなとミライ", "２１"], blank, blank, undefined, {}),
    {ambiguous: false, units: parseUnits("みなとミライ/ミナトミライ ２１")});
  const unknown = parseUnits("ﾃｽﾄ未知");
  assert.deepEqual(repartitionDetail(["ﾃｽﾄ", "未知"], unknown, unknown, undefined, {}),
    {ambiguous: true, units: parseUnits("ﾃｽﾄ/テスト 未知")});
});

test("numeric kana are consumed only at the digit and restored on rejoining", () => {
  const words = {D:["ディー"], Ｄ:["ディー"], kg:["キログラム"], 分:["フン"], 間:["カン"], 風呂:["フロ"], 一:["イチ"], 期:["キ"], 生:["セイ"]};
  for (const [input, split] of [
    ["250D/ニヒャクゴジュウディー", "250 D/ディー"],
    ["２５０Ｄ/ツーフィフティーディー", "２５０ Ｄ/ディー"],
    ["250kg/ニヒャクゴジュウキログラム", "250 kg/キログラム"],
    ["AF1/エーエフワン", "AF/エーエフ 1"],
    ["DV8/ディーブイエイト", "DV/ディーブイ 8"],
    ["X２/エックストゥー", "X/エックス ２"],
    ["X2/エックスツー", "X/エックス 2"],
    ["X10/エックステン", "X/エックス 10"],
    ["東京03/トウキョウゼロサン", "東京/トウキョウ 03"],
    ["東京０３/トウキョウレイサン", "東京/トウキョウ ０３"],
    ["東京0３/トウキョウ", "東京/トウキョウ 0３"],
    ["東京12/トウキョウイチニ", "東京/トウキョウ 12"],
    ["１LDK/イチエルディーケー", "１ LDK/エルディーケー"],
    ["3分間/サンプンカン", "3 分/プン 間/カン"],
    ["3分間/プンカン", "3 分/プン 間/カン"],
    ["1杯/イッパイ", "1 杯/パイ"], ["6本/ロッポン", "6 本/ポン"],
    ["100均/ヒャッキン", "100 均/キン"], ["第20回/ダイニジュッカイ", "第/ダイ 20 回/カイ"],
    ["第一期生/ダイイッキセイ", "第/ダイ 一/イッ 期/キ 生/セイ"],
    ["露天風呂/ロテンブロ", "露天/ロテン 風呂/ブロ"],
  ]) {
    const original = parseUnits(input), expected = parseUnits(split);
    const surfaces = expected.map(u => u.surface);
    const history = rememberRangeReadings(original);
    const parts = repartitionDetail(surfaces, original, original, history, words);
    assert.deepEqual(parts, {ambiguous:false, units:expected}, input);
    const cuts = splitOffsets(expected);
    assert.deepEqual(allocateCandidateSplit(original[0], cuts, original[0].reading, words), expected, input);
    rememberRangeReadings(parts.units, history);
    assert.deepEqual(repartitionDetail([original[0].surface], parts.units, original,
      JSON.parse(JSON.stringify(history)), words).units, original, input);
  }
});

test("a name split offers the original digit sound without changing the dictionary vote", () => {
  const [unit] = parseUnits("サイボーグ009/サイボーグゼロゼロナイン");
  const history = {};
  const units = allocateCandidateSplit(unit, [5], unit.reading, {}, history);
  assert.deepEqual(units, parseUnits("サイボーグ/サイボーグ 009"));
  assert.deepEqual(history.numbers, {"5:8": "ゼロゼロナイン"});
  const entry = {...unit, kind:"candidate", span:[7,15]};
  const split = {op:"split_dictionary_candidate", doc:1, sentence:70512, span:entry.span,
    cuts:[5], reading:unit.reading, prior:unit.reading, units};
  const selected = selectCandidateReading(split, 1, history.numbers["5:8"]);
  assert.deepEqual(selected.units, parseUnits("サイボーグ/サイボーグ 009/ゼロゼロナイン"));
  assert.equal(selected.allocated, undefined);
  assert.equal(candidateSplitState({number:1}, {number:70512}, entry,
    new Map([["1:70512:7:split", selected]])), "internal");
  assert.deepEqual(selectCandidateReading(selected, 1, null), split);

  const alternate = selectCandidateReading(split, 0, "ベツ");
  const both = selectCandidateReading(alternate, 1, "ゼロゼロナイン");
  assert.deepEqual(both.allocated, selected.units);
  assert.deepEqual(selectCandidateReading(both, 0, "サイボーグ"), selected);
});

test("detail digit ruby is optional and follows only the explicitly chosen source span", () => {
  const original = parseUnits("東京０3/トウキョウゼロサン");
  const parts = parseUnits("東京/トウキョウ ０3/ゼロサン");
  const history = rememberRangeReadings(original);
  const words = {東京:["トウキョウ"]};
  const split = ref => repartitionDetail(["東京","０3"], ref, original, history, words).units;
  assert.equal(split(original)[1].reading, null);
  assert.equal(history.numbers["2:4"], "ゼロサン");
  assert.ok(parts.every(validReading));
  rememberRangeReadings(parts, history);
  const merged = repartitionDetail(["東京０3"], parts, original, history, words);
  assert.deepEqual(merged.units, original);
  assert.deepEqual(split(merged.units), parts);
  rememberRangeReadings(parseUnits("東京/トウキョウ ０3"), history);
  assert.equal(split(original)[1].reading, null);
  assert.equal(requiresReading("０3"), false);
  assert.equal(allowsNoReading("０3"), true);
  assert.equal(validReading({surface:"009",reading:"zero"}), false);
  assert.equal(validReading({surface:"1.5",reading:"イッテンゴ"}), false);
  assert.equal(validReading({surface:"1,000",reading:"セン"}), false);
  assert.equal(repeatedGroup({}, {surface:"009",occurrences:[[1,0,3],[2,0,3]]}, new Map()).members.length, 0);
});

test("splitting 神7 drops the whole reading addition from the badge and issue", () => {
  const proposal = {lemma:"神7", reading:"カミセブン", pos:["名詞","普通名詞","一般","*","*","*"]};
  const entry = {kind:"candidate", span:[2,4], surface:proposal.lemma, reading:proposal.reading,
    decision:{proposal}, reading_addition:{origin:"assigned"}};
  const parts = allocateCandidateSplit(entry, [1], entry.reading, {"神":["カミ"]});
  assert.deepEqual(parts, [{surface:"神",reading:"カミ"}, {surface:"7",reading:null}]);
  const row = {number:2, status:"draft", dictionary:[entry]};
  const document = {number:1, revision:"r1", state:"bulk", sentences:[row]};
  const docs = [document];
  const session = {mode:"in-progress", queue:"bulk", docs,
    dictionaryDecisions:freezeDictionaryVotes(dictionaryVotes(docs),docs)};
  const split = {op:"split_dictionary_candidate", doc:1, sentence:2, span:entry.span,
    reading:entry.reading, prior:entry.reading, cuts:[1], units:parts};
  const votes = dictionaryVotes(docs, (_,__,badge) => readingAdditionMatches(badge, split));
  assert.equal(votes.size,0);
  assert.equal(prepareSubmission(session,new Set([1]),[split],new Set(),votes).payload.dictionary_review,undefined);
  assert.equal(readingAdditionMatches(entry, {...split,op:"split_reading"}),false);
  const group = {op:"replace_range",span:[1,4],units:[{surface:"の",reading:"ノ"}, ...parts]};
  assert.equal(readingAdditionMatches(entry,group),false);
  assert.equal(readingAdditionMatches(entry,{...group,units:[group.units[0],entry]}),true);
  assert.equal(readingAdditionMatches(entry,undefined),true);
});

test("an allocated internal split retains the dictionary vote but not a reading addition", () => {
  const entry = {kind: "candidate", span: [0, 4], reading: "キショウケンギョウ"};
  const action = {op: "split_dictionary_candidate", span: entry.span, reading: entry.reading};
  const edits = new Map([["1:2:0:split", action]]);
  const status = () => candidateSplitState({number: 1}, {number: 2}, entry, edits);
  assert.equal(status(), "withdraw");
  action.units = [{surface: "輝匠", reading: "キショウ"}, {surface: "建業", reading: "ケンギョウ"}];
  assert.equal(status(), "internal");
  const changed = selectCandidateReading(action, 0, "テルタク");
  edits.set("1:2:0:split", changed);
  assert.equal(status(), "withdraw");
  assert.deepEqual(changed.allocated, action.units);
  const restored = selectCandidateReading(changed, 0, "キショウ");
  assert.deepEqual(restored, action);
  edits.set("1:2:0:split", action);
  action.marks = [[0, 2]];
  assert.equal(status(), "withdraw");
  delete action.marks;
  assert.equal(status(), "internal");
  entry.reading_addition = {};
  assert.equal(status(), "withdraw");
  edits.clear();
  assert.equal(status(), null);
});

test("live registration suppresses only a matching stored dictionary warning", () => {
  const unit = {surface:"皆川", reading:"ミナガワ", dictionary_mismatch:["ミナカワ"],
    changes:["Reading differs from prepared Sudachi"]};
  const pairs = new Set([registrationKey("皆川", "ミナカワ"), registrationKey("皆河", "ミナガワ")]);
  assert.deepEqual(dictionaryMismatch(unit, pairs), ["ミナカワ"]);
  const key = registrationKey("皆川", "ミナガワ");
  pairs.add(key);
  assert.equal(dictionaryMismatch(unit, pairs), undefined);
  assert.deepEqual(unit.changes, ["Reading differs from prepared Sudachi"]);
  pairs.delete(key);
  assert.deepEqual(dictionaryMismatch(unit, pairs), ["ミナカワ"]);
});

test("registered badges resolve inflections by spelling and reading without guessing", () => {
  const base = {surface:"相まつ", reading:"アイマツ", inflections:[["相まっ", "アイマッ"]]};
  const other = {...base, surface:"相まる", reading:"アイマル"};
  const key = candidateKey({surface:"相まっ", reading:"アイマッ"});
  const forms = registeredHeadwords([base, {...other, disabled:true}]);
  assert.equal(forms.get(key), base);
  assert.equal(forms.has(candidateKey({surface:"相まっ", reading:"ソウマッ"})), false);
  assert.equal(registeredHeadwords([base, other]).get(key), null);
});

test("registration badges follow final units and preserve attached inflections", () => {
  const forms = registeredHeadwords([{surface:"相まつ", reading:"アイマツ", inflections:[["相まっ", "アイマッ"]]}]);
  const entry = {kind:"registered", review_registered:true, span:[0,1], surface:"習", reading:"シュウ"};
  assert.equal(registrationStillUsed(entry, [{start:0, end:2, surface:"習字"}], forms), false);
  assert.equal(registrationStillUsed(entry, [{start:0, end:1, surface:"習"}], forms), true);
  const stem = {...entry, span:[0,3], surface:"相まっ", reading:"アイマッ"};
  const units = [{start:0, end:4, surface:"相まって"}];
  assert.equal(registrationStillUsed(stem, units, forms), true);
  assert.equal(registrationStillUsed({...stem, usage_span:[0,4]}, units, new Map()), true);
});

test("loop alternative remains linked when both tentative occurrences are joined", () => {
  const rows = [10, 11].map(n => sentence(n, unit("水戸泉", "ミトイズミ")));
  const split = [unit("水戸", "ミト"), unit("泉", "イズミ", null, 2)];
  for (const row of rows) Object.assign(row, {status:"boundary_review", tentative_boundary:{spans:[[0,3]]}});
  rows[0].learned_boundaries = [{span:[0,3], loop:true, contextual:true, alternatives:[split]}];
  const current = {...doc("now", ...rows), state:"bulk",
    repeated_expressions:[{surface:"水戸泉", occurrences:[[10,0,3], [11,0,3]]}]};
  const {group, member} = numberedGroups(current, new Map()).get("11:0");
  assert.deepEqual(group.suggestedLayouts[0].parts, split);
  assert.deepEqual(repeatedDefaults(current, group), []);
  assert.equal(repeatedChanges(current, group, member, split).length, 2);
});

test("registration checks fold Latin case and width without changing vote keys", () => {
  const reading = "ティーシャツ";
  for (const t of "TtＴｔ") {
    assert.equal(registrationKey(t + "シャツ", reading), registrationKey("Ｔシャツ", reading));
  }
  assert.equal(registrationKey("ｉPhone", "アイフォン"), registrationKey("IPHONE", "アイフォン"));
  assert.notEqual(registrationKey("Tシャツ", "テーシャツ"), registrationKey("Ｔシャツ", reading));
  assert.notEqual(registrationKey("T２", "ティーツー"), registrationKey("T2", "ティーツー"));
  assert.notEqual(candidateKey({surface:"Tシャツ", reading}), candidateKey({surface:"Ｔシャツ", reading}));
});
