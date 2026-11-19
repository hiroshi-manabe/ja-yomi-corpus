# Select sentences from a small set of Japanese documents

Give the filter complete pages with their original line breaks. It uses the surrounding prose to decide whether each sentence is intact. The output is private material for annotation and may include sensitive personal information. Disclosure is assessed in context during the [reading-annotation step](reading-and-review.md#sensitive-disclosures-at-annotation-time). One command processes a JSONL file or standard input. The [setup instructions](reproduce-selection.md#prepare-the-environment) describe the local environment and models.

```sh
state="$HOME/Library/Application Support/ja-yomi-corpus"
python="$state/runtime/selection-py311/bin/python"
"$python" -B scripts/select_documents.py - --models "$state/models" <<'JSONL'
{"id":"conversation","text":"先生が笑って答えました。\n「そうですよね。」\n僕も笑って答えました。"}
{"id":"menu","text":"TOP\n人気のコメント(10)\nNEXT"}
JSONL
```

The example is invented. It produces one sentence on standard output. Its offsets count Unicode code points from the original page, starting at zero and ending before position 22.

```json
{"id":"conversation","start":13,"end":22,"text":"「そうですよね。」"}
```

The separate summary on standard error accounts for all six source fragments. Five failed the initial contextual checks and one survived. In a separate end-to-end check, four distinct document IDs containing the same conversation yielded three copies of the reply. The exact-copy cap omitted one.

For your own files, run the command below. Keep the inputs that should compete for the same three verbatim places together in one invocation. This is an in-memory entry point for modest batches. The [100,000-sentence collector](../scripts/sample_retained_100k.py) applies the current selector to source pages in a larger fixed frame.

```sh
umask 077
"$python" -B scripts/select_documents.py pages.jsonl --models "$state/models" \
  --summary counts.json > selected.jsonl
```

Each line of input has a unique string `id` and a string `text`. Supply `url` when available so host-specific evidence can be used. For an original page in the pinned FineWeb2 snapshot, supply its integer `fineweb2_row` to reproduce its native context-sampling rank and occurrence-specific checks. Other IDs receive stable local ranks. Reordering the same batch preserves membership. Page URLs and omitted sentences are excluded from the output. The Python interface is `select_documents(documents, models)`, which returns the selected records and the same aggregate counts. [Runnable entry point](../scripts/select_documents.py)

## Decisions in order

| Omission counter | What the native filter does |
| --- | --- |
| `guarded` | Segments the original page and selects prose supported by neighboring sentences. Conversation, informal writing and technical instructions have their own rules. Truncation, malformed boundaries, navigation and keyword lists can interrupt supporting context. |
| `document_cap` | Draws up to three eligible occurrences per page using a stable hash of the document identity and offsets. |
| `polished` | Checks encoding damage, reviewed spam campaigns and sentence quality. A semantic match to a reviewed campaign requires corroborating passages. |
| `precision` | Checks directory boilerplate. On pages with evidence of repeated wording, the local Rinna fluency model examines whether neighboring passages fit together. Reviewed text-quality exceptions still apply. |
| `boundary` | Removes a right-hand fragment when a narrowly defined line wrap indicates that the sentence began on the previous line. |
| `locality` | Checks a verified tutoring campaign against the source paragraph and the location printed on the page. A place name by itself contributes no omission. |
| `reviewed_omissions` | Checks previously adjudicated malformed occurrences by their signed FineWeb2 identity and surface. |
| `identical_surface_cap` | Limits each exact sentence to three contexts across this batch, preferring different documents. The production limit competes across its full inventory. |

Counts identify the first stage that omitted each occurrence. Reports contain only aggregate stage counts and the surviving occurrences. A physically complete sentence can be lost when its context is too short. For instance, a stand-alone title or a one-sentence input supplies little evidence about its neighbors. This stage selects source sentences for later reading annotation.

The model assets and inference are local. At first use in a process, the semantic campaign matcher retrieves the **six pinned reference pages** through sparse range reads and constructs its reference features in memory. This requires network access to that snapshot. The running cost is local computation and those six source reads. End-to-end checks used the installed assets.

The ordinary batch applies the registered locality campaign rule. Looking for *new* location-substituted copies elsewhere in a larger collection requires a reference index over that collection. The existing [geographic index](../scripts/template_index.py) supports that separate operation. Reviewed corpus supplements, the optional BCCWJ-guided subsampling experiment, and the corpus-wide competition for verbatim places belong to constructing a specified collection. [Pinned production stages](reproduce-selection.md) · [Site-preserving thinning experiment](restored-thinning-breadth.md)
