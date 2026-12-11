package batch;

import java.sql.Connection;

/** Started by the operations job server; nothing in this repository calls it. */
public class ReconcileBatch {

    public static void main(String[] args) throws Exception {
        Connection con = Db.connect();
        // orders charged but never shipped are flagged for the order desk
        con.createStatement().executeUpdate(
            "UPDATE orders SET status = 'R' WHERE status = 'P' AND order_no IN (SELECT order_no FROM unshipped_v)");
        con.commit();
    }
}
