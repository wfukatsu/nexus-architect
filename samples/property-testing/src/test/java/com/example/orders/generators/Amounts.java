package com.example.orders.generators;

import java.util.List;
import org.jetbrains.jetCheck.Generator;

/** Line amounts: valid ones, the boundaries the specification lists, and ones the root must reject. */
public final class Amounts {
    private Amounts() {}

    public static Generator<Integer> any() {
        return Generator.frequency(
                6, Generator.integers(1, 6000),
                1, Generator.sampledFrom(1, 10_000, 10_001),
                1, Generator.integers(-10, 0));
    }

    public static Generator<List<Integer>> sequences() {
        return Generator.listsOf(any());
    }
}
