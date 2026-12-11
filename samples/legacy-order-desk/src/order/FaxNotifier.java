package order;

public class FaxNotifier {

    private final FaxGateway gateway;

    public FaxNotifier(FaxGateway gateway) {
        this.gateway = gateway;
    }

    /** Called after commit: a failure here does not undo the order. */
    public void send(Customer customer, String orderNo) {
        if (customer.faxNo == null) {
            return;
        }
        gateway.send(customer.faxNo, "Order " + orderNo + " received");
    }
}
