CREATE OR REPLACE TRIGGER trg_order_audit
AFTER UPDATE OF status ON orders
FOR EACH ROW
BEGIN
  INSERT INTO order_audit (order_no, old_status, new_status, changed_at)
  VALUES (:OLD.order_no, :OLD.status, :NEW.status, SYSDATE);
END;
/

CREATE OR REPLACE TRIGGER trg_stock_not_negative
BEFORE UPDATE OF qty ON stock
FOR EACH ROW
BEGIN
  IF :NEW.qty < 0 THEN
    RAISE_APPLICATION_ERROR(-20001, 'stock would go negative');
  END IF;
END;
/
