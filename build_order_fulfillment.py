#!/usr/bin/env python3
"""Build the CIS 91 week 08 lab workflows.

1. "Order Fulfillment Coordinator" — webhook -> validate -> route -> totals ->
   packing slip -> notify warehouse (retry + error output) -> log -> respond.
2. "Order Error Monitor" — Error Trigger -> Format Error -> log to TH Error Log.

Prints JSON: {"coordinator": {...}, "errorMonitor": {...}}.
No secrets here: Data Table ids, the warehouse URL and the error-workflow id
are passed in as flags.

Usage:
    python3 build_order_fulfillment.py \
        --order-table FTnPhZWTGtl71Te4 --error-table cRV777BJS2NxLaeX \
        > /tmp/order-workflows.json
"""
import argparse
import json
import uuid

INITIALS = "TH"
WEBHOOK_PATH = "th-order"          # shared server: initials required
WAREHOUSE_URL = "https://jsonplaceholder.typicode.com/posts"

uid = lambda: str(uuid.uuid4())


def conn(*targets):
    return {"main": [[{"node": t, "type": "main", "index": 0}] for t in targets]}


# ---------------------------------------------------------------- Step 2 code
VALIDATE_CODE = """// A webhook puts the JSON you POST under `body` (next to headers, params and query)
const order = $json.body ?? {};
const errors = [];

// Check required fields
if (!order.order_id) errors.push('Missing order_id');
if (!order.customer?.name) errors.push('Missing customer name');
if (!order.customer?.email) errors.push('Missing customer email');
if (!order.items || !Array.isArray(order.items) || order.items.length === 0) {
  errors.push('No items in order');
}

// Validate items
if (order.items && Array.isArray(order.items)) {
  order.items.forEach((item, i) => {
    if (!item.product) errors.push(`Item ${i + 1}: missing product name`);
    if (!item.quantity || item.quantity <= 0) errors.push(`Item ${i + 1}: invalid quantity`);
    if (!item.unit_price || item.unit_price <= 0) errors.push(`Item ${i + 1}: invalid price`);
  });
}

// Validate payment
if (!['confirmed', 'pending'].includes(order.payment_status)) {
  errors.push('Invalid payment status');
}

return {
  json: {
    ...order,
    validation_passed: errors.length === 0,
    validation_errors: errors,
    validated_at: new Date().toISOString()
  }
};"""

# ---------------------------------------------------------------- Step 4 code
TOTALS_CODE = """const order = $json;
const items = order.items.map(item => ({
  ...item,
  line_total: Math.round(item.quantity * item.unit_price * 100) / 100
}));

const subtotal = items.reduce((sum, item) => sum + item.line_total, 0);
const tax_rate = 0.0775; // CA sales tax
const tax = Math.round(subtotal * tax_rate * 100) / 100;
const shipping_cost = order.shipping === 'express' ? 15.99 : 5.99;
const total = Math.round((subtotal + tax + shipping_cost) * 100) / 100;

return {
  json: {
    ...order,
    items_detailed: items,
    subtotal: subtotal,
    tax: tax,
    shipping_cost: shipping_cost,
    total: total,
    processed_at: new Date().toISOString()
  }
};"""

SLIP_CODE = """const order = $json;
const itemLines = order.items_detailed.map(item =>
  `  ${item.quantity}x ${item.product} @ $${item.unit_price} = $${item.line_total}`
).join('\\n');

const slip = `
================================
PACKING SLIP - ${order.order_id}
================================
Customer: ${order.customer.name}
Email: ${order.customer.email}
Shipping: ${order.shipping}

Items:
${itemLines}

Subtotal: $${order.subtotal}
Tax: $${order.tax}
Shipping: $${order.shipping_cost}
TOTAL: $${order.total}
================================
Processed: ${order.processed_at}
`;

return { json: { ...order, packing_slip: slip.trim() } };"""


def set_assign(node_id, name, position, fields, include_other=False):
    return {
        "parameters": {
            "assignments": {
                "assignments": [
                    {"id": uid(), "name": f[0], "value": f[1], "type": f[2]} for f in fields
                ]
            },
            "includeOtherFields": include_other,
            "options": {},
        },
        "id": node_id,
        "name": name,
        "type": "n8n-nodes-base.set",
        "typeVersion": 3.4,
        "position": position,
    }


def set_raw(node_id, name, position, json_output):
    """Set node in JSON mode (Mode: JSON)."""
    return {
        "parameters": {"mode": "raw", "jsonOutput": json_output, "options": {}},
        "id": node_id,
        "name": name,
        "type": "n8n-nodes-base.set",
        "typeVersion": 3.4,
        "position": position,
    }


def coordinator(order_table_id, order_schema, warehouse_url=WAREHOUSE_URL, on_error="continueErrorOutput"):
    nodes = [
        {
            "parameters": {
                "httpMethod": "POST",
                "path": WEBHOOK_PATH,
                "responseMode": "responseNode",
                "options": {},
            },
            "id": uid(),
            "name": "Receive Order",
            "type": "n8n-nodes-base.webhook",
            "typeVersion": 2,
            "position": [-900, 0],
            "webhookId": uid(),
        },
        {
            "parameters": {"mode": "runOnceForEachItem", "jsCode": VALIDATE_CODE},
            "id": uid(),
            "name": "Validate Order",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [-680, 0],
        },
        {
            "parameters": {
                "conditions": {
                    "options": {
                        "caseSensitive": True,
                        "leftValue": "",
                        "typeValidation": "strict",
                        "version": 2,
                    },
                    "conditions": [
                        {
                            "id": uid(),
                            "leftValue": "={{ $json.validation_passed }}",
                            "rightValue": True,
                            "operator": {
                                "type": "boolean",
                                "operation": "true",
                                "singleValue": True,
                            },
                        }
                    ],
                    "combinator": "and",
                },
                "options": {},
            },
            "id": uid(),
            "name": "Validation Check",
            "type": "n8n-nodes-base.if",
            "typeVersion": 2.2,
            "position": [-460, 0],
        },
        # ---- false path ----------------------------------------------------
        set_assign(
            uid(),
            "Error Response",
            [-240, 200],
            [
                ("status", "error", "string"),
                ("message", "Order validation failed", "string"),
                ("errors", "={{ $json.validation_errors }}", "array"),
            ],
        ),
        {
            "parameters": {
                "respondWith": "firstIncomingItem",
                "options": {"responseCode": 400},
            },
            "id": uid(),
            "name": "Respond 400",
            "type": "n8n-nodes-base.respondToWebhook",
            "typeVersion": 1.1,
            "position": [0, 200],
        },
        # ---- true path -----------------------------------------------------
        {
            "parameters": {"mode": "runOnceForEachItem", "jsCode": TOTALS_CODE},
            "id": uid(),
            "name": "Calculate Totals",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [-240, -160],
        },
        {
            "parameters": {"mode": "runOnceForEachItem", "jsCode": SLIP_CODE},
            "id": uid(),
            "name": "Generate Packing Slip",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [-20, -160],
        },
        {
            "parameters": {
                "method": "POST",
                "url": warehouse_url,
                "sendBody": True,
                "specifyBody": "json",
                "jsonBody": (
                    '={{ JSON.stringify({title: "New Order: " + $json.order_id, '
                    "body: $json.packing_slip, userId: 1}) }}"
                ),
                "options": {},
            },
            "id": uid(),
            "name": "Notify Warehouse",
            "type": "n8n-nodes-base.httpRequest",
            "typeVersion": 4.5,
            "position": [200, -160],
            "retryOnFail": True,
            "maxTries": 3,
            "waitBetweenTries": 1000,
            "onError": on_error,
        },
        set_raw(
            uid(),
            "Warehouse Notified",
            [420, -280],
            "={{ { ...$('Generate Packing Slip').item.json, warehouse_notified: true } }}",
        ),
        set_raw(
            uid(),
            "Warehouse Notification Failed",
            [420, -40],
            "={{ { ...$('Generate Packing Slip').item.json, warehouse_notified: false, "
            "warehouse_error: 'Notification failed after 3 tries' } }}",
        ),
        {
            "parameters": {"mode": "append", "numberInputs": 2},
            "id": uid(),
            "name": "Combine Paths",
            "type": "n8n-nodes-base.merge",
            "typeVersion": 3,
            "position": [640, -160],
        },
        {
            "parameters": {
                "dataTableId": {
                    "__rl": True,
                    "value": order_table_id,
                    "mode": "list",
                    "cachedResultName": f"{INITIALS} Order Log",
                },
                "columns": {
                    "mappingMode": "defineBelow",
                    "value": {
                        "order_id": "={{ $json.order_id }}",
                        "customer_name": "={{ $json.customer.name }}",
                        "email": "={{ $json.customer.email }}",
                        "items_count": "={{ $json.items.length }}",
                        "subtotal": "={{ $json.subtotal }}",
                        "tax": "={{ $json.tax }}",
                        "total": "={{ $json.total }}",
                        "shipping": "={{ $json.shipping }}",
                        "warehouse_notified": "={{ $json.warehouse_notified }}",
                        "processed_at": "={{ $json.processed_at }}",
                    },
                    "matchingColumns": [],
                    "schema": order_schema,
                },
                "options": {},
            },
            "id": uid(),
            "name": "Log Order",
            "type": "n8n-nodes-base.dataTable",
            "typeVersion": 1,
            "position": [860, -160],
        },
        {
            "parameters": {
                "respondWith": "json",
                "responseBody": (
                    "={{ { status: 'ok', order_id: $('Combine Paths').item.json.order_id, "
                    "total: $('Combine Paths').item.json.total, "
                    "warehouse_notified: $('Combine Paths').item.json.warehouse_notified } }}"
                ),
                "options": {"responseCode": 200},
            },
            "id": uid(),
            "name": "Respond 200",
            "type": "n8n-nodes-base.respondToWebhook",
            "typeVersion": 1.1,
            "position": [1080, -160],
        },
    ]

    connections = {
        "Receive Order": conn("Validate Order"),
        "Validate Order": conn("Validation Check"),
        # output 0 = true (valid), output 1 = false (invalid)
        "Validation Check": conn("Calculate Totals", "Error Response"),
        "Error Response": conn("Respond 400"),
        "Calculate Totals": conn("Generate Packing Slip"),
        "Generate Packing Slip": conn("Notify Warehouse"),
        # Notify Warehouse: output 0 = success, output 1 = error output
        "Notify Warehouse": conn("Warehouse Notified", "Warehouse Notification Failed"),
        # merge input 0 = notified, input 1 = failed (only one runs per order)
        "Warehouse Notified": {
            "main": [[{"node": "Combine Paths", "type": "main", "index": 0}]]
        },
        "Warehouse Notification Failed": {
            "main": [[{"node": "Combine Paths", "type": "main", "index": 1}]]
        },
        "Combine Paths": conn("Log Order"),
        "Log Order": conn("Respond 200"),
    }

    return {
        "name": "Order Fulfillment Coordinator",
        "nodes": nodes,
        "connections": connections,
        "settings": {"executionOrder": "v1", "binaryMode": "separate"},
    }


def error_monitor(error_table_id):
    nodes = [
        {
            "parameters": {},
            "id": uid(),
            "name": "Error Trigger",
            "type": "n8n-nodes-base.errorTrigger",
            "typeVersion": 1,
            "position": [-220, 0],
        },
        set_assign(
            uid(),
            "Format Error",
            [0, 0],
            [
                ("workflow_name", "={{ $json.workflow.name }}", "string"),
                ("error_message", "={{ $json.execution.error.message }}", "string"),
                ("execution_id", "={{ $json.execution.id }}", "string"),
                ("failed_at", "={{ $now.toISO() }}", "string"),
            ],
        ),
        {
            "parameters": {
                "dataTableId": {
                    "__rl": True,
                    "value": error_table_id,
                    "mode": "list",
                    "cachedResultName": f"{INITIALS} Error Log",
                },
                "columns": {
                    "mappingMode": "autoMapInputData",
                    "value": {},
                    "matchingColumns": [],
                    "schema": [],
                },
                "options": {},
            },
            "id": uid(),
            "name": "Log Error",
            "type": "n8n-nodes-base.dataTable",
            "typeVersion": 1,
            "position": [220, 0],
        },
    ]

    return {
        "name": "Order Error Monitor",
        "nodes": nodes,
        "connections": {"Error Trigger": conn("Format Error"), "Format Error": conn("Log Error")},
        "settings": {"executionOrder": "v1", "binaryMode": "separate"},
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--order-table", required=True, help="Data Table id for TH Order Log")
    ap.add_argument("--error-table", required=True, help="Data Table id for TH Error Log")
    ap.add_argument("--order-schema", default="", help="JSON list of {id,name,type} for mapping")
    ap.add_argument("--warehouse-url", default=WAREHOUSE_URL)
    ap.add_argument("--on-error", default="continueErrorOutput",
                    choices=["continueErrorOutput", "stopWorkflow"])
    args = ap.parse_args()
    schema = json.loads(args.order_schema) if args.order_schema else []
    print(json.dumps({
        "coordinator": coordinator(args.order_table, schema, args.warehouse_url, args.on_error),
        "errorMonitor": error_monitor(args.error_table),
    }, indent=2))
