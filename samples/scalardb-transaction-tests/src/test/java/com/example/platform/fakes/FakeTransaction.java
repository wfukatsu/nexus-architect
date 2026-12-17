package com.example.platform.fakes;

import com.example.platform.tx.TransactionBoundary.BoundTransaction;
import com.example.platform.tx.TxContext;
import com.scalar.db.exception.transaction.CommitConflictException;
import com.scalar.db.exception.transaction.TransactionException;
import com.scalar.db.exception.transaction.UnknownTransactionStatusException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.function.BooleanSupplier;

/** What one transaction read and wants to write. Nothing it writes is visible to another before its commit. */
final class FakeTransaction implements BoundTransaction {

    /** One lock for every table, so that a commit over several tables is seen whole. */
    static final Object LOCK = new Object();

    record Cell(FakeTable<?, ?> table, Object key) {
    }

    /** A row as it was read; {@code value} is null and {@code version} 0 when there was none. */
    record Row(Object value, long version) {
        static final Row ABSENT = new Row(null, 0);
    }

    private final String id;
    private final FakeTransactionBoundary boundary;
    private final boolean readOnly;
    private final Map<Cell, Row> reads = new HashMap<>();
    private final List<BooleanSupplier> scans = new ArrayList<>();
    /** The value each row gets, null for a delete. */
    private final Map<Cell, Object> writes = new LinkedHashMap<>();
    private final Set<Cell> inserts = new HashSet<>();
    private boolean ended;

    FakeTransaction(String id, FakeTransactionBoundary boundary, boolean readOnly) {
        this.id = id;
        this.boundary = boundary;
        this.readOnly = readOnly;
    }

    static FakeTransaction of(TxContext tx) {
        if (tx instanceof FakeTransaction fake) {
            if (fake.ended) {
                throw new IllegalStateException("the transaction has ended: " + fake.id);
            }
            return fake;
        }
        throw new IllegalArgumentException("not a fake transaction: " + tx);
    }

    @Override
    public String id() {
        return id;
    }

    Map<Cell, Object> writes() {
        return writes;
    }

    Row read(Cell cell) {
        return reads.computeIfAbsent(cell, c -> c.table().row(c.key()));
    }

    void scanned(Cell cell, Row row) {
        reads.putIfAbsent(cell, row);
    }

    /** {@code unchanged} answers at commit whether the scan would still return the same rows. */
    void scanned(BooleanSupplier unchanged) {
        scans.add(unchanged);
    }

    void write(Cell cell, Object value) {
        if (readOnly) {
            throw new IllegalStateException("a write in a read-only transaction: " + id);
        }
        writes.put(cell, value);
    }

    /** Refused over a write of this transaction, except over its delete, where it replaces the row. */
    void insert(Cell cell, Object value) {
        if (writes.get(cell) != null) {
            throw new IllegalArgumentException("an insert over a record this transaction wrote: " + cell.key());
        }
        boolean overDelete = writes.containsKey(cell);
        write(cell, value);
        if (!overDelete) {
            inserts.add(cell);
        }
    }

    void delete(Cell cell) {
        if (inserts.contains(cell)) {
            throw new IllegalArgumentException("a delete of a record this transaction inserted: " + cell.key());
        }
        write(cell, null);
    }

    @Override
    public void commit() throws TransactionException {
        of(this);
        synchronized (LOCK) {
            boolean fails = !writes.isEmpty() && boundary.takeConflict();
            if (fails || !holds()) {
                throw new CommitConflictException("the records changed, or a write met a record it never read", id);
            }
            Boolean unknown = writes.isEmpty() ? null : boundary.takeUnknownCommit();
            if (!Objects.equals(unknown, false)) {
                writes.forEach((cell, value) -> cell.table().apply(cell.key(), value));
            }
            ended = true;
            if (unknown != null) {
                throw new UnknownTransactionStatusException("the commit outcome is unknown", id);
            }
        }
        boundary.committed.incrementAndGet();
    }

    /** A row written must be as it was read. One inserted, or written and never read, must not exist. */
    private boolean holds() {
        boolean written = writes.keySet().stream().allMatch(cell -> {
            Row expected = inserts.contains(cell) ? Row.ABSENT : reads.getOrDefault(cell, Row.ABSENT);
            return cell.table().row(cell.key()).version() == expected.version();
        });
        if (boundary.isolation() == FakeTransactionBoundary.Isolation.SNAPSHOT) {
            return written;
        }
        return written
                && reads.entrySet().stream()
                        .allMatch(e -> e.getKey().table().row(e.getKey().key()).version() == e.getValue().version())
                && scans.stream().allMatch(BooleanSupplier::getAsBoolean);
    }

    @Override
    public void rollback() {
        ended = true;
        boundary.rolledBack.incrementAndGet();
    }
}
