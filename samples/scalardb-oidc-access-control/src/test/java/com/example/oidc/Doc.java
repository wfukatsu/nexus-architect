package com.example.oidc;

import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

/** JPA entity over oidcns.docs. It does not map the data tag column: the policy fills it. */
@Entity
@Table(schema = "oidcns", name = "docs")
class Doc {
  @Id private String id;
  private String body;

  protected Doc() {}

  Doc(String id, String body) {
    this.id = id;
    this.body = body;
  }

  String getId() {
    return id;
  }

  String getBody() {
    return body;
  }
}
