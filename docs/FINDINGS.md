# Findings

Owner of this file: implementing agent.

Observed facts about how Claude Code talks to the API. Facts only — no guesses.
Structure and counts only — no captured content, no identifiers, no credentials
(see `CLAUDE.md`).

Entry format:

```
## F-NNN — <one-line statement of the fact>
- Observed: <date>, Claude Code <version>, auth kind <api_key|oauth>
- Evidence: logs/<run-id>/<file>  (local path; logs are not in git)
- Detail: <2–5 lines>
- Affects: <which check in docs/PLAN.md, if any>
```

## Expected from documentation — to be confirmed or refuted by observation

Source: https://code.claude.com/docs/en/llm-gateway-protocol

- E-1. Inference requests go to `POST /v1/messages?beta=true`; token counting
  may use `/v1/messages/count_tokens`.
- E-2. Requests carry `x-claude-code-session-id`; subagent requests also carry
  `x-claude-code-agent-id`.
- E-3. On a direct connection to the Anthropic API, requests carry
  `x-claude-code-request-class` (`main`, `subagent`, `workflow`, `compaction`,
  `auxiliary`).
- E-4. Claude Code puts `cache_control` markers on `system` blocks and on
  `messages` entries.
- E-5. The first `system` block is a short attribution block (client version
  plus a fingerprint).
- E-6. With a subscription login, `anthropic-beta` carries an extra OAuth value.

When an expectation is confirmed or refuted, add a normal `F-NNN` entry that
refers to it (for example "confirms E-3").

## Observed

All entries below come from case A1 (`claude -p "Say hello."`, one step).
Class names in backticks are the labels used by `tools/inventory`. Since task 003
`GET /api/directory/server-urls` has its own class `mcp_directory`; entries written
before that count it under `mcp_registry`. The two 2026-11-27 recordings cited as
evidence are no longer on disk.

## F-001 — One A1 run produces 16 HTTP requests to 4 hosts; exactly one is inference
- Observed: 2026-11-27, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261127T144857Z-A1/flows.mitm (same counts in logs/20261127T144452Z-A1)
- Detail: `api.anthropic.com` 10: `inference` 1 (`POST /v1/messages`), `telemetry` 2
  (`POST /api/event_logging/v2/batch`), `feature_flags` 1 (`POST /api/eval/sdk-<key>`),
  `client_config` 2 (`GET /api/claude_cli/bootstrap`, `GET /api/claude_code_penguin_mode`),
  `plugin_registry` 2 (`GET /api/oauth/organizations/<uuid>/plugins/list-plugins`, `.../marketplaces`),
  `mcp_registry` 2 (`GET /v1/mcp_servers`, `GET /api/directory/server-urls`).
  `mcp-proxy.anthropic.com` 2 (`POST /v1/mcp/<id>`, SSE responses). `api.githubcopilot.com` 3
  (`/mcp/`, all answered 400). `http-intake.logs.us5.datadoghq.com` 1 (`POST /api/v2/logs`).
  No `count_tokens` request. All requests are HTTP/1.1.
- Affects: P1

## F-002 — The single inference request is `POST /v1/messages?beta=true` with request class `main` (confirms E-1, E-3)
- Observed: 2026-11-27, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261127T144857Z-A1/flows.mitm
- Detail: model `claude-fable-5-2`, `stream: true`, `x-claude-code-request-class: main`,
  `anthropic-version: 2023-06-01`. No auxiliary or second inference request in a
  one-prompt `-p` run. Request body about 70 kB.
- Affects: P1, P2, D1

## F-003 — `x-claude-code-*` request headers on the inference request (confirms E-2 for the session id)
- Observed: 2026-11-27, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261127T144857Z-A1/flows.mitm
- Detail: `x-claude-code-prompt-id`, `x-claude-code-request-class`,
  `x-claude-code-sandy-plover`, `x-claude-code-session-id`. No `x-claude-code-agent-id`
  (no subagents in A1). Other request-scoped headers on the same request:
  `x-claude-1p-request-class`, `anthropic-dispatch-id`, `x-client-request-id`, `x-app`,
  `x-stainless-*`. `x-claude-code-session-id` is also sent to `mcp-proxy.anthropic.com`;
  no other non-inference request carries an `x-claude-code-*` header.
- Affects: chain grouping (DECISIONS), T2

## F-004 — Auth kind is oauth; `anthropic-beta` carries `oauth-2025-04-20` (consistent with E-6)
- Observed: 2026-11-27, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261127T144857Z-A1/flows.mitm, manifest.json
- Detail: inference `anthropic-beta` has 18 values:
  `claude-code-20250219,oauth-2025-04-20,interleaved-thinking-2025-05-14,context-management-2025-06-27,prompt-caching-scope-2026-01-05,per-turn-control-2026-07-01,mid-conversation-tool-changes-2026-07-01,inline-tools-2026-09-15,advisor-tool-2026-03-01,thinking-token-count-2026-05-13,advanced-tool-use-2025-11-20,mid-conversation-system-clear-at-2026-08-21,effort-2025-11-24,thinking-binding-controls-2026-08-01,thinking-display-updates-2026-08-18,extended-cache-ttl-2025-04-11,cache-diagnosis-2026-04-07,message-threads-2026-08-12`.
  `feature_flags`, `client_config` and `telemetry` requests to `api.anthropic.com` send
  `anthropic-beta: oauth-2025-04-20` alone. Whether the value is absent with an API
  key is not observed yet.
- Affects: D1 (replay header filter)

## F-005 — Top-level keys of the inference request body; `thinking` is present
- Observed: 2026-11-27, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261127T144857Z-A1/flows.mitm
- Detail: keys in order: `model messages system tools metadata max_tokens thinking
  context_management data_flow output_config thread diagnostics stream`.
  `thinking` is `{"type": "adaptive", "display": "updates"}`. `system` has 4 blocks,
  `messages` 2 entries, `tools` 12 entries (2 with `defer_loading`, one of type
  `advisor_20260301`). `metadata` has the single key `user_id`.
- Affects: T2, D1, D2

## F-006 — `cache_control` markers are on system blocks 3 and 4 and on the last block of the last message (confirms E-4; consistent with E-5)
- Observed: 2026-11-27, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261127T144857Z-A1/flows.mitm
- Detail: system block 3: `{"type": "ephemeral", "ttl": "1h", "scope": "global"}`; system
  block 4 and the last content block of the last message: `{"type": "ephemeral", "ttl": "1h"}`.
  No marker on `tools` entries. System block 1 is short (under 200 characters), has no
  marker and contains the client version string; a fingerprint was not verified.
- Affects: T2 normalization, D2

## F-007 — `messages` contains a message with role `system` and content blocks of type `tool_addition`
- Observed: 2026-11-27, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261127T144857Z-A1/flows.mitm
- Detail: `messages` is [`user`: 4 `text` blocks; `system`: 1 `text` block and 3
  `tool_addition` blocks]. A `tool_addition` block has the keys `type`, `tool` and
  optionally `cache_control`. So the role set is not just user/assistant and the
  request-side block types are not just text/tool_use/tool_result.
- Affects: T2, D1, known-type lists of `tools/extract`

## F-008 — The inference response is a gzip-encoded SSE stream; other responses are br-encoded or plain
- Observed: 2026-11-27, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261130T100743Z-A1/flows.mitm (same in the 2026-11-27 recordings)
- Detail: inference response: `content-type: text/event-stream; charset=utf-8`,
  `content-encoding: gzip`, 760 body bytes (763 and 823 in the earlier runs). The
  stored body is therefore compressed and must be decompressed before parsing.
  JSON responses of `api.anthropic.com` are `br`-encoded, one (`model_selector`) is
  gzip; the MCP SSE responses are not encoded.
- Affects: T1, T3

## F-009 — SSE event, block and delta types seen in A1
- Observed: 2026-11-27, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261130T100743Z-A1/flows.mitm (same in the 2026-11-27 recordings)
- Detail: events `message_start` 1, `content_block_start` 1, `content_block_delta` 2–5,
  `content_block_stop` 1, `message_delta` 1, `message_stop` 1, `ping` 1. One content
  block of type `text`, deltas of type `text_delta` only; no thinking block although
  `thinking` is adaptive. `stop_reason` is `end_turn`.
- Affects: T1, T3

## F-010 — CLI message id is in the SSE stream; CLI per-message usage equals `message_start` usage, CLI result usage equals final SSE usage
- Observed: 2026-11-27, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261130T100743Z-A1/steps/01/stdout.jsonl, flows.mitm (same result in all recordings)
- Detail: the one `assistant` event's `message.id` equals the id in SSE `message_start`.
  Its `usage` equals the usage in `message_start` (`output_tokens` 4), not the final
  one (`output_tokens` 13 from `message_delta`). The `result` event's usage equals the
  final SSE usage in all four fields (input 2, cache creation 14243, cache read 9444,
  output 13).
- Affects: P2 (compare per-message usage on input-side fields or against `message_start`)

## F-011 — `stream-json` event types in A1: `system/init`, `assistant`, `rate_limit_event`, `result/success`
- Observed: 2026-11-27, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261127T144857Z-A1/steps/01/stdout.jsonl
- Detail: one of each. No retry event, `is_error` false, `num_turns` 1, stderr empty;
  on the wire a single inference request, answered 200, stream ended cleanly.
- Affects: P2

## F-012 — Claude Code loads `CLAUDE.md` from the ancestors of its working directory
- Observed: 2026-11-27, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261127T144452Z-A1 (working directory inside this repo) vs logs/20261127T144857Z-A1 (outside)
- Detail: with the working directory at `logs/<run-id>/scratch`, text of this repo's
  `CLAUDE.md` is in the inference request body; with a directory outside the repo it
  is not. Request body 75,505 vs 70,444 bytes, `cache_creation_input_tokens` 16,117 vs
  14,243. An empty directory inside the repo does not isolate the session.
- Affects: recording rules in PLAN, D2

## F-013 — User-level configuration reaches the recorded session through `HOME`
- Observed: 2026-11-27, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261127T144857Z-A1/flows.mitm, steps/01/stdout.jsonl
- Detail: with only `HOME` and `PATH` kept, text of the user-level `CLAUDE.md` is in the
  inference request body; `system/init` lists 3 MCP servers and 5 plugins; 9 of the 16
  requests are `plugin_registry`, `mcp_registry` or `mcp` traffic. The `mcp` hosts
  depend on the user's configuration, not on Claude Code itself.
- Affects: recording rules in PLAN, P1

## F-014 — A telemetry request is cut off when the CLI exits
- Observed: 2026-11-27, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261127T144857Z-A1/flows.mitm (same in logs/20261127T144452Z-A1)
- Detail: the `POST /api/v2/logs` request to the Datadog intake is fully sent (about
  72 kB) but the flow ends with "Client disconnected" and has no response. A complete
  log can therefore contain response-less flows of class `telemetry`.
- Affects: P1

Entries from here on: capture without an addon (task 002), mitmproxy 12.3.1 with
`stream_large_bodies=1` and `store_streamed_bodies=true`.

## F-015 — `stream_large_bodies=1` streams request bodies too, and the stored request body is complete
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261130T100743Z-A1/mitmdump.log, flows.mitm; offline: tests/test_capture.py
- Detail: the proxy log has "Streaming request to <host>." for all 9 requests that
  have a body and "Streaming response from <host>." for all 21 responses. The stored
  inference request body is 70,444 bytes, equal to its `content-length`, valid JSON,
  and the same size as in the last task 001 recording. Offline, a 100 kB random
  request body is stored byte-for-byte.
- Affects: T1

## F-016 — A streamed response body is stored as received (gzip); mitmdump decodes it only when showing it
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261130T100743Z-A1/flows.mitm
- Detail: the stored inference response is 760 bytes of gzip, complete to its
  end-of-stream marker, 1,746 bytes after decompression, last event `message_stop`.
  `mitmdump -nr --flow-detail N`: 0 prints nothing; 1 the request line, status and
  stored size; 2 adds headers (the auth header value included); 3 adds bodies,
  decompressed and pretty-printed, cut at a line limit with "(cut off)"; 4 the same
  without the cut. mitmweb shows the body decompressed as well. Without
  `store_streamed_bodies` level 1 printed "(content missing)" (task 001).
- Affects: T1

## F-017 — mitmproxy's gzip decoder returns partial data for a truncated stream instead of failing
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth
- Evidence: tests/test_inventory.py (synthetic)
- Detail: `mitmproxy.net.encoding.decode` applied to a gzip body with its last 20
  bytes removed returns the decodable prefix and raises nothing. A check that a
  stream "decompresses without error" needs a strict decoder; `tools/inventory`
  uses zlib directly and requires the end-of-stream marker and no trailing bytes.
- Affects: T1

## F-018 — What mitmdump logs for a TLS handshake failure
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth
- Evidence: tests/test_capture.py (provoked offline); none in any A1 recording
- Detail: client rejects the CA: "Client TLS handshake failed. The client does not
  trust the proxy's certificate for <host> (<alert name>)". Client hangs up during
  the handshake: "Client TLS handshake failed. The client disconnected during the
  handshake. If this happens consistently for <host>:<port>, this may indicate that
  the client does not trust the proxy's certificate." Each log record starts with
  `[time]` and usually `[client address]`. Written to a file, the log has no level
  markers, so a warning cannot be told from an info line by level.
- Affects: P1

## F-019 — The set of non-inference requests differs from run to run: 22 requests in one run, 16 in the next
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261130T100743Z-A1 (22 flows, 10:07 UTC) vs logs/manual (16 flows, 10:11 UTC) and both 2026-11-27 recordings (16)
- Detail: the 10:07 run made 6 extra `GET` requests to `api.anthropic.com`:
  `/api/oauth/profile`, `/api/oauth/account/settings`,
  `/api/oauth/organizations/<uuid>/referral/eligibility` (class `account`);
  `/api/claude_code_grove`, `/api/organizations/<uuid>/model_selector/cc`
  (`client_config`); `/api/oauth/organizations/<uuid>/skills/list-skills`
  (`skill_registry`). The run four minutes later made none of them. The inference
  request differs between these runs only by the length of the working directory
  name it contains (70,444 and 70,418 bytes).
- Affects: P1 (the class table has to cover requests that appear only in some runs)

## F-020 — Apart from F-019, the addon-free recording does not differ from the task 001 recording
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261130T100743Z-A1, logs/manual vs logs/20261127T144857Z-A1
- Detail: same inference request size, header names and `anthropic-beta` value; same
  SSE event types; same relation between CLI and SSE ids and usage (F-010); the
  Datadog request is again cut off at exit (F-014). All requests are `https`, so
  setting `HTTP_PROXY` caught nothing new. The proxy log now has a "Streaming ..."
  line for almost every body, not only for SSE responses.
- Affects: P1, T1

Entries from here on: recording profiles (task 003). `clean` is logs/20261130T112004Z-A1,
`as-is` is logs/20261130T112805Z-A1, recorded eight minutes apart.

## F-021 — The `clean` profile is the single flag `--safe-mode`; no environment variable is needed
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261130T112004Z-A1 vs logs/20261130T112805Z-A1: manifest.json, steps/01/stdout.jsonl, flows.mitm
- Detail: with `--safe-mode` the `system/init` event lists 0 MCP servers (3 without),
  4 plugins, all with source `@builtin` (5 without: the same 4 plus one user plugin),
  18 skills (31 without: the 13 skills of the account are gone), 24 tools (32 without:
  the 8 MCP tools are gone), no memory path, 5 agents (6 without). The user-level
  `CLAUDE.md` text and the auto-memory text are absent from the inference request.
  No `mcp`, `mcp_registry`, `plugin_registry` or `skill_registry` request is made. The
  subscription login keeps working; no file under the user's configuration was
  touched. Nothing in the request mentions safe mode.
- Affects: recording rules in PLAN, P1

## F-022 — `clean` vs `as-is` for A1: 11 vs 16 requests, 50 kB vs 70 kB request body, about half the cache-creation tokens
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261130T112004Z-A1 vs logs/20261130T112805Z-A1
- Detail: requests per class, clean / as-is: `inference` 1/1, `telemetry` 3/3,
  `feature_flags` 1/1, `mcp_directory` 1/1, `client_config` 4/2, `account` 1/0, `mcp` 0/5,
  `mcp_registry` 0/1, `plugin_registry` 0/2 (the extra `client_config` and `account`
  requests are of the kind that varies between runs, F-019). Inference request body
  50,185 / 70,444 bytes. `system`: 4 blocks in both, the first three identical in size,
  the fourth 8,368 / 10,470 characters. `messages`: 2 entries in both; the `user`
  message has 3 / 4 text blocks; the `system`-role message is one text block of 12,322
  characters / one of 26,431 plus 3 `tool_addition` blocks. `tools`: 12 entries with
  the same names in both. Input-side usage: `input_tokens` 2 / 2,
  `cache_creation_input_tokens` 7,365 / 14,243, `cache_read_input_tokens` 9,444 / 9,444.
- Affects: D2, T2

## F-023 — Non-inference classes that remain under `clean`
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261130T112004Z-A1/flows.mitm
- Detail: `client_config`, `feature_flags`, `telemetry` (including the Datadog request
  cut off at exit), `account` (`/api/oauth/account/settings`) and `mcp_directory`:
  `GET /api/directory/server-urls` is still requested although no MCP server is
  configured; it carries no auth header. All of them go to `api.anthropic.com` except
  the Datadog intake.
- Affects: P1

## F-024 — What the assembler and verify had to allow for in the stream and the CLI output
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth
- Evidence: logs/20261130T112004Z-A1/flows.mitm, steps/01/stdout.jsonl
- Detail: (1) `data:` JSON is padded with spaces before its closing brace in 7 of 8
  events, so events must be parsed, not compared as text. (2) `message_start.message`
  has more keys than id/model/role/content/usage (`container`, `context_management`,
  `diagnostics`, `input_transformations`, `stop_details`). (3) `message_delta.delta`
  carries `stop_reason`, `stop_sequence`, `stop_details`, `container`; its `usage`
  repeats all four token counts and adds `iterations` and `output_tokens_details`.
  (4) `usage` in `message_start` holds a nested object and strings (`cache_creation`,
  `service_tier`, `inference_geo`, `speed`), so P2 compares the four integer token
  fields only. (5) The CLI `result` string equals the concatenated `text_delta`s
  exactly; T3 needed no normalization.
- Affects: P2, T1, T3

Entries from here on: scenario A1-A2 (task 005), two runs ten minutes apart:
logs/20261130T115546Z-A1-A2 and logs/20261130T120525Z-A1-A2. "Request 1 / response 1" is the inference
call of step 1, "request 2" that of step 2 (started with `--resume`). Both runs
agree on everything below unless a second number is given.

## F-025 — Each step of A1-A2 makes exactly one inference request, class `main`; `--resume` adds no auxiliary inference request
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth, profile clean
- Evidence: logs/20261130T115546Z-A1-A2, logs/20261130T120525Z-A1-A2: flows.mitm, extract/index.json
- Detail: run 1 has 16 flows (7 in step 1, 9 in step 2), run 2 has 26 (8 and 18). In
  each step one `POST /v1/messages?beta=true` with `x-claude-code-request-class: main`;
  no title, summary or compaction request. Every step is a new process and repeats
  the start-up requests (`feature_flags`, `mcp_directory`, `client_config`, `telemetry`);
  step 2 fetches `/api/claude_cli/bootstrap` three times instead of once.
- Affects: P1, P2

## F-026 — The session id survives `--resume`; the chain key of stage 1 is stable
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth, profile clean
- Evidence: logs/20261130T115546Z-A1-A2, logs/20261130T120525Z-A1-A2: steps/*/stdout.jsonl, flows.mitm
- Detail: the CLI `session_id` of step 2 equals that of step 1, and the
  `x-claude-code-session-id` header of request 2 equals that of request 1 and the CLI
  value. Request class is `main` in both, no agent id. So (session id, agent id,
  request class) identifies the chain across steps. `x-claude-code-prompt-id` is
  different in each step; all other header names and the `anthropic-beta` value are
  the same. The step given by the manifest's time windows agrees with the step whose
  CLI output lists the message id.
- Affects: chain grouping, T2

## F-027 — `messages` of request 2: the system-role message changes form, the assistant message is echoed exactly, one new user message follows
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth, profile clean
- Evidence: logs/20261130T115546Z-A1-A2, logs/20261130T120525Z-A1-A2: extract/*.request.json, extract/*.message.json
- Detail: request 1: [`user` with 3 text blocks; `system`-role message whose content is
  one text block carrying `cache_control`]. Request 2: [the same `user` message, equal;
  the `system`-role message with the same text as a plain string instead of a
  one-block array, so without `cache_control`; an `assistant` message with only `role`
  and `content`, equal to the message assembled from response 1 (one text block); a
  new `user` message with one text block (the A2 prompt) carrying `cache_control`].
  The only `cache_control` in `messages` is on the last block of the last message in
  both requests. Response 1 has no thinking block, so the echo of thinking and its
  signature is not observed yet.
- Affects: T2 (difference `messages[1].content`: array of 1 -> string; not covered by R1)

## F-028 — Between request 1 and request 2 `tools` and system blocks 2–4 are equal; system block 1 and two bookkeeping keys change
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth, profile clean
- Evidence: logs/20261130T115546Z-A1-A2, logs/20261130T120525Z-A1-A2: extract/*.request.json, flows.mitm
- Detail: `system[0]` is a billing-header line of `name=value;` fields. Equal in both
  requests: `cc_version`, `cc_entrypoint`, `cc_turn_origin`, `cc_prompt_index`. Changed:
  `cch` (5 hex characters), `cc_turn_index` (grows), `cc_prompt_id` (equals the
  `x-claude-code-prompt-id` request header of its own request). Added in request 2:
  `cc_prev_req`, equal to the `request-id` response header of response 1. The block
  grows from 192 to 234 characters. Other top-level keys: `diagnostics.previous_message_id`
  goes from null to the message id of response 1; `data_flow.previous_message_ids` from
  an empty list to a list holding that id. `model`, `max_tokens`, `thinking`, `metadata`,
  `context_management`, `output_config`, `thread`, `stream` are equal. `tools`: 12
  entries, equal.
- Affects: T2 (three differences not covered by R1), D1

## F-029 — R1 was not needed: no `cache_control` difference on an otherwise equal block occurs between request 1 and request 2
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth, profile clean
- Evidence: logs/20261130T115546Z-A1-A2/verify.json, logs/20261130T120525Z-A1-A2/verify.json
- Detail: T2 finds 4 differences in each run (F-027, F-028), all outside R1; R1 applied
  0 times. The marker that request 1 carried disappears together with the block it
  sat on, and the new marker sits in the new tail, which is not compared.
- Affects: T2 allow-list (R1 still "pending observation")

## F-030 — In step 2 the CLI `result` usage and `num_turns` cover that step only; cost and `modelUsage` cover the whole session
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth, profile clean
- Evidence: logs/20261130T115546Z-A1-A2, logs/20261130T120525Z-A1-A2: steps/02/stdout.jsonl vs extract/*.message.json
- Detail: `result.usage` of step 2 equals the final usage of response 2 in all four
  token fields; `num_turns` is 1 in both steps. `modelUsage` of step 2 holds the sums
  over both steps, and `total_cost_usd` grows from 0.072 to 0.176;
  `model_usage_since_last_result` holds the step-2 numbers. Step 2 emits two `assistant`
  events for one message id, one per content block (thinking, text), both with the
  `message_start` usage. The `request_id` of a CLI `assistant` event equals the
  `request-id` response header of that inference call.
- Affects: P2 (per step, on `result.usage`)

## F-031 — Request 2 reads no more cache than request 1 and writes about as much again
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth, profile clean
- Evidence: logs/20261130T115546Z-A1-A2, logs/20261130T120525Z-A1-A2: extract/*.message.json
- Detail: request 1: `input_tokens` 2, `cache_creation_input_tokens` 4,298,
  `cache_read_input_tokens` 12,514. Request 2: 4 / 4,329 (4,330 in run 2) / 12,514. The
  cache-read count is identical, so what request 1 wrote is not read back by request 2.
- Affects: D2, stage 3 (cache behaviour)

## F-032 — Response 2 opens with a thinking block that has an empty text and a signature
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth, profile clean
- Evidence: logs/20261130T115546Z-A1-A2, logs/20261130T120525Z-A1-A2: extract/*.response.events.jsonl
- Detail: block 0 is `thinking` with one `thinking_delta` of empty text and one
  `signature_delta` (signature of 992 characters in run 1); block 1 is the text. The
  request asks for `thinking` with `display: updates`. The CLI shows the same block
  with empty text and the signature. `modelUsage` reports 37 thinking tokens.
- Affects: T2 (echo of this block in a third request), D1

## F-033 — Under `clean` some steps fetch the public plugin directory, from a host not seen before
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth, profile clean
- Evidence: logs/20261130T120525Z-A1-A2/flows.mitm (step 2); absent from logs/20261130T115546Z-A1-A2 and from step 1 of the same run
- Detail: 8 paged `GET api.anthropic.com/api/directory/plugins` (about 900 kB in total)
  and one `GET downloads.claude.ai/claude-code-releases/plugins/claude-plugins-official/latest`
  (40 bytes of text, a different user-agent family). None carries an auth header.
  They are classed `plugin_directory`; `downloads.claude.ai` is a new host.
- Affects: P1

Entries from here on: scenario A1-A5 (task 006), one run of five steps,
logs/20261130T130734Z-A1-A5. "Request k / response k" is the inference call of step k.

## F-034 — With rules R2–R5, T2 passes on every pair recorded so far; each pair uses R2, R3, R4 and R5 once and R1 never
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth, profile clean
- Evidence: logs/20261130T130734Z-A1-A5/verify.json; logs/20261130T115546Z-A1-A2 and logs/20261130T120525Z-A1-A2 re-checked without recording again
- Detail: 4 pairs in A1-A5 and 1 pair in each A1-A2 run: the expected prefix of
  `messages` matches (3, 5, 7, 9 messages), `tools` and system blocks 2–4 are equal, and
  the only differences are the four that R2–R5 describe. Each step again makes one
  inference request of class `main`; 49 flows in all, no auxiliary inference request.
- Affects: T2 (stages 2 and 3)

## F-035 — R1 is still unobserved: the marker never moves on a block that is otherwise equal
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth, profile clean
- Evidence: logs/20261130T130734Z-A1-A5/extract/*.request.json
- Detail: in all five requests the markers sit in the same places: `system` blocks 3
  and 4, no `tools` entry, and in `messages` exactly one, on the last block of the last
  message (the `system`-role message in request 1, the new user prompt afterwards). In
  the next request that message no longer is an array of one marked text block but a
  plain string with the same text: the `system`-role message in pair 1→2, the previous
  user prompt in pairs 2→3, 3→4 and 4→5. That is R2, once per pair. From request 2 on,
  every user prompt except the newest is a string.
- Affects: T2 allow-list (R1 has no observation behind it)

## F-036 — A thinking block is echoed exactly: present, empty text, same signature
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth, profile clean
- Evidence: logs/20261130T130734Z-A1-A5/extract/*.message.json, *.request.json, *.response.events.jsonl
- Detail: response 2 is [thinking, text]: the thinking block has an empty `thinking`
  string and a signature of 996 characters. Request 3 carries the assistant message
  with both blocks, equal to the assembled one, and requests 4 and 5 carry it
  unchanged. The same holds for every assistant message: each echo equals the
  assembled message and never changes in later requests. Response 5 is also
  [thinking, text] (signature of 7,008 characters, 16 `thinking_delta`s); it is the
  last, so its echo is not observed. A `thinking_delta` carries an empty `thinking`
  string and a number `estimated_tokens`.
- Affects: T2, D1 (signatures must be replayed as recorded)

## F-037 — `data_flow.previous_message_ids` holds one id, that of the immediately preceding response, not the history
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth, profile clean
- Evidence: logs/20261130T130734Z-A1-A5/extract/*.request.json
- Detail: empty in request 1; in requests 2–5 a list of exactly one entry, the message
  id of response k−1. `diagnostics.previous_message_id` is the same id (null in
  request 1). This settles the open point of R5: it is the last id only.
- Affects: T2 (R5)

## F-038 — Bookkeeping keys of the request body: names, types, and what changes
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth, profile clean
- Evidence: logs/20261130T130734Z-A1-A5/extract/*.request.json; the two A1-A2 runs for the comparison across runs
- Detail: `thread`: {type: string}, constant. `data_flow`: {session: {type: string,
  id: string}, edges: empty list, derived_from: empty list, previous_message_ids: list
  of strings, complete: boolean}; only `previous_message_ids` changes; `session.id`
  equals the session id header. `diagnostics`: {previous_message_id: string or null},
  changes. `context_management`: {edits: list of one {type: string, keep: string}},
  constant. `output_config`: {effort: string}, constant. `metadata`: {user_id: string},
  constant; the string is JSON with `session_id` (equals the header), `device_id` (64
  characters) and `account_uuid` (36 characters). Every id-like value in these keys is
  a message id, the session id, or one of those two; `device_id` and `account_uuid` are
  the same in all requests and in runs of other sessions, so they name the machine and
  the account, not the conversation. Nothing looks like a handle to per-conversation
  state on the server other than the ids already in the log.
- Affects: D1, D3 (what a replay sends that the log cannot explain: nothing found)

## F-039 — Growth over five steps; from request 3 on each request reads from cache exactly what the previous one read plus wrote
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth, profile clean
- Evidence: logs/20261130T130734Z-A1-A5/extract/*.message.json
- Detail: per request: body bytes / `messages` / input / cache creation / cache read /
  output tokens. 1: 50,318 / 2 / 2 / 7,408 / 9,444 / 13. 2: 50,570 / 4 / 4 / 4,329 /
  12,554 / 867. 3: 53,779 / 6 / 4 / 893 / 16,883 / 175. 4: 54,450 / 8 / 4 / 192 / 17,776
  / 235. 5: 55,632 / 10 / 4 / 249 / 17,968 / 3,205. Share of input-side tokens read from
  cache: 56%, 74%, 95%, 99%, 99%. Request 3 reads 16,883 = 12,554 + 4,329, all that
  request 2 read and wrote; likewise 17,776 = 16,883 + 893 and 17,968 = 17,776 + 192.
  Request 2 is the exception, as in F-031: it reads 12,554 although request 1 read and
  wrote 16,852.
- Affects: D2, stage 3

## F-040 — The answers to A4 and A5 use the earlier turns
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth, profile clean
- Evidence: logs/20261130T130734Z-A1-A5/extract/*.message.json (letter classes and lengths only)
- Detail: the A4 answer ("translate the previous answer into Russian") is 98% Cyrillic
  letters, has three sentence ends like the A3 answer and about its length (593 vs 540
  characters); all other answers have no Cyrillic letters. The A5 answer ("now explain
  it in more detail") has 3,552 characters against 540 for A3.
- Affects: D3, D4

## F-041 — Steps 3–5 bring one new CLI event type and no new request class, SSE event, block or delta type
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind oauth, profile clean
- Evidence: logs/20261130T130734Z-A1-A5/steps/*/stdout.jsonl, extract/*.response.events.jsonl
- Detail: step 5 emits 15 `system` events with subtype `thinking_tokens` (keys
  `estimated_tokens`, `estimated_tokens_delta`), all before its `assistant` events; the
  stream of that step has 16 `thinking_delta`s, each with `estimated_tokens`.
  `message_delta.usage.output_tokens_details` holds `thinking_tokens`. Step 2 has
  thinking too (one `thinking_delta`) but no such CLI event. In the billing line
  `cc_turn_index` runs 1 to 5 and `cc_prompt_index` stays 0. `num_turns` is 1 in every
  step; `total_cost_usd` accumulates over the session (0.12 to 0.40). Header names,
  `anthropic-beta` and the top-level keys of the body are the same in all five
  requests.
- Affects: P2 (unknown CLI event types are counted, not interpreted)

## F-042 — With the API key the request body has no `data_flow` key at all; rules R0 and R5 cannot hold
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind api_key, profile clean
- Evidence: logs/20261130T145733Z-A1-A5/extract/*.request.json (key names only), verify.json
- Detail: all five requests have 12 top-level keys, the 13 of the subscription recording
  (F-038) minus `data_flow`. `diagnostics.previous_message_id` and the billing line are
  there and behave as before: null and no `cc_prev_req` on record 1, then the previous
  message id and the previous `request-id`. `verify` on this recording: P1, P2.1–P2.5,
  T1, T3.1–T3.5 PASS; T2.0 FAIL (R0: `data_flow.previous_message_ids` is missing) and
  T2.1–T2.4 FAIL (R5: it is missing). Nothing else fails: in every pair the expected
  prefix matches and R2, R3 and R4 apply once each.
- Affects: T2 (R0, R5), stage 4

## F-043 — Six endpoints appear only with the API key; three subscription endpoints are gone
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind api_key, profile clean
- Evidence: logs/20261130T145733Z-A1-A5 (tools/inventory), compared with logs/20261130T130734Z-A1-A5
- Detail: new on `api.anthropic.com`, all sent with `x-api-key`:
  `GET /api/claude_code/settings` (once per step, answers 404 with an error object),
  `GET /api/claude_code/policy_limits` (once per step; a `restrictions` object),
  `GET /api/claude_code/organizations/metrics_enabled` (once; one boolean),
  `POST /api/claude_code/metrics` (once per step; body keys `resource_attributes`,
  `metrics`; answer `accepted_count`, `rejected_count`). New on `downloads.claude.ai`,
  without any credential header: `GET /model-catalog/v1/catalog.json` (176 kB) and
  `.../catalog.json.raw-sig.json` (its signature), once each. Classes given: `telemetry`
  for the metrics upload, `client_config` for the other five. Not requested with the
  key: `/api/oauth/account/settings` (class `account`), `/api/claude_code_grove`,
  `/api/organizations/<id>/model_selector/cc`. Flows per run: 63 with the key, 49 with
  the subscription; 4 telemetry flows without a response (F-014).
- Affects: P1

## F-044 — Key vs subscription, inference requests of A1-A5: same model, path, header names and billing fields; two beta values fewer
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind api_key vs oauth, profile clean
- Evidence: logs/20261130T145733Z-A1-A5 and logs/20261130T130734Z-A1-A5, extract/*.request.meta.json
- Detail: both: one inference request per step, class `main`, `POST /v1/messages?beta=true`,
  model `claude-fable-5-2` in request and response (no `--model` given), `anthropic-version`
  `2023-06-01`. The 27 request header names are the same except `x-api-key` in place of
  `authorization`. `anthropic-beta` has 16 values with the key and 18 with the
  subscription; the two missing are `oauth-2025-04-20` and `extended-cache-ttl-2025-04-11`,
  the other 16 are equal and in the same order (confirms E-6). Billing line: the same
  seven field names on record 1 (`cc_version`, `cc_entrypoint`, `cch`, `cc_prompt_id`,
  `cc_turn_origin`, `cc_prompt_index`, `cc_turn_index`) plus `cc_prev_req` from record 2
  on; `cc_entrypoint` `sdk-cli`, `cc_turn_origin` `sdk`, `cc_turn_index` 1 to 5 in both.
  `thinking`, `max_tokens`, `output_config`, `context_management`, `thread` and the key
  names of `metadata` and `diagnostics` are equal. Response headers: 12 names
  `anthropic-ratelimit-unified-*` only with the subscription, 12 names
  `anthropic-ratelimit-{requests,tokens,input-tokens,output-tokens}-{limit,remaining,reset}`
  only with the key.
- Affects: D1 (what a replay sends), T2

## F-045 — With the key the prompt differs in size and shape: 13 tools, a shorter last system block, and a second system-role message from step 2 on
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind api_key vs oauth, profile clean
- Evidence: logs/20261130T145733Z-A1-A5/extract/*.request.json (lengths, roles and names only)
- Detail: request 1 is 55,811 bytes with the key and 50,318 with the subscription. `tools`
  has 13 entries instead of 12 (the extra name is `Workflow`). System blocks: 192 / 62 /
  2,025 / 7,869 characters against 192 / 62 / 2,025 / 8,497. The first user message has
  2 text blocks instead of 3 (the 647-character block is absent). The system-role message
  at `messages[1]` has 12,271 characters instead of 12,325. Request 2 of the key
  recording adds, after the new user message, a second system-role message (one text
  block, 1,616 characters); it stays at `messages[4]` as a string from request 3 on. So
  `messages` has 2 / 5 / 7 / 9 / 11 entries against 2 / 4 / 6 / 8 / 10, and from record 2
  on a key request has two system-role messages. The subscription recording has one
  throughout.
- Affects: T2 (new tail of pair 1 holds two messages), K (`halve-system-message` names "the" system-role message)

## F-046 — Usage with the key: the same pattern as F-039, but a request reads back everything only from request 4 on
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind api_key, profile clean
- Evidence: logs/20261130T145733Z-A1-A5/extract/*.message.json
- Detail: per request: body bytes / `messages` / input / cache creation / cache read /
  output tokens. 1: 55,811 / 2 / 2 / 6,968 / 11,962 / 13. 2: 57,705 / 5 / 2 / 4,800 /
  14,678 / 849. 3: 59,925 / 7 / 4 / 1,389 / 18,961 / 178. 4: 60,542 / 9 / 4 / 193 /
  20,350 / 249. 5: 62,651 / 11 / 4 / 263 / 20,543 / 2,525. Input-side totals: 18,932,
  19,480, 20,354, 20,547, 20,810 (subscription, F-039: 16,854 to 18,221). Share read from
  cache: 63%, 75%, 93%, 99%, 99%. Request 4 reads 20,350 = 18,961 + 1,389 and request 5
  reads 20,543 = 20,350 + 193. Request 2 reads 14,678 of the 18,930 that request 1 read
  and wrote; request 3 reads 18,961 of 19,478. In both recordings the requests that do
  not read back everything are exactly those in which a system-role message that was a
  block array in the previous request is now a string (F-027): request 2 in both,
  request 3 with the key only (F-045). Request 1 reads 11,962 tokens from a cache it
  did not write in this run. Cost by the CLI's own count: 0.31 USD for the five steps.
- Affects: D2

## F-047 — Answers and CLI output with the key: same decisions, thinking on other steps, three differences in the CLI events
- Observed: 2026-11-30, Claude Code 2.1.332, auth kind api_key vs oauth, profile clean
- Evidence: logs/20261130T145733Z-A1-A5/steps/*/stdout.jsonl, extract/*.message.json
- Detail: every response ends with `end_turn` and has one text block; a thinking block
  (empty text, signature of 1,020 and 3,852 characters) precedes it in steps 4 and 5,
  where the subscription recording had one in steps 2 and 5. Answer lengths: 32 / 2,008 /
  484 / 523 / 4,226 characters against 32 / 1,969 / 540 / 593 / 3,552. No new SSE event,
  block or delta type. CLI events: `system/init` has `apiKeySource` `ANTHROPIC_API_KEY`
  (`none` with the subscription); there is no `rate_limit_event` (one per step with the
  subscription); the `result` event has no `credential_expires_at` key; 7
  `system/thinking_tokens` events against 15. The manifest's auth kind is `api_key`,
  from the single auth header name `x-api-key`; `claude -p --safe-mode` used the key
  from `ANTHROPIC_API_KEY` although the subscription login was present in `HOME`.
- Affects: P2, D3, D4

## F-048 — D1: the API accepts a byte-exact replay sent with three recorded headers, our own user-agent and the key — 15 of 15
- Observed: 2026-11-30, Claude Code 2.1.332 (recording), auth kind api_key, profile clean
- Evidence: logs/20261130T145733Z-A1-A5/replay/00{1..5}/0{1..3}/attempt.json, replay.json
- Detail: every record 1–5 was replayed three times. All 15 answers: HTTP 200,
  `text/event-stream`, a stream that runs to `message_stop`, no `error` event, no unknown
  event, block or delta type, model `claude-fable-5-2` as recorded. Sent: the recorded
  body unchanged (55,811 to 62,651 bytes), path `/v1/messages?beta=true`, and exactly
  `content-type`, `anthropic-version`, `anthropic-beta` (the recorded 16 values),
  `user-agent: claude-replay/0.1.0`, `x-api-key`, plus `host` and `content-length`. No
  `x-claude-code-*`, `x-app`, `x-stainless-*` or `anthropic-dangerous-direct-browser-access`
  header was needed, and the billing line, `metadata`, `diagnostics`, `thread`,
  `context_management` and the role-`system` message in the body were accepted as they
  are. The recording was 1,583 to 1,700 s (26 to 28 minutes) old. No 429 or 529 occurred.
- Affects: D1

## F-049 — D2: the input-side total of every replay equals the original's; the first replay of a record repeats even the cache split
- Observed: 2026-11-30, auth kind api_key, recording 26–28 minutes old
- Evidence: logs/20261130T145733Z-A1-A5/replay.json
- Detail: totals (input + cache creation + cache read), equal in all 15 attempts:
  record 1 18,932; 2 19,480; 3 20,354; 4 20,547; 5 20,810. Split as input / creation /
  read, original then attempts 1, 2, 3. Record 1: 2/6,968/11,962 — 2/6,968/11,962,
  2/0/18,930, 2/0/18,930. Record 2: 2/4,800/14,678 — 2/4,800/14,678, 2/0/19,478,
  2/0/19,478. Record 3: 4/1,389/18,961 — 4/1,389/18,961, 4/0/20,350, 4/0/20,350.
  Record 4: 4/193/20,350 — 4/193/20,350, 4/0/20,543, 4/0/20,543. Record 5:
  4/263/20,543 — 4/6,128/14,678, 4/0/20,806, 4/0/20,806. Records 1–4 were replayed in
  order, each three times in a row: attempt 1 has exactly the original's split, attempts
  2 and 3 create nothing and read everything. Record 5, attempt 1 was sent before any
  replay of records 2–4 existed and read 14,678, the amount request 2 reads (F-046);
  the 11,962 tokens that request 1 reads were still cached 26 minutes after the
  recording, the 6,968 it wrote were not.
- Affects: D2

## F-050 — D3: 14 of 15 replays decide as recorded; one replay of record 5 answers with a tool call instead of text
- Observed: 2026-11-30, auth kind api_key
- Evidence: logs/20261130T145733Z-A1-A5/replay.json, replay/005/01/response.body (block types and key names only)
- Detail: original and replay, all three attempts of records 1–4 and attempts 2 and 3
  of record 5: `stop_reason` `end_turn`, block types apart from thinking `text`, no
  tool call. Record 5 (case A5), attempt 1: `stop_reason` `tool_use`, blocks `thinking`
  then `tool_use` with tool name `Bash` (input keys `command`, `description`, 2,166
  characters of JSON), no text block; output 2,890 tokens. It is the same request body
  as attempts 2 and 3. It was the second replay sent in the session and the only one of
  the 15 with a cache split unlike both patterns of F-049.
- Affects: D3

## F-051 — D4 numbers: answer lengths and word-set similarities for the five records
- Observed: 2026-11-30, auth kind api_key
- Evidence: logs/20261130T145733Z-A1-A5/replay.json (lengths and similarities only)
- Detail: characters, original then replays 1–3; similarity original–replay; replay–replay.
  Record 1: 32 — 38, 38, 32; 0.667, 0.667, 1.000; 1.000, 0.667, 0.667 → PASS.
  Record 2: 2,008 — 1,955, 1,979, 2,030; 0.596, 0.629, 0.688; 0.649, 0.652, 0.662 →
  FAIL (a): median 0.629 below the lowest replay pair 0.649. Record 3: 484 — 451, 466,
  486; 0.605, 0.610, 0.970; 0.966, 0.584, 0.590 → PASS. Record 4: 523 — 562, 561, 557;
  0.767, 0.743, 0.697; 0.942, 0.763, 0.811 → FAIL (a): median 0.743 below 0.763.
  Record 5: 4,226 — 0, 4,463, 3,765; 0.000, 0.409, 0.482; 0.000, 0.000, 0.452 → PASS,
  but only because the tool-call replay of F-050 has no text: its similarity 0 is the
  lowest replay pair. Condition (b), length, holds for every record. Share of Cyrillic
  letters in the answers of record 4 (case A4): 96% in the original and in each of the
  three replays; 0% in every answer of the other records.
- Affects: D4

## F-052 — Thinking in replays: present or absent independently of the original; the recorded signature in request 5 is accepted
- Observed: 2026-11-30, auth kind api_key, recording 26–29 minutes old
- Evidence: logs/20261130T145733Z-A1-A5/replay/*/*/response.body (block types and lengths only)
- Detail: thinking block in the response, original / attempts 1, 2, 3 — records 1–3:
  no / no, no, no. Record 4: yes / no, no, yes. Record 5: yes / yes, yes, yes. Every
  thinking block has an empty text and a signature (988 to 7,172 characters; originals
  1,020 and 3,852). Request 5 is the only one that carries a thinking block in its
  `messages` (the echo of response 4, F-036). The four requests sent with that block —
  three unmutated and `halve-system-message` — were answered with 200.
- Affects: D1, D3

## F-053 — K online: both damaged requests are accepted with 200 and counted with another input total
- Observed: 2026-11-30, auth kind api_key
- Evidence: logs/20261130T145733Z-A1-A5/replay/005/04, 05 (attempt.json, usage only)
- Detail: record 5, original total 20,810. `drop-last-exchange` (body 60,529 bytes
  instead of 62,651): 200, total 20,544 (4 / 190 / 20,350), `end_turn`, thinking and a
  text of 4,521 characters. `halve-system-message` (56,404 bytes): 200, total 18,589
  (4 / 3,907 / 14,678), `end_turn`, thinking and a text of 4,605 characters. Neither
  was rejected. `drop-last-exchange` removes the very message that holds the echoed
  thinking block; `halve-system-message` keeps that block and its signature while the
  text before it changes, and its answer has one response header that no other attempt
  and no recorded response has: `anthropic-thinking-prefix-mismatch`.
- Affects: K

## F-054 — Replay responses compared with the recorded ones, and what the 17 requests used
- Observed: 2026-11-30, auth kind api_key
- Evidence: logs/20261130T145733Z-A1-A5/replay/*/*/attempt.json
- Detail: the 30 response header names of a replay are the 31 of the recorded response
  minus `content-encoding`: a replay sends no `accept-encoding` and gets the stream
  uncompressed. SSE event types and the key names of `usage` are the same. Answer time
  0.9 to 34 s. Tokens over all 17 requests (15 replays and 2 mutations): input 56,
  cache creation 23,575, cache read 315,871, output 18,302.
- Affects: D1, budget

## F-055 — Category A replay under the reworded D1, D3, D4: every row passes; no unmutated response carries the prefix-mismatch header
- Observed: 2026-11-30 (recomputed offline from the stored responses of F-048–F-053), auth kind api_key
- Evidence: logs/20261130T145733Z-A1-A5/replay.json
- Detail: 42 rows, all PASS. D1 (15 rows): as before, and none of the 15 unmutated
  responses has the header `anthropic-thinking-prefix-mismatch`; of the two mutation
  attempts `halve-system-message` has it and `drop-last-exchange` has not (F-053).
  D2 (15 rows): unchanged. D3, now one row per record — old wording: 14 PASS and 1 FAIL
  of 15 attempt rows (F-050); new: records 1–4 "3 of 3", record 5 "2 of 3" with attempt 1
  listed as deviating (`tool_use`, tool `Bash`); 5 PASS. D4 — old wording (F-051): PASS,
  FAIL, PASS, FAIL, PASS with the text-less replay counted in record 5; new: 5 PASS.
  Median original–replay against half the lowest replay pair: record 1 0.667 ≥ 0.333;
  2 0.629 ≥ 0.324; 3 0.610 ≥ 0.292; 4 0.743 ≥ 0.382; 5 0.445 ≥ 0.226 over the two
  replays with text, attempt 1 left out. The tight form (median not below the lowest
  pair) holds for records 1 and 3 and not for 2, 4 and 5 (0.629 < 0.649, 0.743 < 0.763,
  0.445 < 0.452). Length condition (b) holds for all five; for record 5 the range is now
  [1,882.5, 8,926] instead of [0, 8,926]. K (2 rows): unchanged, PASS.
- Affects: D1, D3, D4

## F-056 — With `--model` the request names exactly the id asked for, and so does the response; one `main` request per step on both models
- Observed: 2026-12-02, Claude Code 2.1.333, auth kind oauth (dev) and api_key (dev, confirm), profile clean
- Evidence: logs/20261202T120037Z-A1-A5 (dev, subscription), logs/20261202T120214Z-A1-A5 (dev, key), logs/20261202T120357Z-A1-A5 (confirm, key): extract/index.json, tools/inventory
- Detail: `--model claude-haiku-5-5` gives `"model": "claude-haiku-5-5"` in all 5 requests and
  `claude-haiku-5-5` in all 5 responses; likewise `claude-sonnet-5-5`. No date suffix, no
  other model, no request of another class: 5 inference requests, class `main`, one per
  step, `POST /v1/messages?beta=true`, in each of the three recordings. Flows: 39 in 6
  classes (subscription), 54 and 52 in 5 classes (key); no unknown endpoint under 2.1.333.
- Affects: P1, inventory model check

## F-057 — Request shape per model against the `claude-fable-5-2` key recording: same keys and fields, `effort` medium, another last system block, another beta order on haiku
- Observed: 2026-12-02, Claude Code 2.1.333, auth kind api_key, profile clean
- Evidence: logs/20261202T120214Z-A1-A5 and logs/20261202T120357Z-A1-A5 against logs/20261130T145733Z-A1-A5, extract/*.request.json (names, sizes and safelisted header values only)
- Detail: equal in all three: the 12 top-level body keys (`model`, `messages`, `system`,
  `tools`, `metadata`, `max_tokens`, `thinking`, `context_management`, `output_config`,
  `thread`, `diagnostics`, `stream`), `thinking` `{type: adaptive, display: updates}`,
  `context_management` (one entry in `edits`), `max_tokens` 128000, 13 tools with the same
  names, the billing-line fields (7 on record 1, plus `cc_prev_req` after), 2 cache markers
  in `system` and 1 in `messages`, no `data_flow`. Different: `output_config.effort` is
  `medium` on both models (`high` on fable); system blocks 192/234 / 62 / 2,025 and then
  5,921 (haiku), 2,799 (sonnet), 7,869 (fable); the system-role message at `messages[1]`
  has 12,322 (haiku), 9,615 (sonnet), 12,271 (fable) characters. `anthropic-beta`: the same
  16 values; on sonnet in the same order as on fable, on haiku `claude-code-20250219` is
  4th instead of 1st and the rest keeps its order. Body sizes: haiku 53,905–60,487 bytes,
  sonnet 48,045–51,757, fable 55,811–62,651.
- Affects: D1 (what a replay sends), T2

## F-058 — Haiku gets a system-role message with every prompt; sonnet has one for the whole session
- Observed: 2026-12-02, Claude Code 2.1.333, auth kind oauth and api_key, profile clean
- Evidence: the three recordings of F-056, extract/*.request.json (roles and lengths only), verify.json
- Detail: roles of `messages` in record 5, haiku (both logins): user, system, then four
  times assistant, user, system — 2 / 5 / 8 / 11 / 14 messages over the five records. Each
  new system-role message arrives as one text block and is a string from the next request
  on (R2). Their lengths with the key: 12,322, then 1,667, then 49 three times; with the
  subscription 12,376, then 49 four times. Sonnet: user, system, then assistant, user —
  2 / 4 / 6 / 8 / 10 messages, one system-role message of 9,615 characters. T2 new tail per
  pair: haiku `user[string], system[text]`, sonnet `user[text]`. Rules applied in every
  pair of all three recordings: R2 x1, R3 x1, R4 x1, and R5 x1 with the subscription
  (R5 not applicable with the key); R0 x1 per chain.
- Affects: T2, K (`drop-last-exchange` finds no user message before the last answer on haiku)

## F-059 — Thinking on haiku and sonnet: present in some responses, echoed in later requests only in the haiku key recording; no new types
- Observed: 2026-12-02, Claude Code 2.1.333, auth kind oauth and api_key, profile clean
- Evidence: the three recordings of F-056, extract/*.message.json, extract/*.request.json, steps/*/stdout.jsonl
- Detail: a thinking block (empty text, signature of 964 to 1,868 characters) precedes the
  text in: haiku key steps 2 and 5; haiku subscription step 5; sonnet key step 5. Requests
  3, 4 and 5 of the haiku key recording echo one thinking block each; no request of the
  other two recordings echoes one, since their only thinking block is in the last
  response. Every response ends with `end_turn`. Answer lengths: haiku key 132 / 1,761 /
  372 / 392 / 3,056 characters, haiku subscription 193 / 1,745 / 407 / 417 / 2,984, sonnet
  32 / 1,891 / 390 / 422 / 4,730. No new SSE event, block or delta type. CLI event types as
  in F-047: `system/init`, `assistant`, `result/success`, `system/thinking_tokens` (2 per
  recording), and `rate_limit_event` with the subscription only.
- Affects: D1 (echoed thinking is replayed on `dev`, not on `confirm`), D3

## F-060 — Usage per request on haiku and sonnet; request 1 reads 11,962 tokens from cache with the key whatever the model
- Observed: 2026-12-02, Claude Code 2.1.333, auth kind oauth and api_key, profile clean
- Evidence: the three recordings of F-056, extract/*.message.json
- Detail: input / cache creation / cache read / output, and the input-side total.
  Haiku, key: 2/6,363/11,962/66 (18,327); 2/4,901/14,048/799 (18,951); 2/848/18,949/120
  (19,799); 2/160/19,797/153 (19,959); 2/190/19,957/1,413 (20,149). Sonnet, key:
  2/4,630/11,962/13 (16,594); 4/3,458/13,165/844 (16,627); 4/868/16,623/135 (17,495);
  4/150/17,491/167 (17,645); 4/179/17,641/2,056 (17,824). Haiku, subscription:
  2/6,803/9,444/85 (16,249); 2/4,451/11,924/746 (16,377); 2/819/16,350/138 (17,171);
  2/202/17,144/174 (17,348); 2/235/17,321/1,429 (17,558). With the key, from request 3 on a
  request reads exactly what the previous one read plus wrote, on both models (fable: from
  request 4, F-046). In the haiku subscription recording requests 3, 4 and 5 each read 25
  tokens less than that. Request 1 reads 11,962 tokens in all three key recordings (fable,
  haiku, sonnet) and 9,444 in both subscription recordings. Cache creation is counted
  under `ephemeral_5m_input_tokens` with the key and under `ephemeral_1h_input_tokens` with
  the subscription. Cost by the CLI's own count: 0.012 USD (haiku, key), 0.184 USD
  (sonnet, key), 0.016 USD (haiku, subscription).
- Affects: D2, budget

## F-061 — A subscription request differs from the key request of the same model in four places
- Observed: 2026-12-02, Claude Code 2.1.333, auth kind oauth vs api_key, model `claude-haiku-5-5`, profile clean
- Evidence: logs/20261202T120037Z-A1-A5 against logs/20261202T120214Z-A1-A5, extract/*.request.json, extract/index.json
- Detail: (1) `anthropic-beta` has 18 values instead of 16: `oauth-2025-04-20` (first) and
  `extended-cache-ttl-2025-04-11` (16th); without these two the list equals the key's, in
  the same order. (2) The body has the 13th top-level key `data_flow` (F-042). (3) The
  three `cache_control` markers carry `"ttl": "1h"`; with the key they have no `ttl`.
  (4) Prompt content: 12 tools instead of 13 (no `Workflow`), last system block 6,549
  instead of 5,921 characters, first user message 3 text blocks instead of 2, and the
  second system-role message has 49 instead of 1,667 characters. Bodies are 48,412–52,497
  bytes against 53,905–60,487.
- Affects: adapted replay

## F-062 — The API accepts an adapted replay of a subscription recording: 6 of 6, with equal input totals
- Observed: 2026-12-02, recording auth kind oauth, replay with the API key, adaptation `oauth-to-key` (step `drop-oauth-beta`)
- Evidence: logs/20261202T120037Z-A1-A5/replay/*/*/attempt.json, compare_replay.json
- Detail: 6 requests (record 1 twice, records 2–5 once), 48 to 70 s after the recording:
  every one HTTP 200 with a complete stream, no error event, no
  `anthropic-thinking-prefix-mismatch` header. The request kept the 17 other beta values,
  `extended-cache-ttl-2025-04-11` among them, and the body unchanged, with `data_flow` and
  the `ttl` markers. D2a: totals equal in 6 of 6 — 16,249, 16,377, 17,171, 17,348, 17,558.
  The first adapted attempt of each record repeats the original split exactly (input /
  creation / read 2/6,803/9,444; 2/4,451/11,924; 2/819/16,350; 2/202/17,144; 2/235/17,321),
  creation again under `ephemeral_1h_input_tokens`; the second attempt of record 1 reads
  everything (2/0/16,247). The response has the same 30 header names, the same SSE event
  types and the same `usage` keys as a strict replay: nothing sets it apart. D3a for
  record 1: 2 of 2 decide as recorded; the replay of record 5 has a thinking block like
  the original. D4a for record 1 fails: both replays gave the same 147-character answer
  (similarity 1.000), the original has 193 characters and similarity 0.462, below the
  0.500 that the rule then demands; the length condition holds. Records 2–5 have one
  attempt each, so D3a and D4a are SKIP. Tokens over the 6 requests: input 12, cache
  creation 12,510, cache read 88,430, output 2,802.
- Affects: adapted replay (D1a, D2a, D4a)

## F-063 — Strict replay on `dev` (haiku): D1, D2, D3, D4 pass for all five records; one K mutation applied, the other does not apply
- Observed: 2026-12-02, auth kind api_key, model `claude-haiku-5-5`
- Evidence: logs/20261202T120214Z-A1-A5/replay/*/*/attempt.json, compare_replay.json
- Detail: 15 replays, 29 to 62 s after the recording, 3 passes. D1 15 of 15, with the
  echoed thinking block in records 3–5 and no prefix-mismatch header. D2 15 of 15; every
  replay reads the whole input from cache (creation 0), so the split differs from the
  original's and the total is equal: 18,327, 18,951, 19,799, 19,959, 20,149. D3: 3 of 3
  for every record; replays of records 2 and 5 have a thinking block like the original,
  the others none. D4, median original–replay against half the lowest replay pair:
  record 1 0.607 ≥ 0.243; 2 0.612 ≥ 0.291; 3 0.759 ≥ 0.246; 4 0.621 ≥ 0.331; 5 0.449 ≥
  0.180; the tight form holds for records 1, 2, 3, 5 and not for 4 (0.621 < 0.661);
  lengths in range for all. K `halve-system-message` on record 5: accepted, total 17,921
  against 20,149, header `anthropic-thinking-prefix-mismatch` present (70 s old).
  K `drop-last-exchange` on record 5: the tool refused and sent nothing, because the
  message before the last assistant message is a system-role message (F-058). Tokens over
  the 16 requests: input 32, cache creation 3,871, cache read 305,573, output 8,366.
  Answer time 0.9 to 6.4 s.
- Affects: D1, D2, D3, D4, K

## F-064 — Strict replay on `confirm` (sonnet): D1 and D2 pass for all five records
- Observed: 2026-12-02, auth kind api_key, model `claude-sonnet-5-5`
- Evidence: logs/20261202T120357Z-A1-A5/replay/*/*/attempt.json, compare_replay.json
- Detail: 5 replays, one per record, 46 to 53 s after the recording. D1 5 of 5. D2 5 of 5:
  totals 16,594, 16,627, 17,495, 17,645, 17,824, all read from cache (creation 0). D3 and
  D4 are SKIP with one attempt per record. The replay of record 5 has a thinking block
  like the original. Tokens over the 5 requests: input 18, cache creation 0, cache read
  86,167, output 3,227. Answer time 0.8 to 15.9 s.
- Affects: D1, D2

## F-065 — The reworded `drop-last-exchange` on haiku: three messages removed, accepted with another input total, no prefix-mismatch header; the recording was 34 minutes old
- Observed: 2026-12-02, auth kind api_key, model `claude-haiku-5-5`
- Evidence: logs/20261202T120214Z-A1-A5/replay/005/05/attempt.json, request.body (roles and counts only), compare_replay.json
- Detail: the mutation took `messages[9..11]` out of record 5 — user, system, assistant —
  leaving 11 of 14 messages (roles u s a u s a u s a u s); every other key is unchanged,
  the body is 59,564 bytes against 60,487, and the one echoed thinking block (in the
  answer of step 2) is still there. Answer: HTTP 200, complete stream, `end_turn`, a
  thinking block and text. Input / cache creation / cache read 2 / 7,992 / 11,962, total
  19,956 against the original's 20,149: K passes. No `anthropic-thinking-prefix-mismatch`
  header, as with this mutation on fable (F-053); the response has the usual 30 header
  names. The request left 2,084 s (34 min) after the recording: the 5-minute cache of the
  recording had expired, only the 11,962 tokens that request 1 of every key recording
  reads (F-060) came from cache. A recording of that age replays; the oldest replay so
  far was 29 minutes (F-048).
- Affects: K

## F-066 — With D4 needing three text replays, two stored rows change their result
- Observed: 2026-12-02 (recomputed offline from stored responses)
- Evidence: compare_replay.json of logs/20261130T145733Z-A1-A5, logs/20261202T120037Z-A1-A5, logs/20261202T120214Z-A1-A5, logs/20261202T120357Z-A1-A5
- Detail: `D4a.1` of the haiku subscription recording goes from FAIL to SKIP (2 text
  replays, F-062). `D4.5` of the fable key recording goes from PASS to SKIP: of its three
  replays one was a tool call without text (F-050), so only 2 have text; F-055 counted it
  as PASS over those two. Nine rows that were SKIP stay SKIP with "3 needed" in place of
  "2 needed". No other row changes: fable key 42 rows, 41 PASS and 1 SKIP; haiku
  subscription 22 adapted rows, 13 PASS and 9 SKIP; sonnet 20 rows as before.
- Affects: D4

## F-067 — Inside a step Claude Code continues a thread: the request after a tool call carries only the new messages
- Observed: 2026-12-02, Claude Code 2.1.333, auth kind oauth, model `claude-haiku-5-5`, profile clean, category C
- Evidence: logs/20261202T133049Z-C1, …133109Z-C2, …133116Z-C3, …133122Z-C4, …133138Z-C5, …133149Z-C1-C5: extract/*.request.json (keys, roles, types and lengths only)
- Detail: the first inference request of a step has `thread: {type: create}` and the whole
  conversation (48,781–60,873 bytes). Every further request of the same step has
  `thread: {type: continue, previous_message_id}` and is 1,661–9,384 bytes: `messages`
  holds exactly two entries, a `user` message of `tool_result` blocks and a `system`-role
  message of one text block; `system` is one block, the billing line; `tools` is absent;
  `model`, `metadata`, `max_tokens`, `thinking`, `context_management`, `output_config` and
  `stream` equal those of the step's first request. `thread.previous_message_id`,
  `diagnostics.previous_message_id` and the one entry of `data_flow.previous_message_ids`
  are the id of the previous response, in 13 of 13 such requests. The assistant message
  with the `tool_use` is not sent back; the request refers to it by id. A `continue`
  request has one request header more, `x-claude-code-prev-tool-durations`; the three
  replayable headers are the same in all requests of a recording (18 beta values).
  Category A never showed this: one request per step, always `create`.
- Affects: T2 (a new kind of pair), replay (a `continue` request does not hold the conversation)

## F-068 — The first request of the next step is the whole conversation again, and equals what the thread requests add up to
- Observed: 2026-12-02, Claude Code 2.1.333, auth kind oauth, model `claude-haiku-5-5`, scenario C1-C5
- Evidence: logs/20261202T133149Z-C1-C5/extract/*.request.json, extract/*.message.json (compared as parsed JSON)
- Detail: take the `messages` of a step's `create` request; for each `continue` request
  append the assistant message assembled from the response before it, then its two
  messages; append the assistant message assembled from the last response. The `create`
  request of the following step starts with exactly that list — 6, 12, 18 and 24 messages
  at the four step boundaries — once two messages are read by R2 (the two system-role
  messages that were single text blocks are now strings); then come the new prompt (a
  string) and a new system-role message with the cache marker. So a tool exchange of an
  earlier step is kept as it was: the assistant message with `tool_use` equals the one
  assembled from the stream, the `tool_result` message is unchanged, and the thinking
  block of step 4 is echoed in step 5. `messages` grows 2, 8, 14, 20, 26. `system`,
  `tools` and the other keys of a `create` request equal those of the previous `create`
  request, apart from the billing line, `diagnostics` and `data_flow`. `data_flow.edges`
  of a `create` request lists every tool result of the session so far (0, 1, 2, 3, 4).
- Affects: T2 (expected content of a request after a tool loop)

## F-069 — The loop in category C: two requests per step where one tool call suffices, all of class `main`, only `Bash`
- Observed: 2026-12-02, Claude Code 2.1.333, auth kind oauth, model `claude-haiku-5-5`, category C
- Evidence: the six recordings of F-067, extract/index.json, extract/*.message.json
- Detail: inference requests per step: C1, C2, C3, C5 two each; C4 five; scenario C1-C5
  two in every step (C4 inside the scenario needed one call). All 23 requests are class
  `main`, model `claude-haiku-5-5` in request and response; no other inference request,
  no `count_tokens`. `stop_reason` is `tool_use` for every response but the last of a
  step, which is `end_turn`. Block types: `tool_use` alone, or `thinking` then `tool_use`;
  the last response `text`, or `thinking` then `text`. One response in C4 holds two
  `tool_use` blocks, every other calling response one. Tools called: `Bash` 14 times
  (C4 five, every other case one; five in the scenario), nothing else; input keys always
  `command`, `description`. The request offers 14 tools: the 12 of category A plus `Glob`
  and `Grep`. No new SSE event, block or delta type.
- Affects: P2, D3

## F-070 — How a tool result travels: a `user` message of `tool_result` blocks with string content, then a system-role message carrying the cache marker
- Observed: 2026-12-02, Claude Code 2.1.333, auth kind oauth, model `claude-haiku-5-5`, category C
- Evidence: the six recordings of F-067, extract/*.request.json
- Detail: a `tool_result` block has the keys `type`, `tool_use_id`, `content`, `is_error`.
  `content` is a string in 14 of 14 (5 to 7,727 characters). `is_error` is false 13
  times and true once (C4, the second of two calls made in one response). The blocks
  follow the `tool_use` blocks of the previous response in number and order, and their
  `tool_use_id`s are those ids; two calls in one response come back as two blocks in one
  message. The system-role message after them has 49 characters (1,776 once, in the
  single C1 run) and carries the only `cache_control` marker of the request,
  `{type: ephemeral, ttl: 1h}`; the `tool_result` blocks have none and `system` has none.
  `data_flow.edges` has one entry per tool result (keys `source`, `action`, `destination`,
  `trigger`), its `trigger.tool_use_id` the same ids.
- Affects: T2, K (`truncate-tool-result`)

## F-071 — `verify` on category C: everything passes except the T2 pairs; R3, R4 and R5 hold inside a step
- Observed: 2026-12-02, tools as of task 012, the six recordings of F-067
- Evidence: logs/<run>/verify.json; tasks/013-category-c-exploration.tables.md
- Detail: P1, P2 for every step, T1, T2.0 and T3 for every step pass in all six. Every
  T2 pair row fails: 1 in C1, C2, C3 and C5, 4 in C4, 9 in the scenario. In each failing
  pair R3 (billing line, with `cc_prev_req` equal to the previous response's `request-id`),
  R4 and R5 applied once and held; no rule was violated in the single-case recordings.
  What no rule covers, for a `create` → `continue` pair: `thread.type` changed and
  `thread.previous_message_id` added; `tools` removed; `system[1..3]` removed; the
  messages of the first request "replaced" by the two new ones; one `data_flow.edges`
  entry per tool result. For a `continue` → `create` pair the reverse, plus every message
  of the rebuilt conversation counted as added, and R2 reported as violated once because
  T2 lines up unrelated messages. No known-type list needed a new name.
- Affects: T2

## F-072 — CLI output of a step with tools: `user` events carry the tool results, byte-equal to the request; `num_turns` is tool calls plus one
- Observed: 2026-12-02, Claude Code 2.1.333, auth kind oauth, category C
- Evidence: the six recordings of F-067, steps/*/stdout.jsonl (types, keys, counts and sha256 only)
- Detail: event types of a step: `system/init`, `assistant` (one per content block),
  `user` (one per tool result), `rate_limit_event`, `system/thinking_tokens`,
  `result/success`; the single C1 run starts with one `system/ui_invalidate`, seen
  nowhere else. A `user` event has `message.content` = one `tool_result` block with the
  same four keys; the sha256 of its `content` equals that of the `tool_result` in the
  next request, in order, 14 of 14. It also has `tool_use_result` (an object with
  `stdout`, `stderr`, `interrupted`, `isImage`, `noOutputExpected`, once also
  `returnCodeInterpretation`; a string for the one error) and `tool_result_meta` with a
  `permission_decision` of `decision: accept`, `source: config`, `reason_type: rule`.
  P2 passes with several messages per step: ids match both ways and `result.usage`
  equals the summed final usage. `num_turns` is the number of tool calls plus one (2 for
  one call and two requests; 6 for five calls and five requests), not the number of
  requests. `permission_denials` is present and empty in every `result`; no tool call
  was refused. `--allowedTools` works together with `--safe-mode`: `permissionMode` is
  `default` and every call was accepted by the rule.
- Affects: P2

## F-073 — Outcome and cost of the category C runs: only C3 changes the scratch directory; every request reads from cache all that the previous one read and wrote
- Observed: 2026-12-02, Claude Code 2.1.333, auth kind oauth, model `claude-haiku-5-5`, category C
- Evidence: the six recordings of F-067, scratch/*.json, extract/*.message.json, steps/*/stdout.jsonl
- Detail: every step ended by itself, well inside the 300 s limit; all exit codes 0. The
  fixture's 16 files (17,401,770 bytes) are unchanged in every listing. C3 left
  `test/hello.txt` with 5 bytes in its own run and 6 bytes in the scenario (from step 3
  on); no other file was created, changed or removed in any run. Usage, input / cache
  creation / cache read / output: C1 2/5,704/10,944/241 then 2/1,032/16,648/538; C2
  2/6,767/11,006/85 then 2/372/17,773/255; C3 2/4,809/12,979/192 then 2/223/17,788/78;
  C5 2/4,794/12,979/109 then 2/247/17,773/261; C4 2/4,804/12,979/531, 2/2,868/17,783/192,
  2/513/20,651/307, 2/8,059/21,164/549, 2/619/29,223/337. In all six recordings every
  request after the first reads exactly what the previous one read plus wrote — `continue`
  and `create` requests alike. Cost by the CLI's count (subscription, not charged to the
  key): 0.0020, 0.0019, 0.0014, 0.0053, 0.0015 USD for C1–C5 and 0.0151 USD for the
  scenario. The single C1 run differs from the others in size: last system block 5,642
  characters against 6,420, first system-role message 9,751 against 12,373–12,376.
- Affects: D2, budget

## F-074 — With the API key Claude Code continues threads too; the `continue` request has the same shape, minus `data_flow`
- Observed: 2026-12-03, Claude Code 2.1.333, auth kind api_key, model `claude-haiku-5-5`, category C
- Evidence: logs/20261203T110857Z-C4, logs/20261203T110919Z-C1-C5: extract/index.json, extract/*.request.json, extract/*.request.meta.json (keys, names, sizes only)
- Detail: 8 of the 14 inference requests are `continue` requests (3 of 4 in C4, 5 of 10 in
  the scenario), each right after a response with `tool_use`. Against the subscription
  (F-067) the shape is the same: `thread: {type: continue, previous_message_id}`,
  `messages` of exactly two entries (a `user` message of `tool_result` blocks, a
  system-role message of one text block with the request's only cache marker), `system`
  of one block (the billing line), no `tools`, the extra request header
  `x-claude-code-prev-tool-durations`, every other key equal to the step's `create`
  request. Differences, all of them the known key/subscription ones (F-042, F-044): no
  `data_flow` (11 top-level keys against 12; a `create` request 12 against 13); 16
  `anthropic-beta` values against 18 (`oauth-2025-04-20` and
  `extended-cache-ttl-2025-04-11` absent; `message-threads-2026-08-12` present in both);
  the cache marker is `{type: ephemeral}` without `ttl`; `x-api-key` in place of
  `authorization`. Sizes: `continue` 1,128–2,820 bytes, `create` 55,063–65,835.
- Affects: T2 (R6 holds without the edges part), replay

## F-075 — Category C with the key against the subscription: same loop, one tool more on offer, the cache carried from request to request
- Observed: 2026-12-03, Claude Code 2.1.333, auth kind api_key and oauth, model `claude-haiku-5-5`
- Evidence: the two recordings of F-074 against logs/20261202T133122Z-C4 and logs/20261202T133149Z-C1-C5; extract/*.message.json, steps/*/stdout.jsonl, scratch/*.json
- Detail: requests per step in the scenario: two in every step, with both auth kinds. C4
  alone: 4 requests and 3 tool calls with the key, 5 requests and 5 calls under the
  subscription (the model's choice; no response held two calls this time). Only `Bash`
  was called, input keys `command`, `description`. Tools offered: 15 with the key, the
  subscription's 14 plus `Workflow`; identical in every `create` request of a recording.
  Usage, input / cache creation / cache read / output, key scenario: 2/5,471/13,524/241,
  2/485/18,995/339, 2/378/19,480/121, 2/307/19,858/396, 2/450/20,165/201,
  2/232/20,615/88, 2/137/20,847/260, 2/325/20,984/114, 2/153/21,309/171,
  2/333/21,462/302; key C4: 2/6,417/13,524/334, 2/1,088/19,941/205, 2/531/21,029/377,
  2/966/21,560/400. As under the subscription (F-073) every request after the first
  reads exactly what the previous one read plus wrote, `continue` and `create` alike; the
  first request reads 13,524 with the key and 12,979 under the subscription. Cost by the
  CLI's count: 0.0025 USD for C4, 0.0137 USD for the scenario. Every step ended by
  itself with exit code 0. Step 3 of the scenario created `test/hello.txt` (6 bytes); the
  fixture's 16 files are unchanged in every listing, and `run_case` removed them after
  the last listing (16 removed; C4 left nothing, the scenario one entry).
- Affects: D2, D3, budget

## F-076 — `verify` on the category C recordings with R6, R7 and T4: every row passes, key and subscription
- Observed: 2026-12-03, Claude Code 2.1.333, auth kind api_key and oauth, model `claude-haiku-5-5`
- Evidence: verify.json of the two recordings of F-074 and of the six of F-067
- Detail: key C4 9 rows, key scenario 27 rows, all PASS; the six subscription recordings
  7, 7, 7, 10, 7 and 27 rows, all PASS (they had 17 FAIL without R6 and R7, F-071). Rule
  counts per pair with the key: a `continue` request R3 x1, R4 x1, R6 x4 (`thread`,
  `messages`, `system`, `tools`); a `create` request after a loop R2 x2, R3 x1, R4 x1;
  R5 not applicable. Under the subscription: `continue` R3 x1, R4 x1, R5 x1, R6 x5 (the
  fifth is `data_flow.edges`); `create` after a loop R2 x2, R3 x1, R4 x1, R5 x1, R7 x1
  (`data_flow.edges`). The `create` request of the next step starts with the rebuilt
  conversation of 6, 12, 18 and 24 messages in both scenario recordings. T4, tool results
  equal to the CLI's `user` event of the same `tool_use_id` by sha256 of the content:
  key C4 3 of 3, key scenario 5 of 5, subscription C1 1 of 1, C2 1 of 1, C3 1 of 1,
  C4 5 of 5, C5 1 of 1, scenario 5 of 5; no CLI event without a request, no request
  result without a CLI event. The eleven category A recordings pass as before, with the
  same rule counts in each of their 26 pairs.
- Affects: T2, T4

## F-077 — `data_flow.edges` of a `create` request is the previous `create` request's list plus the edges of the `continue` requests since
- Observed: 2026-12-02 (recordings), found 2026-12-03, Claude Code 2.1.333, auth kind oauth
- Evidence: logs/20261202T133149Z-C1-C5/extract/*.request.json (compared as parsed JSON)
- Detail: a `continue` request has one edge per tool result, in the order of the results
  (two edges for the two results of one request in C4). The `create` request of the
  next step has 1, 2, 3, 4 edges: exactly the edges of the previous `create` request
  followed by those of the `continue` requests since, at all four step boundaries. An
  edge has `source` (`type: anthropic_tool`, `id`, `tool_name`), `action: called_by`,
  `destination` (`type: claude_code_session`, `id`), `trigger` (`type: tool_use`,
  `tool_use_id`). `destination.id` is the session id; `source.id` is one value in every
  edge of the run and appears nowhere else in the log. The other `data_flow` keys
  (`session`, `derived_from`, `complete`) are equal in all ten requests. Rule R7 as
  worded does not mention this list; `verify` checks it under R7.
- Affects: T2 (R7)

## F-078 — Where each part of a request comes from: first `create`, later `create`, `continue`
- Observed: 2026-12-03, Claude Code 2.1.333, auth kind api_key (and oauth where said), model `claude-haiku-5-5`
- Evidence: logs/20261203T110919Z-C1-C5 and logs/20261202T133149Z-C1-C5: extract/*.request.json, extract/*.request.meta.json, extract/*.message.json, response headers in the dump (paths, names and counts only)
- Detail: K = the three kinds: F first `create`, L later `create`, C `continue`.
  (a) Client, unchanged for the whole session: `model`, `max_tokens`, `stream`,
  `thinking`, `context_management`, `output_config`, `metadata.user_id` (a JSON string
  of `device_id`, `account_uuid`, `session_id`) in F, L, C; `system[1..3]` and `tools` in
  F, L (absent in C); the request headers apart from `content-length` and the four
  named in (f).
  (b) Client, new with each step: the prompt — `messages[0]` in F (a `user` message of
  two text blocks, three under the subscription), the last `user` message in L (a
  string); the system-role message after it (one text block; in F it also has the key
  `output_config` and is long, later ones are 49 characters); the one cache marker of a
  request, always on the last system-role message. In C the client adds the system-role
  message after the tool results, with the marker. In L the earlier prompts and
  system-role messages come back unchanged, the system-role ones as strings (R2).
  (c) Model-made, sent back by the client: in L only — every `assistant` message of the
  session, as assembled from the responses: `text`, `thinking` with `signature`,
  `tool_use` with `id`, `name`, `input`, `caller`. F and C carry none.
  (d) Tool results: `tool_result` blocks (`tool_use_id`, `content`, `is_error`) in a
  `user` message — new in C, repeated as history in L, none in F.
  (e) Server-made ids. `diagnostics.previous_message_id` (L, C; null in F) and
  `thread.previous_message_id` (C), and under the subscription
  `data_flow.previous_message_ids[0]` (L, C): the message id of the previous response.
  `cc_prev_req` in the billing line `system[0].text` (L, C; absent in F): the
  `request-id` header of the previous response. `tool_result.tool_use_id` (C, L),
  `tool_use.id` (L), and under the subscription `data_flow.edges[].trigger.tool_use_id`
  (C, L): the id of a `tool_use` block of a response — the previous response in C, any
  earlier one in L. `thinking.signature` (L): from the response that held the block.
  (f) Client-made ids and counters. Session id: one value for the session — header
  `x-claude-code-session-id`, `metadata.user_id` → `session_id`, and under the
  subscription `data_flow.session.id` and `data_flow.edges[].destination.id`. Prompt
  id: one value per step — header `x-claude-code-prompt-id` and `cc_prompt_id` in the
  billing line. `cc_turn_index`: one value per step, the same in the `create` and the
  `continue` requests of a step. `cch`: new in every request, found nowhere else.
  `x-client-request-id` header: new in every request, found nowhere else.
  `x-claude-code-prev-tool-durations` header: C only, new each time. `cc_version`,
  `cc_entrypoint`, `cc_turn_origin`, `cc_prompt_index`, `anthropic-dispatch-id`: one
  value in all ten requests. `x-claude-code-sandy-plover`: two values over ten requests.
  (g) Ids in `messages` that point at a block of the same body: in L every
  `tool_result.tool_use_id` names a `tool_use.id` in an earlier `assistant` message of
  the same body (4 of 4 in the last `create` request). In C none does: the `tool_use`
  block is in the previous response only, which the request names by
  `thread.previous_message_id`. F has no such id.
- Affects: replay (task 015: which fields a session replay must fill from its own responses)

## F-079 — Strict replay of a tool-calling first record: accepted, same input total, same tool, another command
- Observed: 2026-12-03, replay with the API key, recording `claude-haiku-5-5` (dev), auth kind api_key
- Evidence: logs/20261203T110919Z-C1-C5/replay/001/01, compare_replay.json
- Detail: one request, record 1 (the `create` request of step 1, 55,063 bytes), sent 58 s
  after the original. Status 200, a complete stream of 40 events, no
  `anthropic-thinking-prefix-mismatch` header: D1.1.1 PASS. Input / cache creation /
  cache read: original 2/5,471/13,524, replay 2/0/18,995; total 18,997 in both: D2.1.1
  PASS. Output tokens 241 in both. D3.1 and D4.1 SKIP (one attempt; no text answer).
  The replay decided as the recording did: `stop_reason: tool_use`, one `tool_use` block,
  tool `Bash` — same tool name: yes; same input: no. The input keys are the same
  (`command`, `description`), `description` is equal, `command` differs (259 characters
  recorded, 253 replayed). Response header names equal those of the original response
  apart from `content-encoding` (the replay asks for no compression).
- Affects: D1, D2, D3

## F-080 — Fed with the recorded answers and ids, the session builder gives back every recorded request byte for byte
- Observed: 2026-12-03, offline, Claude Code 2.1.333 and earlier, auth kinds api_key and oauth
- Evidence: every recording under logs/ (20 runs: A1, A1-A2, A1-A5, C1…C5, C1-C5, C4, one made by hand), extract/*.request.json and extract/*.message.json
- Detail: `tools/session.py` puts a request together from the session's own requests and
  responses by rule R7 (shared code with `verify`), with what the client supplied taken
  from the recorded request at the same place. With the recorded answers, the recorded
  message and request ids, the recorded session id and prompt ids in place of own ones,
  it rebuilds 75 of 75 recorded requests byte for byte (first `create`, later `create`
  and `continue`; with and without `data_flow`). A recorded body also re-serialises to
  its own bytes (compact JSON, non-ASCII kept) in every request checked (29 of 29, four runs). In a first request the
  new session id and prompt id replace values of the same length: the body keeps its size.
- Affects: replay (the session replay sends what Claude Code would send), S1, S2

## F-081 — Session replay, acceptance: 56 of 56 requests accepted, whatever their kind; tokens spent
- Observed: 2026-12-03, replay with the API key, recordings `claude-haiku-5-5` (dev), auth kinds api_key and oauth
- Evidence: logs/20261202T120214Z-A1-A5, logs/20261203T110919Z-C1-C5, logs/20261203T110857Z-C4, logs/20261202T133149Z-C1-C5: session/*/session.json, session/*/*/request.json, compare_replay.json
- Detail: 12 sessions over four recordings, 56 requests, each answered with status 200 and
  a stream that runs to `message_stop`; no `error` event, no unknown type, no
  `anthropic-thinking-prefix-mismatch` header; no 429 or 529, so no repeat. By kind:
  12 first `create` requests (2 of them damaged), 22 later `create` requests, 22
  `continue` requests. Every body passed the check before sending: no recorded id, no
  assistant message that the session had not received itself; no own answer was equal
  to a recorded one. S1 PASS in 10 of 10 undamaged sessions (9 strict, 1 adapted).
  Spent over the 56 requests: input 112, cache creation 61,473, cache read 1,052,119
  (input total 1,113,704), output 17,520 tokens.
- Affects: S1

## F-082 — The first request of a session counts the recorded input total, although session id and prompt id are new
- Observed: 2026-12-03, replay with the API key, recordings `claude-haiku-5-5` (dev)
- Evidence: the four runs of F-081: session/*/01/request.json, response.body; compare_replay.json rows S2, S2a
- Detail: 10 of 10 undamaged first requests have the recorded total: 18,327 (A1-A5), 18,997
  (C1-C5, key), 19,943 (C4), 17,789 (C1-C5, subscription, adapted). The body differs
  from the recorded one in the session id (in `metadata.user_id`; under the subscription
  also `data_flow.session.id`) and in `cc_prompt_id`, and has the recorded length. Input /
  cache creation / cache read: in the first session of each key recording the split is
  the recorded one (2/6,363/11,962; 2/5,471/13,524; 2/6,417/13,524), although the
  recordings were 2 h and 25 h old; the second and third sessions, seconds later, read
  everything from cache (2/0/18,325 and so on) under another session id and prompt id.
  The adapted first request: 2/6,781/11,006 against 2/4,808/12,979 recorded.
- Affects: S2

## F-083 — A later request's input total differs from the recorded one by exactly the difference in output tokens of the answers before it
- Observed: 2026-12-03, replay with the API key, recordings `claude-haiku-5-5` (dev)
- Evidence: the four runs of F-081: usage in session/*/*/response.body against extract/*.message.json; compare_replay.json, details of S2
- Detail: for every request after the first, (replay total − recorded total) equals
  (sum of `output_tokens` of the session's answers so far − the same sum over the recorded
  answers up to that place): 44 of 44 requests (A1-A5 12, C1-C5 key 15, C4 8, C1-C5
  adapted 9), later `create` and `continue` alike, with thinking blocks in the answers or
  without. The differences themselves: −41…+113 (A1-A5), −210…+39 (C key), −84…+108
  (adapted). The difference in characters of the answers has in places the other sign. So the
  part of the input that the client supplied counts the same in the replay and in the
  recording at every place of the script that a session reached.
- Affects: S2 (a later request can be checked exactly: recorded total plus the difference in output tokens)

## F-084 — Session outcomes: category A follows the script in 15 of 15 steps; with the key, no category C session runs through without a further tool call
- Observed: 2026-12-03, replay with the API key, recordings `claude-haiku-5-5` (dev)
- Evidence: the four runs of F-081: session/*/session.json; compare_replay.json rows S3, S3a
- Detail: A1-A5, three sessions: 5 of 5 steps follow in each. C1-C5 with the key, three
  sessions: session 1 diverged in step 1 (record 2), session 2 followed steps 1–2 and
  diverged in step 3 (record 6), session 3 followed steps 1–4 and diverged in step 5
  (record 10); per step, sessions that follow of those that reached it: 2 of 3, 2 of 2,
  1 of 2, 1 of 1, 0 of 1. C4 with the key, one step of four requests: sessions 1 and 2
  diverged at record 4, session 3 ended early at record 3 (text where the recording
  called `Bash` a third time). C1-C5 from the subscription, adapted, one session: 5 of 5
  steps follow. All five divergences are of one kind: the replay calls `Bash` once more
  where the recorded step ended with text; no other tool name, no other number of calls.
  Tool calls that followed the script (same tool, recorded result sent): 9, 8 and 5; with
  an input identical to the recorded one: 0 of 9, 0 of 8, 1 of 5; with an identical
  `command`: 1 of 9, 0 of 8, 1 of 5 (the input keys, `command` and `description`, are the
  same in all 22). Similarity of the command to the recorded one (difflib ratio):
  0.05–1.00.
- Affects: S3, category gate (the `dev` item asks for one of three sessions without divergence)

## F-085 — Final answers of the session steps: category A is within the D4 measure in all five steps
- Observed: 2026-12-03, replay with the API key, recording `claude-haiku-5-5` (dev), auth kind api_key
- Evidence: logs/20261202T120214Z-A1-A5/compare_replay.json rows S4.1–S4.5; the C runs rows S4, S4a
- Detail: A1-A5, three sessions with a text answer in every step: S4 PASS in 5 of 5.
  Median word-set similarity recording–replay against the lowest replay–replay:
  0.515/0.524, 0.648/0.549, 0.467/0.296, 0.294/0.232, 0.410/0.365 (the tight form holds
  in steps 2–5). Characters, recorded and the three replays: 132 and 200, 152, 208; 1,761
  and 1,670, 1,876, 1,907; 372 and 386, 423, 298; 392 and 462, 500, 344; 3,056 and 2,271,
  3,057, 3,592. Category C: S4 is SKIP in every step, since no step has three sessions
  with a text answer (C1-C5 key: 2, 2, 1, 1, 0; C4: 1, the session that ended early;
  adapted: 1 per step, lengths 663, 671, 141, 227, 510 against 682, 628, 123, 258, 523).
- Affects: S4

## F-086 — A session's own thinking block, echoed in a later full request, is accepted without the prefix-mismatch header
- Observed: 2026-12-03, replay with the API key, recordings `claude-haiku-5-5` (dev)
- Evidence: the four runs of F-081: session/*/*/request.body (block types of assistant messages), response headers in request.json
- Detail: 19 later `create` requests carry one or two `thinking` blocks with the signature
  that the session's own response held (A1-A5: requests 3–5 of each session, 9 in all;
  C1-C5 key: 6; C1-C5 adapted: 4). All 19 were answered with status 200 and without the
  header `anthropic-thinking-prefix-mismatch`. The text before such a block in the
  history is the session's own, not the recorded one. A `continue` request carries no
  assistant message and so no thinking block.
- Affects: S1

## F-087 — A `continue` request with the session's own ids is accepted; it reads from cache what its predecessor read and wrote
- Observed: 2026-12-03, replay with the API key, recordings `claude-haiku-5-5` (dev)
- Evidence: logs/20261203T110919Z-C1-C5, logs/20261203T110857Z-C4, logs/20261202T133149Z-C1-C5: session/*/*/request.json with kind continue
- Detail: 22 of 22 `continue` requests accepted (9, 8 and 5). Each names the message id of
  the session's previous response in `thread.previous_message_id` and
  `diagnostics.previous_message_id`, the `request-id` header of that response in
  `cc_prev_req`, and the ids of the session's own `tool_use` blocks in its `tool_result`
  blocks (under the subscription also in `data_flow.edges` and
  `data_flow.previous_message_ids`); the result content is the recorded one. The body has
  the recorded length (ids have the same length). Usage: `cache_read_input_tokens` equals
  cache creation plus cache read of the session's previous request, as in the recording;
  22 of 22; the total against the recorded total as in F-083 (key −210…+39, adapted
  −84…+99).
- Affects: S1, S2

## F-088 — Age of the recordings at the session replays: 2 hours and about a day, no difference in acceptance
- Observed: 2026-12-03, replay with the API key, recordings `claude-haiku-5-5` (dev)
- Evidence: `recording_age_seconds` in session/*/*/request.json of the four runs of F-081
- Detail: A1-A5 (key): 25 h 13 min to 25 h 14 min. C1-C5 (key): 2 h 07 min to 2 h 08 min.
  C4 (key): 2 h 09 min. C1-C5 (subscription): 23 h 46 min. All requests accepted at every age;
  the first request has the recorded total at every age (F-082). A session replay
  names no id of the recorded session, so nothing the server may still hold of that
  session is referred to.
- Affects: S1, S2

## F-089 — The adapted session on a subscription recording: accepted in all ten requests, follows all five steps
- Observed: 2026-12-03, replay with the API key, recording `claude-haiku-5-5` (dev), auth kind oauth
- Evidence: logs/20261202T133149Z-C1-C5/session/01, compare_replay.json rows S1a–S4a
- Detail: one session with `--adapt oauth-to-key` (`oauth-2025-04-20` removed from
  `anthropic-beta` in each request), 10 requests: 5 `create`, 5 `continue`, all status
  200. `data_flow` went out with own ids: `session.id` and `edges[].destination.id` the
  new session id, `previous_message_ids` and `edges[].trigger.tool_use_id` from the
  session's own responses; `edges[].source` as recorded (its `id` is one value in all
  five subscription recordings that have edges: it names the tool, not the session).
  S1a PASS, S2a PASS (17,789 in both), S3a PASS in 5 of 5 steps, S4a SKIP (one session).
  Against the sessions on the key recording of the same scenario: this one follows the
  script throughout, those three diverge (F-084); 1 of 5 tool inputs identical against
  0 of 9; later totals +12…+108 and −84 against −210…+20, by the rule of F-083 in both.
- Affects: S1–S4 (adapted rows)

## F-090 — SK: a damaged first request is accepted and counted differently
- Observed: 2026-12-03, replay with the API key, recordings `claude-haiku-5-5` (dev), auth kind api_key
- Evidence: logs/20261202T120214Z-A1-A5/session/04, logs/20261203T110919Z-C1-C5/session/04; compare_replay.json row SK.4 of each
- Detail: `halve-system-message` on the first request of a session (new session id and
  prompt id, the first system-role message cut to half). Both requests: status 200, a
  complete stream, no `anthropic-thinking-prefix-mismatch` header. Input total 16,124
  against 18,327 recorded (A1-A5, body 47,631 bytes against 53,905) and 17,247 against
  18,997 (C1-C5, 50,177 against 55,063). SK PASS in both. The damaged C request was
  answered with the recorded kind of decision, a tool call.
- Affects: SK

## F-091 — The rule of F-083 holds on `claude-sonnet-5-5`: 4 of 4 later requests; on haiku it holds in 37 of 37 requests that follow an answer with a thinking block
- Observed: 2026-12-04, replay with the API key (`--autonomous`), recording `claude-sonnet-5-5` (confirm), auth kind api_key
- Evidence: logs/20261202T120357Z-A1-A5/replay_autonomous/01; compare_replay.json, details of S2.1; the four runs of F-081 judged again
- Detail: one session, five requests. First request: 16,594 input tokens in the replay and in
  the recording (2 / 4,630 / 11,962 in both, a cold cache). Later requests, replay total
  against recorded total: 16,627 / 16,627, 17,547 / 17,495, 17,700 / 17,645, 17,899 /
  17,824; the differences 0, +52, +55, +75 are the differences in summed `output_tokens` of
  the answers before each request, exactly. No answer of this session carries a thinking
  block (the recording has one, in its last answer, after which nothing is sent), so sonnet
  does not say whether a thinking block changes the rule. The haiku sessions do: in 37 of
  their 44 later requests an answer before the request, own or recorded, has a thinking
  block, and the rule holds in 37 of 37. S2 as now worded, on every stored session: 59
  requests judged (15, 18, 11 and 10 on the runs of F-081, 5 here), all as predicted.
- Affects: S2

## F-092 — Category C on `claude-sonnet-5-5` with the key: the same loop as on haiku; system-role messages stop after the second prompt
- Observed: 2026-12-04, Claude Code 2.1.333, auth kind api_key, model `claude-sonnet-5-5` (confirm), scenario C1-C5
- Evidence: logs/20261204T105446Z-C1-C5: extract/index.json, extract/*.request.json, extract/*.message.json, verify.json, steps/*/stdout.jsonl, scratch/*.json; against logs/20261203T110919Z-C1-C5 (F-074, F-075)
- Detail: as on haiku: 10 inference requests, two in every step, 5 of them `continue`; only
  `Bash` called, input keys `command`, `description`, one call per step; 15 tools offered;
  16 `anthropic-beta` values; 12 top-level keys in a `create` request, 11 in a `continue`
  request; every request after the first reads from cache what the previous one read plus
  wrote, and the first reads 13,524. Sizes: `create` 55,111–61,325 bytes, `continue`
  1,084–2,560. Usage, input / cache creation / cache read / output: 2/5,558/13,524/129,
  2/662/19,082/226, 2/385/19,744/113, 2/275/20,129/306, 4/335/20,404/113,
  2/164/20,739/47, 4/71/20,903/108, 2/212/20,974/63, 4/77/21,186/108, 2/227/21,263/216.
  Different from haiku: no answer has a thinking block (haiku: 4 of 10); the whole
  conversation holds 3 system-role messages (after the prompt of step 1, after the tool
  result of step 1, after the prompt of step 2) against one after every prompt and every
  batch of tool results on haiku (10); from then on a request ends with a `user` message
  and that message's last block carries the cache marker: the prompt's text block in a
  `create` request (records 5, 7, 9; these three count 4 input tokens, not 2), the
  `tool_result` block in a `continue` request (records 4, 6, 8, 10; `messages` has one
  entry there, not two). The category A recording on sonnet shows the same: one
  system-role message, then the marker on the prompt. Step 3 created one file; the
  fixture's 16 files are unchanged in every listing. Every step exit code 0. Cost by the
  CLI's count: 0.1936 USD for the five steps (haiku: 0.0137).
- Affects: T2 (see F-093), category gate (`confirm` item of C)

## F-093 — A cache marker on a `tool_result` block is gone when the block comes back as history; no rule covers it, and `verify` fails three T2 rows on the sonnet recording
- Observed: 2026-12-04, Claude Code 2.1.333, auth kind api_key, model `claude-sonnet-5-5` (confirm)
- Evidence: logs/20261204T105446Z-C1-C5/verify.json (rows T2.4, T2.6, T2.8), extract/*.request.json (keys and positions only)
- Detail: `verify`: 27 rows, 24 PASS, 3 FAIL. The three failing rows are the pairs
  `continue` -> `create` of steps 2->3, 3->4 and 4->5; each has one difference that no
  rule covers, `messages[9]`, `messages[13]` and `messages[17]`
  `.content[0].cache_control: removed`. The block is the `tool_result` that the
  `continue` request before had sent with `cache_control: {type: ephemeral}` (F-092); in
  the next `create` request it stands in the history without the key. Rule R2 covers the
  same move for a prompt and for a system-role message (one text block with the marker
  against a string), not for a `tool_result` block. The pair of steps 1->2 passes, with
  the rule counts of haiku (R2 x2, R3 x1, R4 x1): there the marker was still on a
  system-role message. The failing pairs count R2 x1, R3 x1, R4 x1; the five `continue`
  pairs R3 x1, R4 x1, R6 x4 as on haiku. P1, P2 x5, T1, T3 x5 and T4 x5 pass (T4: 5 of 5
  tool results equal the CLI's event). No rule was changed. `replay` refuses the
  recording both ways (`verify did not pass on this recording: FAIL in T2.4, T2.6,
  T2.8`), so nothing of it was replayed. On haiku the case does not occur: the marker is
  always on a system-role message (F-070).
- Affects: T2 (R2 or R7 needs a decision), replay (the session builder uses the same rule code), category gate

## F-094 — Session outcomes on sonnet: category A follows the script in 5 of 5 steps; category C has no session
- Observed: 2026-12-04, replay with the API key (`--autonomous`), recording `claude-sonnet-5-5` (confirm)
- Evidence: logs/20261202T120357Z-A1-A5/replay_autonomous/01/session.json; compare_replay.json rows S1.1, S3.*, S4.*
- Detail: one session on the recording A1-A5: 5 requests, each status 200 with a complete
  stream and without the `anthropic-thinking-prefix-mismatch` header; 5 of 5 steps follow
  (text where the recording has text; the category has no tools, so no tool input to
  compare). The answer of step 1 says exactly what the recorded one says (13 output
  tokens both); the session sent it as its own history in the 4 requests after it, and the
  second request has the recorded length to the byte. S1, S2, SC PASS, S3 PASS x5, S4
  SKIP x5 (one session). Recording 46 h 48 min old. On haiku (F-084) category A followed
  in 15 of 15 steps. Category C on sonnet: no session was sent (F-093), so the
  comparison with the haiku divergences of F-084 is open.
- Affects: S1–S4, category gate (`confirm` item of A)

## F-095 — Coverage: in every run replayed as a session so far, every place of the script was sent in at least one session
- Observed: 2026-12-04, on the sessions stored by tasks 015 and 016
- Evidence: compare_replay.json, row SC (SCa) and its details, of the five runs named below
- Detail: places of the script sent, per session: A1-A5 haiku 5, 5, 5 of 5; C1-C5 haiku
  with the key 2, 6, 10 of 10; C4 haiku with the key 4, 4, 3 of 4; C1-C5 from the
  subscription, adapted, 10 of 10; A1-A5 sonnet 5 of 5. SC PASS on all five. The three
  category C sessions on the key recording, each of which diverged (F-084), cover the
  script together; the third alone reaches all ten places, since it diverged at the last
  one. A session that ended a step early (C4, session 3) did not send the last place of
  that step; the other two sessions did.
- Affects: SC, category gate (`dev` item)

## F-096 — Verbatim replay of `continue` records a day after the recording: 5 of 5 rejected with 404 `not_found_error`
- Observed: 2026-12-04, replay with the API key (`--verbatim --all`), recording `claude-haiku-5-5` (dev), auth kind api_key
- Evidence: logs/20261203T110919Z-C1-C5/replay_verbatim/{002,004,006,008,010}/01; compare_replay.json rows D1c
- Detail: records 2, 4, 6, 8 and 10, each sent byte for byte as recorded, 23 h 46 min after
  the recording. Each carries no assistant message and 3 server-made ids (a message id,
  in `thread.previous_message_id` and `diagnostics.previous_message_id`, a request id in
  the billing line, a `tool_use` id). All five: HTTP 404, `content-type:
  application/json`, a body of 308 bytes with the keys `type`, `error` (`type`,
  `message`, `details`) and `request_id`; error type `not_found_error`; message, verbatim
  and the same in all five: "No thread state was found for the requested
  `previous_message_id`. Replay the full conversation with `thread: {"type": "create"}`
  to start a new Thread." Rows D1c FAIL x5, D2c and D3c SKIP. No request was accepted, so
  there is no input total, no decision and no response to set against a session's
  `continue` request. A session's `continue` request, which names the session's own
  response of seconds before, was accepted 22 times of 22 (F-087). The same on a fresh
  recording was not tried: the recording made for it did not pass `verify` (F-093). So
  the rejection is observed at an age of about a day and not explained.
- Affects: D1c, replay (a `continue` record cannot be looked at on its own a day later)

## F-097 — Verbatim replay of later `create` records in category C: accepted with the recorded input total; the recorded tool in 5 of 5, the recorded input in 1 of 5
- Observed: 2026-12-04, replay with the API key (`--verbatim --all`), recording `claude-haiku-5-5` (dev), auth kind api_key
- Evidence: logs/20261203T110919Z-C1-C5/replay_verbatim/{001,003,005,007,009}; compare_replay.json rows D1, D2, D3
- Detail: records 1, 3, 5, 7 and 9, byte for byte as recorded; the later ones carry 2, 4, 6
  and 8 recorded assistant messages, 1–4 recorded thinking signatures and 3–6 server-made
  ids. D1 PASS in 5 of 5: status 200, a complete stream, no
  `anthropic-thinking-prefix-mismatch` header. D2 PASS in 5 of 5: 18,997, 19,860, 20,617,
  20,986 and 21,464 input tokens, as recorded. The split differs: record 1 wrote 5,471
  and read 13,524, as recorded (a cold cache); each later record read what the `create`
  record before it in the batch had read plus written (18,995, 19,858, 20,615, 20,984)
  and wrote 863, 757, 369 and 478, where the recording read more, the `continue` request
  in between having extended the cache. The rejected `continue` records (F-096) left the
  cache as it was. Decision: `tool_use` with `Bash` in 5 of 5, as recorded; input
  identical to the recorded one in 1 of 5 (record 9), similarity of the inputs 0.35–1.00;
  a thinking block in the answer of records 5 and 7, where the recording has one, and in
  no other. D3.1 FAIL (two attempts of record 1 by now, both with another input); D3 and
  D4 SKIP for the other records (one attempt each).
- Affects: D1, D2, D3 (verbatim rows; not counted for the gate)

## F-098 — Task 016: 15 replay requests and one recording; tokens and the CLI's cost
- Observed: 2026-12-04, API key
- Evidence: usage in logs/20261202T120357Z-A1-A5/replay_autonomous, logs/20261203T110919Z-C1-C5/replay_verbatim, logs/20261204T105446Z-C1-C5/extract/*.message.json and steps/*/stdout.jsonl
- Detail: replay requests: 5 in one session on sonnet (all accepted; input 18, cache
  creation 9,360, cache read 76,989, output 2,962) and 10 verbatim on haiku (5 accepted:
  input 10, cache creation 7,938, cache read 93,976, output 1,095; 5 rejected with 404,
  no usage). No 429, no 529, no repeat. The recording on sonnet, ten requests: input 26,
  cache creation 7,966, cache read 197,948, output 1,429; cost by the CLI's count 0.0224,
  0.0322, 0.0392, 0.0458 and 0.0541 USD for the five steps, 0.1936 USD in all.
- Affects: budget

## F-099 — Rule R1 applies in three pairs of one recording, the sonnet recording of category C; with it that recording passes `verify`, and the builder gives back 85 of 85 recorded requests
- Observed: 2026-12-04, offline, on all 21 recordings on disk (extract format 3)
- Evidence: logs/20261204T105446Z-C1-C5/verify.json rows T2.4, T2.6, T2.8; verify.json of the other 20 recordings; the builder fed with the recorded answers and ids on each recording
- Detail: R1 (a `tool_result` block sent with `cache_control` stands in the history of a
  later `create` request without it) is counted once in each of the three `continue` ->
  `create` pairs of steps 2->3, 3->4 and 4->5 of the sonnet recording: `R1 x1, R2 x1, R3
  x1, R4 x1`. The recording now passes all 27 rows. In the other 20 recordings R1 is
  counted nowhere, and every row and every rule count is what it was (the T1 row names
  the new index, nothing else differs): there the cache marker is always on a
  system-role message or on a prompt. The fourth marked `tool_result` block of the
  sonnet recording, that of record 10, is never sent again. The offline check of F-080,
  with the same rule in the builder: 85 of 85 recorded requests come back byte for byte
  (75 as before, and the 10 of the sonnet recording).
- Affects: T2 (R1), replay (the autonomous builder)

## F-100 — Category C on sonnet as an autonomous session: 10 of 10 requests accepted, all five steps follow, the rule of F-083 holds in 9 of 9
- Observed: 2026-12-04, replay with the API key (`--autonomous`), recording `claude-sonnet-5-5` (confirm), auth kind api_key
- Evidence: logs/20261204T105446Z-C1-C5/replay_autonomous/01; compare_replay.json rows S1.1, S2.1, S3.*, SC
- Detail: one session, 43 min after the recording: 5 `create` and 5 `continue` requests,
  each status 200 with a complete stream, no `anthropic-thinking-prefix-mismatch`
  header; before sending, no recorded id and no recorded answer in any body. First
  request 19,084 input tokens, as recorded (2 / 5,558 / 13,524 in both). Later requests,
  replay total against recorded total: +0, +44, +44, +58, +58, +62, +65, +67, +51, each
  the difference in summed output tokens of the answers before it: 9 of 9, the five
  `continue` requests and the four later `create` requests alike. S1, S2, SC PASS (10 of
  10 places), S3 PASS x5, S4 SKIP (one session). Every step follows: `Bash` where the
  recording called `Bash`, text where it ended; no divergence, no step ended early.
  Tool input identical to the recorded one in 3 of 5 calls (steps 1–3; similarity of
  the other two 0.81 and 0.83). The `continue` bodies have the recorded length to the
  byte (2,560, 1,330, 1,084, 1,204, 1,238), with the cache marker on the `tool_result`
  block as recorded. No answer has a thinking block. Against haiku (F-084): there all
  three sessions on the key recording called `Bash` once more somewhere and 0 of 9
  inputs were identical; here one session ran through.
- Affects: S1–S4, SC, category gate (`confirm` item of C)

## F-101 — Verbatim replay of later `create` records on sonnet: accepted with the recorded input total; the recorded tool in 5 of 5, the recorded input in 3 of 5
- Observed: 2026-12-04, replay with the API key (`--verbatim --all`), recording `claude-sonnet-5-5` (confirm), 43 min old
- Evidence: logs/20261204T105446Z-C1-C5/replay_verbatim/{001,003,005,007,009}/01; compare_replay.json rows D1, D2
- Detail: records 1, 3, 5, 7 and 9, byte for byte as recorded; the later ones carry 2, 4, 6
  and 8 recorded assistant messages, no thinking signature (the recording has none) and
  3–6 server-made ids. D1 PASS in 5 of 5; D2 PASS in 5 of 5: 19,084, 20,131, 20,743,
  20,978 and 21,267 input tokens, as recorded. Decision: `tool_use` with `Bash` in 5 of
  5; input identical to the recorded one in 3 of 5 (records 1, 3, 9), similarity of the
  other two 0.95 and 0.86. Cache creation / read: 0 / 19,082 (warm from the session a
  minute before), 385 / 19,744, 610 / 20,129, 235 / 20,739, 289 / 20,974. D3 and D4 SKIP
  (one attempt each).
- Affects: D1, D2, D3 (verbatim rows; not counted for the gate)

## F-102 — A recorded `continue` request is never accepted verbatim: 400 "already been continued" seconds after the recording, 404 "no thread state" from 10 minutes on
- Observed: 2026-12-04, replay with the API key (`--verbatim`), auth kind api_key, models `claude-haiku-5-5` and `claude-sonnet-5-5`
- Evidence: logs/20261204T113912Z-C4/replay_verbatim/{002,003,004}/{01,02}, logs/20261204T105446Z-C1-C5/replay_verbatim/{002,004,006,008,010}/01, and the five attempts of F-096; compare_replay.json rows D1c
- Detail: 16 attempts on 13 `continue` records, each byte for byte as recorded; none
  accepted. By age of the recorded request when the attempt left:
  7, 9 and 10 s (new recording C4 on haiku, 3 records): HTTP 400, error type
  `invalid_request_error`, message, verbatim: "The requested `previous_message_id` has
  already been continued. Each response `id` may be continued at most once; continue
  from the Thread's most recent response `id`." (body 333 bytes).
  640, 643 and 643 s, that is 10 min 40 s (the same 3 records once more): HTTP 404,
  `not_found_error`, "No thread state was found for the requested
  `previous_message_id`. Replay the full conversation with `thread: {"type":
  "create"}` to start a new Thread." (308 bytes).
  43 min (sonnet recording, 5 records): the same 404. 23 h 46 min (haiku, 5 records,
  F-096): the same 404.
  Both answers have the keys `type`, `error` (`type`, `message`, `details`) and
  `request_id`. So the server stops holding the thread state between 10 s and 10 min
  40 s after the request; and while it holds it, a recorded `continue` request is
  refused all the same, because the response it names was continued once already, by
  that very request in the recorded session. That holds for the last `continue` record
  of a step too. With no acceptance there is no input total, no decision and no cache
  reading to set against the recording. The first record of the new recording, sent
  10 s after it was made: status 200, 18,993 input tokens as recorded, cache 0 written
  and 18,991 read. A session's own `continue` request, which names the session's own
  last response, is accepted: 22 of 22 on haiku (F-087), 5 of 5 on sonnet (F-100).
- Affects: D1c (a `continue` record cannot be looked at on its own at any age), replay (only the autonomous way sends a `continue` request that is accepted)

## F-103 — Task 017: 27 replay requests and one recording; tokens and the CLI's cost
- Observed: 2026-12-04, API key
- Evidence: usage in logs/20261204T105446Z-C1-C5/replay_autonomous and replay_verbatim, logs/20261204T113912Z-C4/replay_verbatim, extract/*.response.message.json and steps/*/stdout.jsonl of the new recording
- Detail: replay requests: 10 in one session on sonnet (all accepted; input 26, cache
  creation 8,017, cache read 198,346, output 1,531); 10 verbatim on sonnet (5 accepted:
  input 16, cache creation 1,519, cache read 100,668, output 573; 5 rejected, no
  usage); 7 verbatim on the new haiku recording (1 accepted: input 2, cache creation 0,
  cache read 18,991, output 315; 6 rejected). No 429, no 529, no repeat. The new
  recording, C4 on haiku with the key, one step of four requests (one `create`, three
  `continue`), three `Bash` calls, a thinking block in each of the four answers: input
  8, cache creation 7,438, cache read 72,500, output 1,375; cost by the CLI's count
  0.0023 USD. `verify`: 9 rows, all PASS.
- Affects: budget
