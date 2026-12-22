package com.example.orders;

import java.util.ArrayList;
import java.util.List;

/**
 * An order with two invariants: it holds at most {@link #MAX_LINES} lines, and its total never
 * exceeds {@link #LIMIT}. {@code addLine} is the one command that could break either.
 */
public final class Order {
    public static final int MAX_LINES = 5;
    public static final long LIMIT = 10_000;
    /** Sample only: verify.sh sets it to see the property find the missing check. */
    private static final boolean DEFECT = Boolean.getBoolean("sample.defect");

    private final List<Long> lines = new ArrayList<>();

    /** Adds a line, or rejects it and changes nothing. */
    public boolean addLine(long amount) {
        if (amount <= 0 || lines.size() >= MAX_LINES) {
            return false;
        }
        if (!DEFECT && total() + amount > LIMIT) {
            return false;
        }
        lines.add(amount);
        return true;
    }

    public long total() {
        return lines.stream().mapToLong(Long::longValue).sum();
    }

    public int lineCount() {
        return lines.size();
    }
}
