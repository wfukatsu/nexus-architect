package com.example.probe;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

/** JPA entity over inventory_svc.stock. The application supplies the key. */
@Entity
@Table(name = "stock")
class Stock {

  @Id
  @Column(name = "item_id")
  private String itemId;

  private int quantity;

  protected Stock() {}

  Stock(String itemId, int quantity) {
    this.itemId = itemId;
    this.quantity = quantity;
  }

  String getItemId() {
    return itemId;
  }

  int getQuantity() {
    return quantity;
  }

  void setQuantity(int quantity) {
    this.quantity = quantity;
  }
}
