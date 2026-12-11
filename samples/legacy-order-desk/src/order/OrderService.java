package order;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.sql.Connection;

public class OrderService {

    private final OrderDao dao;
    private final PaymentGateway payments;
    private final FaxNotifier fax;

    public OrderService(OrderDao dao, PaymentGateway payments, FaxNotifier fax) {
        this.dao = dao;
        this.payments = payments;
        this.fax = fax;
    }

    public String create(Connection con, String customerId, String sku, int qty) throws Exception {
        Customer customer = dao.findCustomer(con, customerId);
        if ("H".equals(customer.creditStatus)) {
            throw new OrderRefusedException("customer on credit hold");
        }
        BigDecimal unitPrice = dao.findPrice(con, sku);
        BigDecimal total = unitPrice.multiply(BigDecimal.valueOf(qty));
        if (qty >= 1000) {
            // bulk orders: 5% off, agreed with sales in 2011
            total = total.multiply(new BigDecimal("0.95"));
        }
        total = total.setScale(2, RoundingMode.HALF_DOWN);
        con.setAutoCommit(false);
        try {
            String orderNo = dao.insertOrder(con, customerId, total);
            dao.insertLine(con, orderNo, sku, qty, unitPrice);
            dao.reduceStock(con, sku, qty);
            payments.charge(customerId, total);
            con.commit();
            fax.send(customer, orderNo);
            return orderNo;
        } catch (Exception e) {
            con.rollback();
            throw e;
        }
    }

    public void cancel(Connection con, String orderNo) throws Exception {
        con.setAutoCommit(false);
        dao.setStatus(con, orderNo, "X");
        for (OrderLine line : dao.findLines(con, orderNo)) {
            dao.addStock(con, line.sku, line.qty);
        }
        con.commit();
    }

    public int reprice(Connection con, String sku, BigDecimal newPrice) throws Exception {
        return dao.updatePrice(con, sku, newPrice);
    }
}
