package com.example.orders;

import static com.example.orders.OrderSchema.NS;
import static com.example.orders.OrderSchema.ORDERS;
import static org.junit.jupiter.api.Assertions.assertEquals;

import com.scalar.db.api.ConditionBuilder;
import com.scalar.db.api.DistributedTransaction;
import com.scalar.db.api.DistributedTransactionManager;
import com.scalar.db.api.Result;
import com.scalar.db.api.Scan;
import com.scalar.db.api.Update;
import com.scalar.db.exception.transaction.TransactionException;
import com.scalar.db.io.Key;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

/**
 * How a worker finds the rows still to do in a table that keeps the finished ones — an outbox, a job
 * table. {@code orders} stands in for it: one partition, finished rows first in clustering-key order.
 */
class PendingRowScanIT {

    private static final int LIMIT = 5;

    @Test
    @DisplayName("A limit counts rows before a filter in Java: enough finished rows hide every pending one")
    void limitThenFilterInJavaMissesThePendingRow() throws Exception {
        try (ScalarDbTestBackend backend = new ScalarDbTestBackend()) {
            DistributedTransactionManager manager = backend.manager();
            String bucket = "limit-first";
            seed(manager, bucket, LIMIT, 1);

            DistributedTransaction tx = manager.begin();
            List<Result> rows = tx.scan(Scan.newBuilder().namespace(NS).table(ORDERS)
                    .partitionKey(Key.ofText("tenant_id", bucket)).limit(LIMIT).build());
            tx.commit();

            assertEquals(LIMIT, rows.size());
            assertEquals(0, rows.stream().filter(r -> "PENDING".equals(r.getText("status"))).count());
        }
    }

    @ParameterizedTest(name = "{0}")
    @ValueSource(strings = {"SNAPSHOT", "SERIALIZABLE"})
    @DisplayName("A condition in the scan is applied before the limit, so the worker drains every pending row")
    void whereThenLimitDrainsEveryPendingRow(String isolation) throws Exception {
        try (ScalarDbTestBackend backend = new ScalarDbTestBackend(
                Map.of("scalar.db.consensus_commit.isolation_level", isolation))) {
            DistributedTransactionManager manager = backend.manager();
            String bucket = "where-first-" + isolation;
            seed(manager, bucket, 3 * LIMIT, 2 * LIMIT + 2);

            List<Integer> batches = new ArrayList<>();
            do {
                batches.add(drainOnce(manager, bucket));
            } while (batches.get(batches.size() - 1) > 0);

            assertEquals(List.of(LIMIT, LIMIT, 2, 0), batches);
        }
    }

    /** One poll: read a batch of pending rows and mark them finished, in one transaction. */
    private static int drainOnce(DistributedTransactionManager manager, String bucket) throws TransactionException {
        DistributedTransaction tx = manager.begin();
        List<Result> pending = tx.scan(Scan.newBuilder().namespace(NS).table(ORDERS)
                .partitionKey(Key.ofText("tenant_id", bucket))
                .where(ConditionBuilder.column("status").isEqualToText("PENDING"))
                .limit(LIMIT).build());
        for (Result row : pending) {
            tx.update(Update.newBuilder().namespace(NS).table(ORDERS)
                    .partitionKey(Key.ofText("tenant_id", bucket))
                    .clusteringKey(Key.ofText("order_id", row.getText("order_id")))
                    .textValue("status", "DONE").build());
        }
        tx.commit();
        return pending.size();
    }

    private static void seed(DistributedTransactionManager manager, String bucket, int done, int pending)
            throws TransactionException {
        DistributedTransaction tx = manager.begin();
        for (int i = 0; i < done + pending; i++) {
            tx.put(Rows.order(bucket, String.format("%04d", i)).textValue("status", i < done ? "DONE" : "PENDING").build());
        }
        tx.commit();
    }
}
