package com.example.oidc;

import org.springframework.data.annotation.Id;
import org.springframework.data.relational.core.mapping.Table;

/** Spring Data JDBC aggregate over ordns.orders. */
@Table(schema = "ordns", name = "orders")
record OrderRecord(@Id String id, String body) {}
