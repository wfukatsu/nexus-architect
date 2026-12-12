package com.example.probe;

import org.springframework.data.annotation.Id;
import org.springframework.data.relational.core.mapping.Column;
import org.springframework.data.relational.core.mapping.Table;

/** Spring Data JDBC aggregate over inventory_svc.reservations. */
@Table("reservations")
record Reservation(
    @Id @Column("reservation_id") String reservationId,
    @Column("item_id") String itemId,
    int quantity) {}
