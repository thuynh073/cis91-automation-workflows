# Week 08 — E-commerce Order Fulfillment Coordinator

Lab: a production-grade order processor — input validation, retry logic, an
error output path, a dead-letter style error monitor, and two Data Tables.
Two workflows, both in the Personal project.

**Author:** Tat Thang Huynh (TH)

## Links

- **Order Fulfillment Coordinator:** https://n8n-cis091.codislabs.club/workflow/xMzGqkdwoteDxgyF
- **Order Error Monitor:** https://n8n-cis091.codislabs.club/workflow/1T3LDosdBTNRIgz6
- **Production webhook:** `POST https://n8n-cis091.codislabs.club/webhook/th-order`
- **Repository:** https://github.com/thuynh073/cis91-automation-workflows

## Files

| File | What it is |
|---|---|
| `order-fulfillment-coordinator.json` | Main workflow (13 nodes), exported from n8n. |
| `order-error-monitor.json` | Error workflow (3 nodes), exported from n8n. |
| `tests/test1-valid-standard.json` … `test5-invalid-bad-item.json` | The five validation/processing payloads. |
| `../../build_order_fulfillment.py` | Regenerates both workflow JSONs (prints to stdout). |

## Workflow 1 — Order Fulfillment Coordinator

```
Receive Order (Webhook POST /th-order, respond with Respond node)
      │
      ▼
Validate Order (Code, Run Once for Each Item)
      │
      ▼
Validation Check (If: {{ $json.validation_passed }} is true)
   true │                                    │ false
        ▼                                    ▼
  Calculate Totals (Code)            Error Response (Set:
        │                              status/message/errors)
        ▼                                    │
  Generate Packing Slip (Code)               ▼
        │                              Respond 400 (First Incoming
        ▼                               Item, code 400)
  Notify Warehouse (HTTP POST, retry x3 / 1000 ms,
        │           On Error: Continue using error output)
   ok   │                                    │ error
        ▼                                    ▼
  Warehouse Notified (Set)        Warehouse Notification Failed (Set)
        └──────────────┬─────────────────────┘
                       ▼
              Combine Paths (Merge, Append, 2 inputs)
                       ▼
                  Log Order (Data Table, manual column mapping)
                       ▼
                  Respond 200 (JSON)
```

| Node | Type | Config |
|---|---|---|
| Receive Order | Webhook | `POST /th-order`, Respond: Using 'Respond to Webhook' Node |
| Validate Order | Code | **Run Once for Each Item**; lab code verbatim — required fields, per-item product/quantity/price, payment status |
| Validation Check | If | `{{ $json.validation_passed }}` boolean **is true** |
| Error Response | Set | `status=error`, `message=Order validation failed`, `errors` (Array) = `{{ $json.validation_errors }}` |
| Respond 400 | Respond to Webhook | First Incoming Item, **Response Code 400** |
| Calculate Totals | Code | Line totals, subtotal, 7.75% CA tax, shipping $15.99 express / $5.99 standard, rounded total |
| Generate Packing Slip | Code | Text packing slip from `items_detailed` |
| Notify Warehouse | HTTP Request | `POST https://jsonplaceholder.typicode.com/posts`, JSON body built with `JSON.stringify`, **Retry On Fail: 3 tries / 1000 ms**, **On Error: Continue (using error output)** |
| Warehouse Notified | Set (JSON mode) | `{ ...$('Generate Packing Slip').item.json, warehouse_notified: true }` |
| Warehouse Notification Failed | Set (JSON mode) | same order + `warehouse_notified: false`, `warehouse_error` |
| Combine Paths | Merge | Append, 2 inputs — notified → input 1, failed → input 2 |
| Log Order | Data Table | Insert row → `TH Order Log`, **Map Each Column Manually** |
| Respond 200 | Respond to Webhook | JSON `{status, order_id, total, warehouse_notified}` read from `$('Combine Paths').item.json`, code 200 |

## Workflow 2 — Order Error Monitor

```
Error Trigger → Format Error (Set) → Log Error (Data Table, Map Automatically)
```

`Format Error` maps `workflow_name` ← `$json.workflow.name`,
`error_message` ← `$json.execution.error.message`,
`execution_id` ← `$json.execution.id`, `failed_at` ← `$now.toISO()` — exactly the
four columns of `TH Error Log`, so *Map Automatically* works.

Published, and selected in the Coordinator via **Settings → Error workflow**.

## Data Tables

| Table | ID | Columns |
|---|---|---|
| `TH Order Log` | `FTnPhZWTGtl71Te4` | `order_id`, `customer_name`, `email`, `items_count`, `subtotal`, `tax`, `total`, `shipping`, `warehouse_notified`, `processed_at` |
| `TH Error Log` | `cRV777BJS2NxLaeX` | `workflow_name`, `error_message`, `execution_id`, `failed_at` |

`Log Order` uses **Map Each Column Manually**: the order contains `customer`
(an object), `items`, `items_detailed` and `packing_slip`, none of which have
columns, so *Map Automatically* would fail with an unexpected object.

## Test runs

All tests hit the **production** URL of the published workflow
(`/webhook/th-order`), so the error workflow fires for the failing runs.

| # | What | Response | Execution |
|---|---|---|---|
| 1 | Valid standard order (ORD-001, 2 earbuds + case) | `200` `{"status":"ok","order_id":"ORD-001","total":86.77,"warehouse_notified":true}` | 4066 |
| 2 | Valid express order (ORD-002, $229.99 lenses) | `200` `{"total":263.8,"warehouse_notified":true}` — shipping $15.99 vs $5.99 | 4067 |
| 3 | Missing items (ORD-003) | `400` `errors: ["Missing customer email","No items in order","Invalid payment status"]` | 4068 |
| 4 | Missing customer info (ORD-004) | `400` `errors: ["Missing customer name","Missing customer email","Invalid payment status"]` | 4069 |
| 5 | Bad item data (ORD-005) | `400` `errors: ["Item 1: missing product name","Item 1: invalid quantity","Item 1: invalid price", …]` | 4070 |
| 6 | Warehouse down (404 URL, On Error: Continue) | `200` `{"status":"ok","total":86.77,"warehouse_notified":false}` after 3 tries | 4071 |
| 7 | Unhandled failure (404 URL, On Error: Stop Workflow) | no order summary, `HTTP 500`; coordinator **error**, `TH Error Log` row written by the monitor | 4072 → monitor 4073 |
| — | Post-restore smoke test (real URL back) | `200` `warehouse_notified: true` | 4074 |

### Verified totals

Test 1 — packing slip output, execution 4066:

```
================================
PACKING SLIP - ORD-001
================================
Customer: Alice Johnson
Email: alice@example.com
Shipping: standard

Items:
  2x Wireless Earbuds @ $29.99 = $59.98
  1x Phone Case @ $14.99 = $14.99

Subtotal: $74.97
Tax: $5.81
Shipping: $5.99
TOTAL: $86.77
================================
```

Test 2 — one item at $229.99, express: subtotal 229.99, tax 17.82,
shipping **15.99** (vs 5.99 standard), total **263.80**.

### Test 6 — the error output path

`Notify Warehouse` retried the 404 three times, then handed the order to its
red error output: `Warehouse Notification Failed` re-attached the packing-slip
order with `warehouse_notified: false`, the merge passed it through, `TH Order
Log` recorded the row with `warehouse_notified = false`, and the caller still
got a clean `200`.

### Test 7 — the error monitor

With **On Error: Stop Workflow** the 404 killed the execution (4072). Because
`Order Error Monitor` is published and set as the Coordinator's error workflow,
it ran immediately (4073) and wrote:

```json
{
  "workflow_name": "Order Fulfillment Coordinator",
  "error_message": "The resource you are requesting could not be found",
  "execution_id": "4072",
  "failed_at": "2026-12-02T03:54:54.119Z"
}
```

Afterwards the real URL and **Continue (using error output)** were restored and
the workflow re-published (execution 4074 confirms the restore).

## Execution history left on the server

| Execution | Status | What it was |
|---|---|---|
| 4066 | success | Test 1, valid standard order |
| 4067 | success | Test 2, valid express order |
| 4068 | success | Test 3, missing items → 400 |
| 4069 | success | Test 4, missing customer → 400 |
| 4070 | success | Test 5, bad item data → 400 |
| 4071 | success | Test 6, warehouse 404 → error output, `warehouse_notified: false` |
| 4072 | **error** | Test 7, unhandled 404 (Stop Workflow) |
| 4073 | success | *(Order Error Monitor)* logged 4072 to `TH Error Log` |
| 4074 | success | Smoke test after restoring the real URL |

## Notes / lessons

- **Two outputs on two different node types.** The If node's false branch is
  output **index 1**, and an HTTP Request node with *Continue (using error
  output)* grows a second output that is also index 1. Both need
  `"main": [[...], [...]]` in the JSON — wiring both targets into one output
  array would run both branches on every order.
- **Merging one-live-path.** Only one of the two warehouse Set nodes ever runs,
  and Merge (Append) simply passes along whichever arrives, so the log and the
  response are identical for both outcomes.
- **Respond 200 reads from `Combine Paths`.** The Data Table node's output is
  the stored row (`order_id`, `created_at`, …), not the order, so referencing
  `$json.total` there would be empty.
- **Error workflow only fires for published runs.** Tests 6 and 7 had to go to
  the production URL; runs started from the editor never trigger it.
- No credentials are stored in this repo. Both exported JSONs contain node
  parameters, the Data Table ids and the error-workflow id only.
