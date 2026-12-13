# `migration-adapters.json` and a scenario — shape

The schema is `skills/common/system-migration/schemas/v7/migration-adapters.schema.json`; this is a
valid example to copy from: a legacy system driven through a command line and its database, and a
target driven through an authenticated HTTP API. Field rules are `rules/migration/system-migration-verification.md` §12.

```json
{
  "schema_version": 7,
  "generated_at": "2026-12-10T10:00:00Z",
  "generated_by": "generate-migration-adapters",
  "canonical": {
    "actions": [
      {
        "name": "place_order",
        "input": [
          "customer",
          "item",
          "quantity"
        ],
        "response": [
          "order_ref",
          "total"
        ],
        "contracts": [
          "BCT-001",
          "BCT-002",
          "BCT-004"
        ]
      },
      {
        "name": "cancel_order",
        "input": [
          "order_ref"
        ],
        "response": [
          "status"
        ],
        "contracts": [
          "BCT-003"
        ]
      }
    ],
    "entities": [
      {
        "name": "customer",
        "key": [
          "customer"
        ],
        "fields": [
          "customer",
          "on_hold"
        ]
      },
      {
        "name": "stock",
        "key": [
          "item"
        ],
        "fields": [
          "item",
          "unit_price",
          "on_hand"
        ]
      },
      {
        "name": "order",
        "key": [
          "order_ref"
        ],
        "fields": [
          "order_ref",
          "customer",
          "item",
          "quantity",
          "status",
          "total"
        ]
      }
    ],
    "effects": [
      {
        "name": "order_event",
        "fields": [
          "type",
          "order_ref"
        ]
      }
    ],
    "errors": [
      "credit_hold",
      "insufficient_stock",
      "not_cancellable"
    ]
  },
  "adapters": [
    {
      "id": "ADP-001",
      "title": "Legacy order desk, through its command line and its database",
      "system": "legacy",
      "purpose": "verification",
      "environment": "offline",
      "location": "generated/migration-adapters/legacy",
      "transports": [
        {
          "name": "desk",
          "kind": "cli",
          "command": [
            "${env:ORDER_DESK_PYTHON}",
            "systems/legacy_app.py",
            "${env:ORDER_DESK_LEGACY_DB}"
          ],
          "timeout_seconds": 20
        },
        {
          "name": "db",
          "kind": "db",
          "driver": "sqlite",
          "database": "${env:ORDER_DESK_LEGACY_DB}"
        }
      ],
      "outbound": [
        {
          "name": "fax modem",
          "mode": "stub",
          "note": "The fax is written to fax_log and never dialled"
        },
        {
          "name": "payment gateway",
          "mode": "blocked"
        }
      ],
      "reset": [
        {
          "transport": "db",
          "file": "sql/legacy-reset.sql"
        }
      ],
      "prepare": [
        {
          "entity": "customer",
          "encode": [
            {
              "field": "on_hold",
              "map": [
                {
                  "canonical": true,
                  "raw": "H"
                },
                {
                  "canonical": false,
                  "raw": "A"
                }
              ]
            }
          ],
          "call": {
            "transport": "db",
            "sql": "insert into customers (cust_id, credit_status) values (?, ?)",
            "params": [
              "${row.customer}",
              "${row.on_hold}"
            ]
          }
        },
        {
          "entity": "stock",
          "call": {
            "transport": "db",
            "sql": "insert into items (item_id, unit_price, stock) values (?, ?, ?)",
            "params": [
              "${row.item}",
              "${row.unit_price}",
              "${row.on_hand}"
            ]
          }
        }
      ],
      "actions": [
        {
          "action": "place_order",
          "calls": [
            {
              "transport": "desk",
              "args": [
                "place",
                "${input.customer}",
                "${input.item}",
                "${input.quantity}"
              ]
            }
          ],
          "response": {
            "fields": [
              {
                "field": "order_ref",
                "from": "orderNo",
                "cast": "string"
              },
              {
                "field": "total",
                "from": "total",
                "cast": "decimal"
              }
            ],
            "ignore": [
              {
                "path": "debug",
                "reason": "Diagnostic output of the legacy command; no business meaning"
              }
            ]
          },
          "errors": [
            {
              "when": {
                "exit_code": 3
              },
              "error": "credit_hold"
            },
            {
              "when": {
                "exit_code": 4
              },
              "error": "insufficient_stock"
            }
          ]
        },
        {
          "action": "cancel_order",
          "calls": [
            {
              "transport": "desk",
              "args": [
                "cancel",
                "${input.order_ref}"
              ]
            }
          ],
          "response": {
            "fields": [
              {
                "field": "status",
                "from": "st",
                "map": [
                  {
                    "raw": "X",
                    "canonical": "cancelled"
                  },
                  {
                    "raw": "N",
                    "canonical": "placed"
                  }
                ]
              }
            ],
            "ignore": [
              {
                "path": "orderNo",
                "reason": "Echo of the input"
              }
            ]
          },
          "errors": [
            {
              "when": {
                "exit_code": 5
              },
              "error": "not_cancellable"
            }
          ]
        }
      ],
      "state": [
        {
          "entity": "customer",
          "call": {
            "transport": "db",
            "sql": "select cust_id, credit_status, fax_no from customers"
          },
          "projection": {
            "fields": [
              {
                "field": "customer",
                "from": "cust_id"
              },
              {
                "field": "on_hold",
                "from": "credit_status",
                "map": [
                  {
                    "raw": "H",
                    "canonical": true
                  },
                  {
                    "raw": "A",
                    "canonical": false
                  }
                ]
              }
            ],
            "ignore": [
              {
                "path": "fax_no",
                "reason": "Contact data, outside the canonical model of this migration"
              }
            ]
          }
        },
        {
          "entity": "stock",
          "call": {
            "transport": "db",
            "sql": "select item_id, unit_price, stock from items"
          },
          "projection": {
            "fields": [
              {
                "field": "item",
                "from": "item_id"
              },
              {
                "field": "unit_price",
                "from": "unit_price",
                "cast": "decimal"
              },
              {
                "field": "on_hand",
                "from": "stock",
                "cast": "integer"
              }
            ]
          }
        },
        {
          "entity": "order",
          "call": {
            "transport": "db",
            "sql": "select order_id, cust_id, item_id, qty, status, total_cents from orders"
          },
          "projection": {
            "fields": [
              {
                "field": "order_ref",
                "from": "order_id",
                "cast": "string"
              },
              {
                "field": "customer",
                "from": "cust_id"
              },
              {
                "field": "item",
                "from": "item_id"
              },
              {
                "field": "quantity",
                "from": "qty",
                "cast": "integer"
              },
              {
                "field": "status",
                "from": "status",
                "map": [
                  {
                    "raw": "N",
                    "canonical": "placed"
                  },
                  {
                    "raw": "X",
                    "canonical": "cancelled"
                  }
                ]
              },
              {
                "field": "total",
                "from": "total_cents",
                "cast": "decimal",
                "scale": 2
              }
            ]
          }
        }
      ],
      "effects": [
        {
          "effect": "order_event",
          "unobservable": "The legacy system publishes no events"
        }
      ]
    },
    {
      "id": "ADP-002",
      "title": "Target order service, through its REST API",
      "system": "target",
      "purpose": "verification",
      "environment": "offline",
      "location": "generated/migration-adapters/target",
      "transports": [
        {
          "name": "api",
          "kind": "http",
          "base_url": "${env:ORDER_TARGET_URL}",
          "timeout_seconds": 20
        },
        {
          "name": "db",
          "kind": "db",
          "driver": "sqlite",
          "database": "${env:ORDER_TARGET_DB}"
        }
      ],
      "outbound": [
        {
          "name": "payment gateway",
          "mode": "blocked"
        },
        {
          "name": "message broker",
          "mode": "stub",
          "note": "Events stay in the outbox table"
        }
      ],
      "reset": [
        {
          "transport": "db",
          "file": "sql/target-reset.sql"
        }
      ],
      "prepare": [
        {
          "entity": "customer",
          "encode": [
            {
              "field": "on_hold",
              "map": [
                {
                  "canonical": true,
                  "raw": 1
                },
                {
                  "canonical": false,
                  "raw": 0
                }
              ]
            }
          ],
          "call": {
            "transport": "db",
            "sql": "insert into customer (id, on_hold) values (?, ?)",
            "params": [
              "${row.customer}",
              "${row.on_hold}"
            ]
          }
        },
        {
          "entity": "stock",
          "call": {
            "transport": "db",
            "sql": "insert into product (sku, price, on_hand) values (?, ?, ?)",
            "params": [
              "${row.item}",
              "${row.unit_price}",
              "${row.on_hand}"
            ]
          }
        }
      ],
      "actions": [
        {
          "action": "place_order",
          "calls": [
            {
              "transport": "api",
              "method": "POST",
              "path": "/orders",
              "headers": {
                "Authorization": "Bearer ${env:ORDER_TARGET_TOKEN}"
              },
              "body": {
                "customerId": "${input.customer}",
                "sku": "${input.item}",
                "quantity": "${input.quantity}"
              }
            }
          ],
          "response": {
            "fields": [
              {
                "field": "order_ref",
                "from": "id"
              },
              {
                "field": "total",
                "from": "total",
                "cast": "decimal"
              }
            ],
            "ignore": [
              {
                "path": "_links",
                "reason": "Hypermedia links; navigation, not an outcome"
              }
            ]
          },
          "errors": [
            {
              "when": {
                "status": 409,
                "contains": "CREDIT_HOLD"
              },
              "error": "credit_hold"
            },
            {
              "when": {
                "status": 409,
                "contains": "INSUFFICIENT_STOCK"
              },
              "error": "insufficient_stock"
            }
          ]
        },
        {
          "action": "cancel_order",
          "calls": [
            {
              "transport": "api",
              "method": "POST",
              "path": "/orders/${input.order_ref}/cancel",
              "headers": {
                "Authorization": "Bearer ${env:ORDER_TARGET_TOKEN}"
              }
            }
          ],
          "response": {
            "fields": [
              {
                "field": "status",
                "from": "state",
                "map": [
                  {
                    "raw": "CANCELLED",
                    "canonical": "cancelled"
                  },
                  {
                    "raw": "PLACED",
                    "canonical": "placed"
                  }
                ]
              }
            ],
            "ignore": [
              {
                "path": "id",
                "reason": "Echo of the input"
              }
            ]
          },
          "errors": [
            {
              "when": {
                "status": 409,
                "contains": "NOT_CANCELLABLE"
              },
              "error": "not_cancellable"
            }
          ]
        }
      ],
      "state": [
        {
          "entity": "customer",
          "call": {
            "transport": "db",
            "sql": "select id, on_hold from customer"
          },
          "projection": {
            "fields": [
              {
                "field": "customer",
                "from": "id"
              },
              {
                "field": "on_hold",
                "from": "on_hold",
                "map": [
                  {
                    "raw": 1,
                    "canonical": true
                  },
                  {
                    "raw": 0,
                    "canonical": false
                  }
                ]
              }
            ]
          }
        },
        {
          "entity": "stock",
          "call": {
            "transport": "db",
            "sql": "select sku, price, on_hand from product"
          },
          "projection": {
            "fields": [
              {
                "field": "item",
                "from": "sku"
              },
              {
                "field": "unit_price",
                "from": "price",
                "cast": "decimal"
              },
              {
                "field": "on_hand",
                "from": "on_hand",
                "cast": "integer"
              }
            ]
          }
        },
        {
          "entity": "order",
          "call": {
            "transport": "db",
            "sql": "select id, customer_id, sku, quantity, state, total from purchase_order"
          },
          "projection": {
            "fields": [
              {
                "field": "order_ref",
                "from": "id"
              },
              {
                "field": "customer",
                "from": "customer_id"
              },
              {
                "field": "item",
                "from": "sku"
              },
              {
                "field": "quantity",
                "from": "quantity",
                "cast": "integer"
              },
              {
                "field": "status",
                "from": "state",
                "map": [
                  {
                    "raw": "PLACED",
                    "canonical": "placed"
                  },
                  {
                    "raw": "CANCELLED",
                    "canonical": "cancelled"
                  }
                ]
              },
              {
                "field": "total",
                "from": "total",
                "cast": "decimal"
              }
            ]
          }
        }
      ],
      "effects": [
        {
          "effect": "order_event",
          "call": {
            "transport": "api",
            "method": "GET",
            "path": "/admin/outbox",
            "headers": {
              "Authorization": "Bearer ${env:ORDER_TARGET_TOKEN}"
            }
          },
          "rows": "events",
          "projection": {
            "fields": [
              {
                "field": "type",
                "from": "type"
              },
              {
                "field": "order_ref",
                "from": "orderId"
              }
            ]
          }
        }
      ]
    }
  ]
}
```

## What a binding may contain

| Where | Allowed |
|---|---|
| a call | `${input.<field>}`, `${env:NAME}`; in `prepare` also `${row.<field>}`. Values reach SQL through `params`, never inside the statement |
| a projection field | `from` (a path such as `total`, `lines[0].sku`), and one of `cast` or `map`; `scale` with `cast: decimal` when the raw value counts 10^-scale units (integer cents: `scale` 2) |
| `ignore` | a path the system returns that has no business meaning, with the reason; it covers everything below it |
| `unobservable` | a canonical field, entity or effect this system cannot show, with the reason |
| `errors` | `when` with any of `status`, `exit_code`, `contains`; all that are given have to match |
| a `db` call that observes | `SELECT a, b AS c FROM ...` — no expression, function or `CASE` in the column list |

## A scenario file

```json
{
  "id": "place-and-cancel",
  "contracts": [
    "BCT-001",
    "BCT-003"
  ],
  "initial_state": {
    "customer": [
      {
        "customer": "C-100",
        "on_hold": false
      },
      {
        "customer": "C-200",
        "on_hold": true
      }
    ],
    "stock": [
      {
        "item": "A-1",
        "unit_price": "3.335",
        "on_hand": 10
      }
    ]
  },
  "steps": [
    {
      "name": "place",
      "action": "place_order",
      "input": {
        "customer": "C-100",
        "item": "A-1",
        "quantity": 3
      }
    },
    {
      "name": "cancel",
      "action": "cancel_order",
      "input": {
        "order_ref": "${steps.place.response.order_ref}"
      }
    }
  ]
}
```

`initial_state` rows carry exactly the canonical fields of their entity. A step's `input` carries
exactly the inputs of its action. `${steps.<name>.response.<field>}` takes a value an earlier step
returned on the system being run, so the same file runs on both.
