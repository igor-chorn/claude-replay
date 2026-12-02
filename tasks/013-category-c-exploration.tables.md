# Tables for report 013

Structure only: row ids, results, JSON paths, kinds, JSON types and lengths. No recorded text, no tool output.

## `verify` rows per recording

| Recording | Steps | Inference requests | Rows | PASS | FAIL | FAIL rows |
|---|---|---|---|---|---|---|
| `20261202T133049Z-C1` | 1 | 2 | 6 | 5 | 1 | T2.1 |
| `20261202T133109Z-C2` | 1 | 2 | 6 | 5 | 1 | T2.1 |
| `20261202T133116Z-C3` | 1 | 2 | 6 | 5 | 1 | T2.1 |
| `20261202T133122Z-C4` | 1 | 5 | 9 | 5 | 4 | T2.1, T2.2, T2.3, T2.4 |
| `20261202T133138Z-C5` | 1 | 2 | 6 | 5 | 1 | T2.1 |
| `20261202T133149Z-C1-C5` | 5 | 10 | 22 | 13 | 9 | T2.1, T2.2, T2.3, T2.4, T2.5, T2.6, T2.7, T2.8, T2.9 |

All other rows of every recording are PASS: P1, P2.<step>, T1, T2.0, T3.<step>.

## Every failing row

Pair kind: the `thread.type` of the two requests. Differences are those no rule covers, counted by top-level key.

| Recording | Row | Records | Steps | Pair kind | Differences | By top-level key | Rules applied | Rules violated |
|---|---|---|---|---|---|---|---|---|
| C1 | T2.1 | 1→2 | 1→1 | create → continue | 17 | data_flow 1, messages 10, system 3, thread 2, tools 1 | R3 x1, R4 x1, R5 x1 | — |
| C2 | T2.1 | 1→2 | 1→1 | create → continue | 17 | data_flow 1, messages 10, system 3, thread 2, tools 1 | R3 x1, R4 x1, R5 x1 | — |
| C3 | T2.1 | 1→2 | 1→1 | create → continue | 17 | data_flow 1, messages 10, system 3, thread 2, tools 1 | R3 x1, R4 x1, R5 x1 | — |
| C4 | T2.1 | 1→2 | 1→1 | create → continue | 22 | data_flow 2, messages 14, system 3, thread 2, tools 1 | R3 x1, R4 x1, R5 x1 | — |
| C4 | T2.2 | 2→3 | 1→1 | continue → continue | 9 | data_flow 2, messages 5, thread 1, tools 1 | R3 x1, R4 x1, R5 x1 | — |
| C4 | T2.3 | 3→4 | 1→1 | continue → continue | 7 | data_flow 1, messages 4, thread 1, tools 1 | R3 x1, R4 x1, R5 x1 | — |
| C4 | T2.4 | 4→5 | 1→1 | continue → continue | 7 | data_flow 1, messages 4, thread 1, tools 1 | R3 x1, R4 x1, R5 x1 | — |
| C5 | T2.1 | 1→2 | 1→1 | create → continue | 17 | data_flow 1, messages 10, system 3, thread 2, tools 1 | R3 x1, R4 x1, R5 x1 | — |
| C1-C5 | T2.1 | 1→2 | 1→1 | create → continue | 17 | data_flow 1, messages 10, system 3, thread 2, tools 1 | R3 x1, R4 x1, R5 x1 | — |
| C1-C5 | T2.2 | 2→3 | 1→2 | continue → create | 22 | messages 16, system 3, thread 2, tools 1 | R3 x1, R4 x1, R5 x1 | R2 x1 |
| C1-C5 | T2.3 | 3→4 | 2→2 | create → continue | 23 | data_flow 1, messages 16, system 3, thread 2, tools 1 | R3 x1, R4 x1, R5 x1 | R2 x1 |
| C1-C5 | T2.4 | 4→5 | 2→3 | continue → create | 26 | data_flow 2, messages 18, system 3, thread 2, tools 1 | R3 x1, R4 x1, R5 x1 | R2 x1 |
| C1-C5 | T2.5 | 5→6 | 3→3 | create → continue | 30 | data_flow 2, messages 22, system 3, thread 2, tools 1 | R3 x1, R4 x1, R5 x1 | R2 x1 |
| C1-C5 | T2.6 | 6→7 | 3→4 | continue → create | 29 | data_flow 3, messages 20, system 3, thread 2, tools 1 | R3 x1, R4 x1, R5 x1 | R2 x1 |
| C1-C5 | T2.7 | 7→8 | 4→4 | create → continue | 37 | data_flow 3, messages 28, system 3, thread 2, tools 1 | R3 x1, R4 x1, R5 x1 | R2 x1 |
| C1-C5 | T2.8 | 8→9 | 4→5 | continue → create | 32 | data_flow 4, messages 22, system 3, thread 2, tools 1 | R3 x1, R4 x1, R5 x1 | R2 x1 |
| C1-C5 | T2.9 | 9→10 | 5→5 | create → continue | 44 | data_flow 4, messages 34, system 3, thread 2, tools 1 | R3 x1, R4 x1, R5 x1 | R2 x1 |

## A pair inside a step (`create` → `continue`): C1, row T2.1, records 1→2

| JSON path | Kind | In | Before → after |
|---|---|---|---|
| `messages[0].content[0].type` | changed | user message, `text` block | string of 4 → string of 11 |
| `messages[0].content[0].text` | removed | user message, `text` block | string of 647 → absent |
| `messages[0].content[0].tool_use_id` | added | user message, `text` block | absent → string of 30 |
| `messages[0].content[0].content` | added | user message, `text` block | absent → string of 360 |
| `messages[0].content[0].is_error` | added | user message, `text` block | absent → boolean |
| `messages[0].content[1]` | removed | user message, `text` block | object of 2 → absent |
| `messages[0].content[2]` | removed | user message, `text` block | object of 2 → absent |
| `messages[1].content[0].text` | changed | system message, `text` block | string of 9751 → string of 1776 |
| `messages[1].output_config` | removed | system message | object of 1 → absent |
| `messages[2]` | removed | assistant message | object of 2 → absent |
| `system[1]` | removed | `text` block | object of 2 → absent |
| `system[2]` | removed | `text` block | object of 3 → absent |
| `system[3]` | removed | `text` block | object of 3 → absent |
| `tools` | removed | — | array of 14 → absent |
| `data_flow.edges[0]` | added | — | absent → object of 4 |
| `thread.type` | changed | `create` block | string of 6 → string of 8 |
| `thread.previous_message_id` | added | `create` block | absent → string of 28 |

## A pair inside a step with two tool results, and a later one (`continue` → `continue`): C4, rows T2.1 and T2.2

| JSON path | Kind | In | Before → after |
|---|---|---|---|
| `messages[0].content[0].type` | changed | user message, `text` block | string of 4 → string of 11 |
| `messages[0].content[0].text` | removed | user message, `text` block | string of 647 → absent |
| `messages[0].content[0].tool_use_id` | added | user message, `text` block | absent → string of 30 |
| `messages[0].content[0].content` | added | user message, `text` block | absent → string of 496 |
| `messages[0].content[0].is_error` | added | user message, `text` block | absent → boolean |
| `messages[0].content[1].type` | changed | user message, `text` block | string of 4 → string of 11 |
| `messages[0].content[1].text` | removed | user message, `text` block | string of 581 → absent |
| `messages[0].content[1].content` | added | user message, `text` block | absent → string of 3070 |
| `messages[0].content[1].is_error` | added | user message, `text` block | absent → boolean |
| `messages[0].content[1].tool_use_id` | added | user message, `text` block | absent → string of 30 |
| `messages[0].content[2]` | removed | user message, `text` block | object of 2 → absent |
| `messages[1].content[0].text` | changed | system message, `text` block | string of 12373 → string of 49 |
| `messages[1].output_config` | removed | system message | object of 1 → absent |
| `messages[2]` | removed | assistant message | object of 2 → absent |
| `system[1]` | removed | `text` block | object of 2 → absent |
| `system[2]` | removed | `text` block | object of 3 → absent |
| `system[3]` | removed | `text` block | object of 3 → absent |
| `tools` | removed | — | array of 14 → absent |
| `data_flow.edges[0]` | added | — | absent → object of 4 |
| `data_flow.edges[1]` | added | — | absent → object of 4 |
| `thread.type` | changed | `create` block | string of 6 → string of 8 |
| `thread.previous_message_id` | added | `create` block | absent → string of 28 |

## C4, row T2.2, records 2→3

| JSON path | Kind | In | Before → after |
|---|---|---|---|
| `messages[0].content[0].tool_use_id` | changed | user message, `tool_result` block | string of 30 → string of 30 |
| `messages[0].content[0].content` | changed | user message, `tool_result` block | string of 496 → string of 434 |
| `messages[0].content[1]` | removed | user message, `tool_result` block | object of 4 → absent |
| `messages[1].content[0].text` | changed | system message, `text` block | string of 49 → string of 49 |
| `messages[2]` | removed | assistant message | object of 2 → absent |
| `tools` | added | — | absent → absent |
| `data_flow.edges[0].trigger.tool_use_id` | changed | `tool_use` block | string of 30 → string of 30 |
| `data_flow.edges[1]` | removed | — | object of 4 → absent |
| `thread.previous_message_id` | changed | `continue` block | string of 28 → string of 28 |

## A pair across a step boundary (`continue` → `create`): C1-C5, row T2.2, records 2→3

| JSON path | Kind | In | Before → after |
|---|---|---|---|
| `messages[0].content[0].tool_use_id` | removed | user message, `tool_result` block | string of 30 → absent |
| `messages[0].content[0].type` | changed | user message, `tool_result` block | string of 11 → string of 4 |
| `messages[0].content[0].content` | removed | user message, `tool_result` block | string of 360 → absent |
| `messages[0].content[0].is_error` | removed | user message, `tool_result` block | boolean → absent |
| `messages[0].content[0].text` | added | user message, `tool_result` block | absent → string of 647 |
| `messages[0].content[1]` | added | user message, `text` block | absent → object of 2 |
| `messages[0].content[2]` | added | user message, `text` block | absent → object of 2 |
| `messages[1].content` | R2 violated | system message | array of 1 → string of 12376 |
| `messages[1].output_config` | added | system message | absent → object of 1 |
| `messages[2].content[0].type` | changed | assistant message, `text` block | string of 4 → string of 8 |
| `messages[2].content[0].text` | removed | assistant message, `text` block | string of 682 → absent |
| `messages[2].content[0].id` | added | assistant message, `text` block | absent → string of 30 |
| `messages[2].content[0].name` | added | assistant message, `text` block | absent → string of 4 |
| `messages[2].content[0].input` | added | assistant message, `text` block | absent → object of 2 |
| `messages[2].content[0].caller` | added | assistant message, `direct` block | absent → object of 1 |
| `messages[5]` | added, no logged response produced it | assistant message | absent → object of 2 |
| `system[1]` | added | `text` block | absent → object of 2 |
| `system[2]` | added | `text` block | absent → object of 3 |
| `system[3]` | added | `text` block | absent → object of 3 |
| `tools` | added | — | absent → array of 14 |
| `thread.type` | changed | `continue` block | string of 8 → string of 6 |
| `thread.previous_message_id` | removed | `continue` block | string of 28 → absent |
