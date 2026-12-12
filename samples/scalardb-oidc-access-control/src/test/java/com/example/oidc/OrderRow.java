package com.example.oidc;

import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

/** JPA entity over ordns.orders, a table under no ABAC policy. */
@Entity
@Table(schema = "ordns", name = "orders")
class OrderRow {
  @Id private String id;
  private String body;

  protected OrderRow() {}

  OrderRow(String id, String body) {
    this.id = id;
    this.body = body;
  }

  String getBody() {
    return body;
  }
}
