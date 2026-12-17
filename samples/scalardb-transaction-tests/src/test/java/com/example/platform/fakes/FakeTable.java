package com.example.platform.fakes;

import com.example.platform.fakes.FakeTransaction.Cell;
import com.example.platform.fakes.FakeTransaction.Row;
import com.example.platform.tx.TxContext;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;
import java.util.function.Predicate;
import java.util.function.UnaryOperator;

/**
 * The table behind an in-memory repository, with the outcomes ScalarDB gives: a write becomes visible at commit,
 * a commit fails when a record it wrote changed since it was read, {@link #put} over an existing record that was
 * never read fails at commit, and a scan over the transaction's own writes is refused. Keys need {@code equals}.
 */
public final class FakeTable<K, V> {

    private final Map<Object, Row> rows = new LinkedHashMap<>();
    private final UnaryOperator<V> copy;
    private long lastVersion;

    /** For values that cannot change. */
    public FakeTable() {
        this(UnaryOperator.identity());
    }

    /** For values that can change: {@code copy} keeps a change to a value that was read out of the table. */
    public FakeTable(UnaryOperator<V> copy) {
        this.copy = Objects.requireNonNull(copy, "copy");
    }

    public Optional<V> get(TxContext tx, K key) {
        synchronized (FakeTransaction.LOCK) {
            FakeTransaction fake = FakeTransaction.of(tx);
            Cell cell = new Cell(this, key);
            return value(fake.writes().containsKey(cell) ? fake.writes().get(cell) : fake.read(cell).value());
        }
    }

    /** The rows a predicate accepts, in the order they were first written. */
    public List<V> scan(TxContext tx, Predicate<V> filter) {
        synchronized (FakeTransaction.LOCK) {
            FakeTransaction fake = FakeTransaction.of(tx);
            fake.writes().forEach((cell, value) -> {
                if (cell.table() == this && (accepts(filter, value) || accepts(filter, row(cell.key()).value()))) {
                    throw new IllegalArgumentException("a scan over a record this transaction wrote: " + cell.key());
                }
            });
            Map<Object, Row> found = matching(filter);
            found.forEach((key, row) -> fake.scanned(new Cell(this, key), row));
            fake.scanned(() -> matching(filter).equals(found));
            return found.values().stream().map(row -> value(row.value()).orElseThrow()).toList();
        }
    }

    /** Inserts when the record was not read, whatever is there; updates when it was. */
    public void put(TxContext tx, K key, V value) {
        synchronized (FakeTransaction.LOCK) {
            FakeTransaction.of(tx).write(new Cell(this, key), copy.apply(Objects.requireNonNull(value, "value")));
        }
    }

    /** Fails at commit when the record exists. */
    public void insert(TxContext tx, K key, V value) {
        synchronized (FakeTransaction.LOCK) {
            FakeTransaction.of(tx).insert(new Cell(this, key), copy.apply(Objects.requireNonNull(value, "value")));
        }
    }

    /** Writes whether or not the record exists. */
    public void upsert(TxContext tx, K key, V value) {
        get(tx, key);
        put(tx, key, value);
    }

    /** Does nothing when the record does not exist. */
    public void update(TxContext tx, K key, V value) {
        if (get(tx, key).isPresent()) {
            put(tx, key, value);
        }
    }

    public void delete(TxContext tx, K key) {
        synchronized (FakeTransaction.LOCK) {
            if (get(tx, key).isPresent()) {
                FakeTransaction.of(tx).delete(new Cell(this, key));
            }
        }
    }

    /** The committed rows, for an assertion. */
    public Map<K, V> committed() {
        synchronized (FakeTransaction.LOCK) {
            Map<K, V> copies = new LinkedHashMap<>();
            rows.forEach((key, row) -> copies.put(cast(key), value(row.value()).orElseThrow()));
            return copies;
        }
    }

    /** Writes a committed row, for the state a test starts from. */
    public void seed(K key, V value) {
        synchronized (FakeTransaction.LOCK) {
            apply(key, copy.apply(value));
        }
    }

    Row row(Object key) {
        return rows.getOrDefault(key, Row.ABSENT);
    }

    /** A version is never used twice, so a row deleted and written again is a changed row. */
    void apply(Object key, Object value) {
        if (value == null) {
            rows.remove(key);
        } else {
            rows.put(key, new Row(value, ++lastVersion));
        }
    }

    private Map<Object, Row> matching(Predicate<V> filter) {
        Map<Object, Row> found = new LinkedHashMap<>();
        rows.forEach((key, row) -> {
            if (accepts(filter, row.value())) {
                found.put(key, row);
            }
        });
        return found;
    }

    private boolean accepts(Predicate<V> filter, Object value) {
        return value != null && filter.test(cast(value));
    }

    private Optional<V> value(Object stored) {
        return Optional.ofNullable(stored).map(v -> copy.apply(cast(v)));
    }

    @SuppressWarnings("unchecked")
    private static <T> T cast(Object o) {
        return (T) o;
    }
}
