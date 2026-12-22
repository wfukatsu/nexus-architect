package com.example.orders;

import com.example.orders.generators.Amounts;
import org.junit.jupiter.api.Test;

/** One property per invariant: after any sequence of commands the invariant holds, or the command was rejected. */
class OrderPropertyTest {

    @Test
    void total_never_exceeds_the_limit() {
        PropertyChecks.forAll("total_never_exceeds_the_limit", Amounts.sequences(), amounts -> {
            Order order = new Order();
            for (int amount : amounts) {
                long before = order.total();
                boolean accepted = order.addLine(amount);
                if (!accepted && order.total() != before) {
                    return false; // rejected, yet changed
                }
                if (order.total() > Order.LIMIT) {
                    return false;
                }
            }
            return true;
        });
    }

    @Test
    void line_count_never_exceeds_the_bound() {
        // This invariant's specification gives it a count of its own.
        PropertyChecks.forAll("line_count_never_exceeds_the_bound", 300, Amounts.sequences(), amounts -> {
            Order order = new Order();
            for (int amount : amounts) {
                int before = order.lineCount();
                boolean accepted = order.addLine(amount);
                if (order.lineCount() > Order.MAX_LINES || (!accepted && order.lineCount() != before)) {
                    return false;
                }
            }
            return true;
        });
    }
}
