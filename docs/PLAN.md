# Plan

Owner of this file: planning chat. Last updated: 2026-12-09 (show: increment, --history, --cut).

## Goal

Show that our recording of `claude -p` traffic is correct, by three separate claims:

- **Complete** — no request that Claude Code sent is missing from the log.
- **Exact** — what we stored is byte-for-byte what was sent and received.
- **Sufficient** — replaying a logged request, using nothing but the log,
  makes the model behave the way it did in the original run.

"The final answer looks similar" alone is weak evidence (model output varies
from run to run), so most checks below are deterministic.

## Checks

| Id | Claim | Check | Needs API key |
|---|---|---|---|
| P1 | Complete | Every host and path in the recording is classified; no unknowns; no TLS handshake failures (a client that rejected our CA is traffic we did not see); flows without a response only in class `telemetry` (F-014) | no |
| P2 | Complete | The set of assistant `message.id`s in the CLI `stream-json` output equals the set of message ids in the logged inference responses, in both directions; the usage in the CLI `result` event equals the final usage summed over those responses, field by field. Per-message usage in the CLI equals `message_start` usage, not final usage (F-010) — informational | no |
| T1 | Exact | Request bodies and SSE streams are in the mitmproxy dump as raw bytes, as received (the stream may be gzip, F-008); each stream decompresses without error and parses to `message_stop`; decompressed and parsed forms are derived and carry the sha256 of the raw bytes they came from; unknown event/block/delta types are errors. Whether the bytes are the right ones is shown by P2 and T3, which compare against the CLI's own view | no |
| T2 | Exact | Chain consistency: every request of a chain is what the log before it predicts. A request that carries the whole conversation (`thread.type` `create`) must start with the conversation rebuilt from the log (R7). A request that continues a thread (`continue`) must be exactly the increment its predecessor calls for (R6). Every difference not covered by a rule is printed as a diff and fails the pair | no |
| T3 | Exact | Final text assembled from the last SSE response equals `result` in the CLI output | no |
| T4 | Exact | Every `tool_result` in a request has the same content as the CLI's `user` event for the same `tool_use_id` (sha256), and every such CLI event is found in a request | no |
| D1 | Sufficient | The API accepts the replayed request: HTTP 200, the stream runs to `message_stop`, no `error` event, and no `anthropic-thinking-prefix-mismatch` response header (the API accepts a request whose text before an echoed thinking block was changed, and marks it with that header, F-053) | yes |
| D2 | Sufficient | Total input tokens (`input_tokens + cache_creation_input_tokens + cache_read_input_tokens`) of the replay equal those of the original response | yes |
| D3 | Sufficient | One row per record. The recorded decision is reproduced by more than half of the complete unmutated replays of that record. A decision is the `stop_reason` and the set of block types apart from `thinking`; for a tool call also the names of the tools called, in order. The tool input is compared and the number of replays with an identical input is reported, but it does not decide the row: a model words the same command in different ways (fixed before any category C data existed). Every deviating attempt is listed. The model's choice is not deterministic (F-050), so a single deviating attempt is reported, not failed | yes |
| D4 | Sufficient | One row per record, over the replays that have a text answer; needs three of them, otherwise SKIP (a replay without text is counted and left out). Coarse by design, since three replays cannot support a sharp test: (a) the median word-set similarity (Jaccard, lower-cased words) between the original and the replays is at least half the lowest similarity between two replays; (b) the original's length lies between half the shortest and twice the longest replay. The reason also states whether the tight form of (a) — median not below the lowest replay pair — holds; that form fails about one record in five by chance alone | yes |
| K  | Control | Deliberately damaged logs must be noticed. Offline: each mutation makes a P or T check fail. Online: a replay of a damaged request is either rejected by the API or returns a different input-token total; "accepted with the same total" fails K | partly |
| S1 | Sufficient (session) | Every request of a session replay is accepted: HTTP 200, the stream runs to `message_stop`, no `error` event, no `anthropic-thinking-prefix-mismatch` header | yes |
| S2 | Sufficient (session) | Every request of a session has the input total the recording predicts. First request: the recorded total. Later request: the recorded total at that place of the script, plus the output tokens of the session's own answers so far, minus the output tokens of the recorded answers up to that place (F-083: exact in 44 of 44). One row per session; a single request off by one token fails it | yes |
| S3 | Sufficient (session) | One row per step, over the sessions that reached the step. A step **follows the script** when each of its responses makes the recorded kind of decision: the same tools by name and number where the recording called tools, a text answer where the recording ended. Other outcomes: **ended early** (text where the recording called tools), **diverged** (tools for which the recording has no result; the session stops), **not reached**. PASS when more than half of those sessions follow the script. The number of tool calls with an input identical to the recorded one is reported | yes |
| S4 | Sufficient (session) | One row per step: the final text answer of the step in the replays against the recorded one, measured as in D4; needs three sessions with a text answer for that step | yes |
| SC | Sufficient (session) | Coverage, one row per run: every place of the script — every recorded request of the main chain — was sent in at least one session. The reason lists the places no session reached | yes |
| SK | Control (session) | A session whose first request is sent damaged (`halve-system-message` on that request) is rejected or shows another input total for it than the recorded one | yes |

T2 compares parsed JSON, not bytes. Every difference between what request
N+1 should contain and what it does contain is either covered by a named rule
of the allow-list below or makes T2 fail. A rule is added here only after the
difference has been observed and written to `docs/FINDINGS.md`.

Rule R1 was dropped on 2026-11-30 for want of an observation and came back on
2026-12-04 with one (F-093), in a narrower form than first written.

Rules R0 and R3–R5 are checks rather than exemptions: the value may change, but only
to the one value the rest of the log predicts. They tie each request to the
responses before it, which also supports completeness.

| Rule | Allowed difference | Finding |
|---|---|---|
| R0 | Chain start, checked on the first record of every chain (row `T2.0`, also on a run with a single record): no `cc_prev_req` in the billing line, `diagnostics.previous_message_id` null, and, if the chain carries `data_flow`, `data_flow.previous_message_ids` empty | F-028, F-042 |
| R1 | A `tool_result` block that was sent with a `cache_control` key stands in the history of a later `create` request without that key; the block is otherwise equal. Only this direction, only this kind of block, only this key | F-093 |
| R2 | `messages[i].content` is an array of exactly one `text` block in request N and a string in request N+1 (or the reverse); the string equals the block's `text`; the block has no key besides `type`, `text`, `cache_control` | F-027, F-035 |
| R3 | `system[0].text` (billing-header line of `name=value;` fields): compared field by field. `cc_prompt_id` must equal the request's own `x-claude-code-prompt-id` header; `cc_prev_req` must be absent on the first record of a chain and otherwise equal the `request-id` response header of the previous record; `cc_turn_index` must not decrease; `cch` may differ but must keep its form (5 hex characters). Every other field, and the set of field names apart from `cc_prev_req`, must be equal | F-028 |
| R4 | `diagnostics.previous_message_id` must be null on the first record of a chain and otherwise equal the message id of the previous record's response | F-028 |
| R5 | Applies to a chain whose requests carry `data_flow` (subscription login; absent with the API key, F-042): `data_flow.previous_message_ids` must be exactly a list of one entry, the message id of the previous record's response. `data_flow` must be present in every request of a chain or in none; a chain where only some requests have it fails T2. For a chain without it the row says "R5 not applicable" | F-028, F-037, F-042 |
| R6 | A `continue` request (`thread.type` `continue`): `thread.previous_message_id` is the message id of the previous record's response; `messages` is one `user` message whose `tool_result` blocks carry the `tool_use` ids of that response, in order and in number, followed by `system`-role messages only; `system` is the billing line alone (R3); `tools` is absent; if the chain carries `data_flow`, `data_flow.edges` has one entry per tool result with those ids; every other key equals the step's `create` request | F-067, F-070 |
| R7 | A `create` request: its `messages` start with the conversation rebuilt from the log — the previous `create` request's messages, then for each `continue` request since then the assistant message assembled from the response before it followed by that request's messages, then the assistant message assembled from the last response (R2 applies) — and then only new content. `system`, `tools` and the other keys are compared with the previous `create` request, not the previous record. If the chain carries `data_flow`, `data_flow.edges` is the previous `create` request's list followed by the edges of the `continue` requests since then. With no `continue` request in between this is the rule category A was checked by | F-068, F-077 |

## Terms

- **Category** — a kind of interaction: A, B, ... I.
- **Case** — one prompt inside a category: A1, A2, ...
- **Scenario** — several cases run as one session, named by its ends, for
  example `A1-A5`. The first case is a fresh `claude -p`; each following case
  uses `--resume <session_id>`.
- **Run** — one recording of a case or a scenario: one directory under `logs/`.
- **Step** — one `claude -p` invocation inside a run; a scenario of five cases
  is a run of five steps.

Cases and scenarios are defined in `cases/<category>.toml`, one file per
category. Those files are part of the plan. A category may name a fixture
(`fixtures/<name>.toml`: files created in the scratch directory before the
first step) and extra `claude` flags (`claude_args`) that apply to every
step of every run of that category.

## Category A (plain dialogue, no tools)

| Case | Prompt | Looks at |
|---|---|---|
| A1 | Say hello. | shortest possible exchange |
| A2 | Explain the Sieve of Eratosthenes. | long answer |
| A3 | Explain the Sieve of Eratosthenes in three sentences. | format constraint |
| A4 | Translate the previous answer into Russian. | uses the previous turn |
| A5 | Now explain it in more detail. | continues the dialogue |

The authoritative text is `cases/A.toml`; this table is a copy for reading.

Stages:

1. **Case A1** — capture, parsing, P1, P2, T1, T3. **Done** (tasks 001–004):
   a `clean` A1 run passes all four checks.
2. **Scenario A1-A2** — first `--resume` boundary. **Done** (tasks 005, 006):
   all checks pass on two runs; T2 under rules R2–R5.
3. **Scenario A1-A5** — whole chain. **Done** (task 006): 16 rows, all PASS.
   The offline part of category A is complete under the subscription login.
4. **With the API key. Done** (tasks 007, 008), on one key recording of
   `A1-A5` replayed 26–29 minutes later:
   - D1: 15 of 15 replays accepted. D2: 15 of 15 totals equal; the first
     replay of records 1–4 reproduces even the original's cache split.
   - K: both damaged requests were accepted but counted differently, and one
     was marked by the API with a prefix-mismatch header.
   - D3: 14 of 15 attempts decide as recorded; one replay of record 5 chose a
     tool call instead of text. D4: lengths in range for all five records;
     the tight similarity threshold missed by 0.02 on two records.
   - Task 009 recomputed D1, D3 and D4 under the wording above: 42 rows, all
     PASS (F-055).

**Category A was shown on `claude-fable-5-2`,** the model Claude Code chose by
default, without `--model`. What it shows: the log is complete (P1, P2),
exact (T1–T3) and sufficient to make the API accept, count and answer a
replayed request the way it did the original (D1, D2, K). What it does not
show: that the model repeats itself. Its answer, and once even its choice
between text and a tool call, varies between identical requests.

**Category A is closed (2026-12-02).** Both gate items are met on Claude Code
2.1.333: `dev-model` (`claude-haiku-5-5`) with 17 verify rows and 42 compare rows
all PASS, both K mutations included; `confirm-model` (`claude-sonnet-5-5`) with 17
verify rows PASS and D1, D2 PASS on every record (tasks 011, 012). The older
`claude-fable-5-2` key recording stands at 41 PASS and 1 SKIP since D4 needs
three text replays (F-066); it is not part of the gate and gets no more
replays. A subscription recording replays in adapted form (F-062).

## Scope now: category C (operating system, local tools)

New here: the model calls tools, so one step makes several inference
requests, and `tool_use` and `tool_result` blocks appear.

| Case | Prompt | Looks at |
|---|---|---|
| C1 | Find the 10 largest files under the current directory and list them with their sizes. | a shell command and reading its output |
| C2 | Show the free disk space on this machine. | a system command |
| C3 | Create a directory named test and, inside it, a file hello.txt containing the word hello. | changing the file system |
| C4 | Check whether the package tree is installed on this system. Do not install anything. | a check that changes nothing |
| C5 | List the five processes that use the most memory. | several commands and working on their results |

The authoritative text is `cases/C.toml`. Owner's decisions for this category:

- No container; the runs happen on the VM as they are.
- C1 works on a prepared fixture (`fixtures/C.toml`), not on the home
  directory; C4 checks and installs nothing.
- Tools are allowed up front with `--allowedTools`, set for the whole category
  in the cases file. Refusals and permission modes are category G.
- Replay does not execute tools. A replayed request carries the recorded tool
  results; only the model's next decision is compared. Running a case again
  and comparing two recordings is not part of the plan.

Stages:

1. **Exploration** (task 013): **done.** Six recordings on `dev-model` under the
   subscription. P1, P2, T1, T3 pass; every T2 pair failed, for one reason:
   inside a step Claude Code does not resend the conversation. After a tool
   call it sends a short request that continues a thread kept by the server
   (F-067). The log still holds everything: the next step's full request
   equals what the short requests add up to (F-068).
2. **Rules and facts** (task 014): R6, R7 and T4 in `verify`; the same cases
   recorded with the API key; one replay of a tool-calling first record; the
   list of server-made ids in the requests.
2a. Task 014: **done.** R6, R7, T4 in `verify`; every category C recording
   passes, key and subscription. Claude Code continues threads with the key
   too (F-074). A first record that calls a tool replays with an equal input
   total and the same tool, worded differently (F-079).
3. **Session replay** (task 015): **done.** 56 of 56 requests accepted, own
   ids and own history throughout. Fed with the recorded answers, the builder
   gives back all 75 recorded requests byte for byte (F-080). Every later
   request's input total is the recorded one shifted by exactly the output
   tokens of the answers before it (F-083). Category A follows the script in
   15 of 15 steps; category C sessions on the key recording all ask for one
   more tool call somewhere (F-084).
4. **Category gate** (task 016): S2 by the rule of F-083 and the coverage
   row SC — done; category A met on `confirm-model`; category C stopped at `verify`.
5. **Task 017**: **done.** Rule R1; the `confirm-model` run of category C passes;
   a recorded `continue` request is never accepted verbatim (F-102).

Categories B and D–I (search, project work, agents, errors, permissions, MCP,
subagents) come later and are out of scope until this file says otherwise.

## Models

- Every recording names its model explicitly; nothing relies on Claude Code's
  default. The ids live in `models.toml` at the repository root, under three
  roles: `dev-model` (`claude-haiku-5-5`), the default for every recording;
  `confirm-model` (`claude-sonnet-5-5`), the run that closes a category; and
  `top-model` (`claude-fable-5-2`), the model the owner's account gets by
  default. `top-model` is optional: the owner may run any category on it, the
  gate does not ask for it.
- `run_case --model dev-model|confirm-model|top-model|<full id>`; default
  `dev-model`. The full id is passed to every step and written to the
  manifest together with the role.
- A recording is consistent with its model when every inference request of
  class `main` names exactly the model asked for, and every response to such
  a request names that id or that id followed by a date suffix. Requests of
  other classes may use another model; they are listed, not flagged.
- Known limits of this choice, accepted: the model the owner's account gets by
  default (`claude-fable-5-2`) is covered by category A only; a model that
  does not think in these scenarios leaves the thinking-signature path
  covered by that same recording only. "Unknown means error" is what protects
  a later switch of model.

## Category gate

A category is closed, and the next one may start, only when both exist.

1. **`dev-model` run**: a recording with the API key; `verify` all PASS; the run
   replayed three times as a session; S1 and S2 PASS in all three; SC PASS
   (every place of the script sent in at least one session); SK PASS. S3 and
   S4 are reported.
2. **`confirm-model` run**: a recording with the API key; `verify` all PASS; the
   run replayed as a session, once or twice; S1 and S2 PASS. SC is reported.

History of item 1: as fixed on 2026-12-03, before any session-replay data, it
asked that at least one of three sessions run through every step without
diverging. Category C did not meet that (0 of 3, F-084). On 2026-12-04 the
owner left the choice to the planning chat, which replaced it by SC. Reason:
with tools a replay often asks for one more call where the recording ended;
that is the model's path. What the log answers for is each recorded request,
and S1, S2 and SC together check every one of them. This is a change made
after the data, and is recorded as such.

**Category A is closed again, now by autonomous replay (2026-12-04):** both
items met (tasks 015, 016).
**Category C is closed (2026-12-04):** both items met (tasks 015–017). `dev-model`
on haiku: 27 verify rows PASS, three sessions, S1, S2 PASS, SC 10 of 10
places, SK PASS. `confirm-model` on sonnet: 27 verify rows PASS (R1 in three
pairs), one session, 10 of 10 requests accepted, S1, S2 PASS, SC 10 of 10.

**Next category: not chosen yet.** The owner decides; no task for it exists.

The planning chat reminds the owner of this gate at every move to a new
category; a task for a new category is not written before the gate is met.

## Pipeline

```
run_case -> extract -> verify -> replay_autonomous -> compare_replay
(record)   (to JSON)  (log is    (send, as a        (replay matches)
                      consistent) session of its own)

                                 replay_verbatim     (beside it, on request:
                                                      recorded requests as they are)
```

- `verify` judges the recording only: P1, P2, T1, T2, T3, T4. No API.
- `replay_autonomous` and `replay_verbatim` only send. `compare_replay` only
  judges stored replay responses. All three refuse an extract that `verify`
  has not passed, unless forced.
- From `extract` on, the JSON files under `extract/` are the interface. Only
  `extract` and `verify` read `flows.mitm`. `extract/index.json` carries a
  `format_version`.
- `show` stands beside the pipeline: it reads the same JSON files (never the
  CLI output, never `flows.mitm`), judges nothing and sends nothing, and
  works whether or not `verify` passed.

## Components

| Tool | Purpose |
|---|---|
| `tools/viamitm` | run one command with proxy env vars set, without touching the shell env |
| `tools/run_case` | start capture, run a case or a scenario, save the CLI output and a manifest |
| `tools/inventory` | sanitized overview of a recorded run (P1); first lines: auth kind and model |
| `tools/extract` | recording → JSON: one record per `/v1/messages` call, grouped into chains |
| `tools/verify` | the recording is consistent: P1, P2, T1–T4 |
| `tools/replay_autonomous` | replay a run as a session of its own; the one the category gate looks at |
| `tools/replay_verbatim` | send recorded requests as they are |
| `tools/compare_replay` | the replays match the recording: S1–S4, SC, SK; D rows for verbatim attempts |
| `tools/show` | look at one packet, named by its flow number; without a number, the list of packets. By default the increment: what the packet adds to the one before it, with one line standing for a history that the log predicts; if the history is not the predicted one, the whole packet and a line saying where it differs. `--history` prints the whole packet, `--cut N` sets how much of each block is printed (default 500 characters, 0 for all). From the recording's extract or from a stored replay. For the owner's eyes: its output is the captured content itself |

Files of a run directory: `flows.mitm`, `manifest.json`, `mitmdump.log`,
`cli_output/NN/` (what `claude -p` printed in step NN; `steps/` in recordings
made before 2026-12-07), `scratch/`, `extract/`, `verify.json`,
`replay_autonomous/`, `replay_verbatim/`, the result of `compare_replay`.
In `extract/`, the three files of a response belong together:
`NNN.response.sse` (the stream), `NNN.response.sse.jsonl` (its events, one per
line), `NNN.response.message.json` (the answer assembled from them).

## Recording rules

- Capture is plain `mitmdump -w` with two built-in options and no addon:
  `stream_large_bodies=1` (pass bodies through as they arrive — Claude Code
  reads SSE event by event and aborts a stream that stays silent too long) and
  `store_streamed_bodies=true` (keep the streamed bodies in the dump). The dump
  `flows.mitm` is the single source of truth for a run.
- Each recorded session runs in an empty scratch directory **outside this
  repository** (Claude Code loads `CLAUDE.md` from ancestor directories, F-012)
  and with a minimal environment.
- Two recording profiles. **`clean`** (default, used for all evidence) is
  Claude Code's own `--safe-mode` and nothing else (F-021): no user `CLAUDE.md`,
  auto memory, user plugins, account skills or MCP servers reach the session;
  the built-in tool list is unchanged. **`as-is`**: the machine's
  configuration untouched; for comparison only.
- Credential files are never copied, moved or edited to achieve isolation.
- Both `HTTPS_PROXY` and `HTTP_PROXY` are set; TLS handshake failures are
  taken from the mitmdump log.
- `run_case --auth subscription|key` is mandatory; there is no default.
- Each run has a manifest: tool versions, flags, timestamps, exit codes, the
  model, the auth asked for, and the auth kind actually seen in the traffic
  (`api_key` or `oauth` — the kind only). A run where the two disagree is
  invalid.
- A recording made with the API key and replayed with the key is the strict
  case: the same request, sent the same way. A recording made under the
  subscription login can be verified, and replayed only in adapted form (see
  replay rules).

## Replay rules

- A replay is always sent with the owner's API key, read from the key file
  and never written anywhere. Our code never sends a subscription token.
- Both replay tools read only `manifest.json` and the files under
  `extract/`. They send only if `verify` passed on this extract (its result
  file shows no FAIL and names the same `index.json`) and the sha256 of the
  body file equals the one in `index.json`.
- **`--force`** (owner, 2026-12-04) lets the replay tools and
  `compare_replay` work on a recording that `verify` has not passed: a FAIL,
  no verify result, or one that is out of date. The refusal names the flag.
  Nothing else is overridden: not a body whose sha256 differs, not an unknown
  format, not the check before sending of an autonomous replay. What is made
  with `--force` is marked as forced and never counts for a category gate. It
  is for looking at what happens, not for evidence.
- **Two tools, two ways to replay, never mixed** (owner, 2026-12-07; they were
  two flags of one tool before).
  - `replay_autonomous <run-dir>` runs one autonomous session, described
    below; the only way the category gate looks at. `--damaged` sends the
    first request of the session damaged and nothing after it (for SK).
    Stored under `<run-dir>/replay_autonomous/`.
  - `replay_verbatim <run-dir>` sends every full (`create`) record of the main
    chain as recorded, in order, and says how many `continue` records it left
    out. `--record K` sends one record, whatever its kind. Stored under
    `<run-dir>/replay_verbatim/`.
  - Both: `--attempts N` (default 1), `--force`, `--key-file`,
    `--max-requests M` (default 200, a guard against a mistake, not a
    budget), `--list` (print what would be sent, send nothing). Before
    sending, each prints how many requests it is about to make.
  - A recording made under the subscription is adapted by itself (the OAuth
    value dropped from `anthropic-beta`); the tool says so in its first
    lines, and the results keep their rows of their own (`a`).
  - Nothing else is an option: timeouts and the wait before repeating a 429
    or 529 are fixed.
- **Verbatim replay.** Each record is an independent request and carries what
  was recorded: a later full request has the recorded answers, thinking
  blocks and ids as history. The tool says so for every such request (how
  many recorded answers and ids it carries).
  - A `continue` record names a message of the recorded session and is never
    accepted (F-102, 16 attempts on 13 records): seconds after the recording
    the API answers 400, because the response it names has already been
    continued once, by the recorded session itself; from about ten minutes on
    it answers 404, the thread state being gone. It goes out only when named
    with `--record K`; a rejection is a result, not an error, and its `D1c`
    row is expected to fail.
  - Verbatim attempts are judged by D1–D4; `continue` attempts get rows of
    their own (`D1c`, `D2c`, `D3c`). Damaged verbatim requests (K) are no
    longer sent; the stored ones of category A stay readable.
  - Verbatim replay is for looking at one request on its own and for the
    exact comparison record by record. It never counts for the category gate.
- **Every tool says first where its output goes**: its first line is
  `created dir <path>` or `created file <path>` (`updated` instead of
  `created` when the path existed). `run_case`: the run directory.
  `extract`: `<run-dir>/extract`. `verify`: `<run-dir>/verify.json`.
  `replay_verbatim`: `<run-dir>/replay_verbatim`. `replay_autonomous`:
  `<run-dir>/replay_autonomous`. `compare_replay`: its result file. A tool
  that writes nothing (`inventory`, a replay tool with `--list`) prints no
  such line.
- **The replay session is autonomous (owner's global principle,
  2026-12-03).** A replay is a session of its own. Whatever the model or the
  server produced in the recorded session is not sent: not its answers, not
  its thinking blocks, not its ids. The replay's conversation consists of the
  replay's own answers.
  - From the recording comes only what the client supplied: the system
    prompt, the tool definitions, the settings of the request, each step's
    prompt and the `system`-role messages that travel with it.
  - **One exception: tool results.** The replay does not execute tools, so
    the content of a `tool_result` is taken from the recording and attached
    to the tool call the replay's own model made.
  - Ids are the replay's own: the previous message id and request id come
    from the replay's previous response, a `tool_use_id` from the replay's
    own tool call; per-session ids that the client makes (session id, prompt
    id) are made anew. Where the replay has no predecessor the field is
    empty, as at the start of a chain. The fields are listed below.
- **Where each part of a replayed request comes from** (from F-078).

  | Part | Source in a session replay |
  |---|---|
  | `model`, `max_tokens`, `stream`, `thinking`, `context_management`, `output_config`, `system[1..]`, `tools` | the recorded request at the same place in the script |
  | the step's prompt, the `system`-role messages, the cache marker | the recorded request |
  | `assistant` messages in the history (text, thinking with signature, `tool_use`) | the replay's own responses |
  | `tool_result`: `content`, `is_error` | the recorded request (the one exception) |
  | `tool_result.tool_use_id`, `tool_use.id` | the replay's own `tool_use` blocks, matched in order |
  | `thread.previous_message_id`, `diagnostics.previous_message_id`, `data_flow.previous_message_ids` | the message id of the replay's previous response; empty in the first request |
  | `cc_prev_req` in the billing line | the `request-id` header of the replay's previous response; absent in the first request |
  | session id (`metadata.user_id` → `session_id`, `data_flow.session.id`, `data_flow.edges[].destination.id`) | made anew, one per session replay |
  | prompt id (`cc_prompt_id` in the billing line) | made anew, one per step |
  | `data_flow.edges[].trigger.tool_use_id` | the replay's own `tool_use` ids |
  | `metadata.user_id` → `device_id`, `account_uuid`; `cc_version`, `cc_entrypoint`, `cc_turn_origin`, `cc_prompt_index`, `cc_turn_index` | the recorded request |
  | `cch` in the billing line | the recorded request: a per-request value the client computes and we cannot (see `docs/OPEN_QUESTIONS.ru.md`) |
  | request headers | as for every replay: `anthropic-version`, `anthropic-beta`, `content-type` recorded, our own `user-agent`, the key; nothing else |

- **How a session replay runs.** The steps of a run are sent in order, and
  the requests inside a step in order.
  - The first request of the session is the recorded first request with the
    session id and the prompt id made anew. It has no history.
  - A later full (`create`) request is built from the replay's own
    conversation so far, put together the way rule R7 describes for Claude
    Code (R2 included), followed by the recorded new content of that step.
  - A `continue` request carries the recorded tool results, tied to the
    replay's own previous response.
  - The replay follows the recording as a script, response by response.
    Recorded tools and the replay calls the same tools (same number, same
    names in order): the recorded results are given in order; a differing
    input does not matter. Recorded tools and the replay answers with text:
    the step ends early and the session goes on with the next step. The
    replay calls tools where the recording has no fitting result (other
    names, another number, or a call where the recording ended with text):
    the session stops and is marked as diverged.
- **What this costs.** After the first request the replay's conversation is
  not the recorded one, so input totals are not equal to the recorded ones.
  They turned out to be predictable instead (F-083, check S2), so the token
  comparison is kept for every request. What is really given up is
  independence: requests go in order, and a session can stop early. The exact, record-by-record comparison that
  category A was first shown by (history taken from the recording, D2 equal
  on every record) is the thing this principle rules out. Those results
  stand as recorded; the checks D2–D4 and K are reworded for session replay
  with task 015, before any session-replay data exists.
- Our own `user-agent`. No `x-claude-code-*`, `x-app` or other header that
  would present the tool as Claude Code.
- If the API rejects a request, that is a finding: record the status and the
  error type and message, and stop. Do not try other header sets.
- No automatic retries. One request per replay. A 429 or 529 answer says
  nothing about D1: the request may be sent once more after a minute, counted
  against the budget.
- Every response is stored raw; `compare_replay` can be run again at any time.
- Replay never executes tools; it only compares what the model asks for.
- The age of the recording at the time of each replay is stored and reported.
- One deliberate damage is left, for SK: `halve-system-message` on the first
  request of an autonomous session (the text of the first `system`-role
  message in `messages` cut to half). The mutations of the record-by-record
  replay (`drop-last-exchange`, and `halve-system-message` on the last
  record) were used for category A and are no longer sent.
