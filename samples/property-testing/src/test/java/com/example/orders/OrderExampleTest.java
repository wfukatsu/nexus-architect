package com.example.orders;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

/** The positive, negative and boundary examples of the two invariants: what the properties do not pin down. */
class OrderExampleTest {

    @Test
    void a_line_within_the_limit_is_added() {
        Order order = new Order();
        assertTrue(order.addLine(1));
        assertTrue(order.addLine(9_999));
        assertEquals(10_000, order.total());
        assertEquals(2, order.lineCount());
    }

    @Test
    void a_line_that_takes_the_total_over_the_limit_is_rejected_and_changes_nothing() {
        Order order = new Order();
        assertTrue(order.addLine(10_000));
        assertFalse(order.addLine(1));
        assertEquals(10_000, order.total());
        assertEquals(1, order.lineCount());
    }

    @Test
    void an_amount_of_zero_or_less_is_rejected() {
        Order order = new Order();
        assertFalse(order.addLine(0));
        assertFalse(order.addLine(-1));
        assertEquals(0, order.lineCount());
    }

    @Test
    void the_fifth_line_is_added_and_the_sixth_rejected() {
        Order order = new Order();
        for (int i = 0; i < Order.MAX_LINES; i++) {
            assertTrue(order.addLine(1));
        }
        assertFalse(order.addLine(1));
        assertEquals(Order.MAX_LINES, order.lineCount());
        assertEquals(Order.MAX_LINES, order.total());
    }
}
