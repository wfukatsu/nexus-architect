package com.example.probe;

import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;

interface StockRepository extends JpaRepository<Stock, String> {

  /** A derived query: not a primary-key read, so ScalarDB runs it as a scan. */
  List<Stock> findByQuantityGreaterThan(int quantity);
}
