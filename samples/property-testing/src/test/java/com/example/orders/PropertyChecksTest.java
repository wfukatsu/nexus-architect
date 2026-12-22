package com.example.orders;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import org.junit.jupiter.api.Test;

/** Which count a property runs with: the build's when it gave one, else the invariant's, else the default. */
class PropertyChecksTest {

    @Test
    void an_invariant_without_a_count_runs_the_default() {
        assertEquals(1000, PropertyChecks.tries(null, PropertyChecks.DEFAULT_TRIES));
    }

    @Test
    void an_invariant_with_a_count_runs_its_own() {
        assertEquals(5000, PropertyChecks.tries(null, 5000));
    }

    @Test
    void the_builds_count_wins_over_both() {
        assertEquals(100, PropertyChecks.tries("100", PropertyChecks.DEFAULT_TRIES));
        assertEquals(100, PropertyChecks.tries("100", 5000));
        assertEquals(100, PropertyChecks.tries(" 100 ", 5000));
    }

    @Test
    void no_count_asks_for_zero_cases() {
        assertThrows(IllegalArgumentException.class, () -> PropertyChecks.tries("0", 5000));
        assertThrows(IllegalArgumentException.class, () -> PropertyChecks.tries(null, 0));
        assertThrows(IllegalArgumentException.class, () -> PropertyChecks.tries("-5", 5000));
    }

    @Test
    void a_count_that_is_no_number_is_refused() {
        assertThrows(NumberFormatException.class, () -> PropertyChecks.tries("many", 5000));
    }
}
