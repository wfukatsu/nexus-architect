package com.example.orders;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import com.example.orders.ScalarDbTestBackend.MicroserviceTopology;
import com.example.platform.fakes.FakeTable;
import com.example.platform.fakes.FakeTransactionBoundary;
import com.example.platform.fakes.FakeTransactionBoundary.Isolation;
import com.example.platform.scalardb.GlobalTransactionBoundary;
import com.example.platform.scalardb.LocalTransactionBoundary;
import com.example.platform.scalardb.ScalarDbTx;
import com.example.platform.tx.Deadline;
import com.example.platform.tx.GlobalTransactionNotFoundException;
import com.example.platform.tx.RetryPolicy;
import com.example.platform.tx.StateConflictException;
import com.example.platform.tx.TransactionBoundary;
import com.example.platform.tx.TransactionBoundary.BoundTransaction;
import com.example.platform.tx.TransactionConflictException;
import com.example.platform.tx.TransactionTemplate;
import com.example.platform.tx.TxContext;
import com.scalar.db.api.ConditionBuilder;
import com.scalar.db.api.Delete;
import com.scalar.db.api.Insert;
import com.scalar.db.api.Put;
import com.scalar.db.api.Result;
import com.scalar.db.api.Scan;
import com.scalar.db.api.Update;
import com.scalar.db.api.Upsert;
import com.scalar.db.io.Key;
import java.time.Clock;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.TreeMap;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.stream.Stream;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.Arguments;
import org.junit.jupiter.params.provider.EnumSource;
import org.junit.jupiter.params.provider.MethodSource;

/**
 * The transaction kit ({@code com.example.platform}) on a real engine: its two boundaries, and its Fakes held to
 * the engine. Each scenario of the second half runs once over ScalarDB and once over {@link FakeTable}, and what
 * a caller sees must be the same: a Fake more forgiving than the engine passes a test the product fails.
 */
class TransactionKitIT {

    private static final RetryPolicy TWICE = new RetryPolicy(2, Duration.ofMillis(1));
    private static final AtomicInteger seq = new AtomicInteger();

    private static ScalarDbTestBackend backend;
    private static ScalarDbTestBackend serializable;
    private static List<MicroserviceTopology> topologies;

    @BeforeAll static void boot() throws Exception {
        backend = new ScalarDbTestBackend();
        serializable = new ScalarDbTestBackend(Map.of("scalar.db.consensus_commit.isolation_level", "SERIALIZABLE"));
        topologies = List.of(backend.sharedCluster(), backend.separatedClusters());
    }

    @AfterAll static void down() throws Exception {
        for (MicroserviceTopology t : topologies) t.resources().close();
        backend.close();
        serializable.close();
    }

    // ---- a store the scenarios run on, over the engine and over the Fake --

    interface Store {
        Optional<Integer> get(TxContext tx, String key);
        List<Integer> scan(TxContext tx);
        void put(TxContext tx, String key, int value);
        void insert(TxContext tx, String key, int value);
        void upsert(TxContext tx, String key, int value);
        void update(TxContext tx, String key, int value);
        void delete(TxContext tx, String key);
    }

    /** One partition of the inventory table, the value in {@code available}. */
    record EngineStore(String tenant) implements Store {
        private Key partition() { return Key.ofText("tenant_id", tenant); }
        private static Key row(String key) { return Key.ofText("product_id", key); }

        @Override public Optional<Integer> get(TxContext tx, String key) {
            return ScalarDbTx.get(tx, crud -> crud.get(Rows.stockGet(tenant, key))).map(r -> r.getInt("available"));
        }

        @Override public List<Integer> scan(TxContext tx) {
            Scan scan = Scan.newBuilder().namespace(OrderSchema.NS).table(OrderSchema.INVENTORY)
                    .partitionKey(partition()).build();
            List<Result> rows = ScalarDbTx.get(tx, crud -> crud.scan(scan));
            return rows.stream().map(r -> r.getInt("available")).toList();
        }

        @Override public void put(TxContext tx, String key, int value) {
            ScalarDbTx.run(tx, crud -> crud.put(Rows.stockPut(tenant, key, value, 0)));
        }

        @Override public void insert(TxContext tx, String key, int value) {
            ScalarDbTx.run(tx, crud -> crud.insert(Insert.newBuilder().namespace(OrderSchema.NS)
                    .table(OrderSchema.INVENTORY).partitionKey(partition()).clusteringKey(row(key))
                    .intValue("available", value).build()));
        }

        @Override public void upsert(TxContext tx, String key, int value) {
            ScalarDbTx.run(tx, crud -> crud.upsert(Upsert.newBuilder().namespace(OrderSchema.NS)
                    .table(OrderSchema.INVENTORY).partitionKey(partition()).clusteringKey(row(key))
                    .intValue("available", value).build()));
        }

        @Override public void update(TxContext tx, String key, int value) {
            ScalarDbTx.run(tx, crud -> crud.update(Update.newBuilder().namespace(OrderSchema.NS)
                    .table(OrderSchema.INVENTORY).partitionKey(partition()).clusteringKey(row(key))
                    .intValue("available", value).build()));
        }

        @Override public void delete(TxContext tx, String key) {
            ScalarDbTx.run(tx, crud -> crud.delete(Delete.newBuilder().namespace(OrderSchema.NS)
                    .table(OrderSchema.INVENTORY).partitionKey(partition()).clusteringKey(row(key)).build()));
        }
    }

    record FakeStore(FakeTable<String, Integer> table) implements Store {
        @Override public Optional<Integer> get(TxContext tx, String key) { return table.get(tx, key); }
        @Override public List<Integer> scan(TxContext tx) { return table.scan(tx, v -> true); }
        @Override public void put(TxContext tx, String key, int value) { table.put(tx, key, value); }
        @Override public void insert(TxContext tx, String key, int value) { table.insert(tx, key, value); }
        @Override public void upsert(TxContext tx, String key, int value) { table.upsert(tx, key, value); }
        @Override public void update(TxContext tx, String key, int value) { table.update(tx, key, value); }
        @Override public void delete(TxContext tx, String key) { table.delete(tx, key); }
    }

    record World(TransactionBoundary boundary, Store store) {
        TransactionTemplate template() { return new TransactionTemplate(boundary, Clock.systemUTC()); }

        void set(String key, int value) {
            template().write("set", RetryPolicy.once(), soon(), tx -> {
                store.upsert(tx, key, value);
                return null;
            });
        }

        Map<String, Integer> rows(String... keys) {
            return template().read("rows", RetryPolicy.once(), soon(), tx -> {
                Map<String, Integer> found = new TreeMap<>();
                for (String key : keys) store.get(tx, key).ifPresent(v -> found.put(key, v));
                return found;
            });
        }
    }

    private static Deadline soon() {
        return Deadline.after(Clock.systemUTC(), Duration.ofSeconds(20));
    }

    private static World engine(Isolation isolation) {
        ScalarDbTestBackend b = isolation == Isolation.SNAPSHOT ? backend : serializable;
        return new World(new LocalTransactionBoundary(b.manager()), new EngineStore("kit-" + seq.incrementAndGet()));
    }

    private static World fake(Isolation isolation) {
        return new World(new FakeTransactionBoundary(isolation), new FakeStore(new FakeTable<>()));
    }

    /** The outcome of a scenario: what it returned, or the exception ScalarDB or its Fake ended it with. */
    private static String outcome(World world, Scenario scenario) {
        try {
            return String.valueOf(scenario.run(world));
        } catch (Exception e) {
            boolean wrapped = e instanceof com.example.platform.tx.RepositoryException
                    || e instanceof com.example.platform.tx.TransactionOutcomeException;
            return (wrapped ? e.getCause() : e).getClass().getSimpleName();
        }
    }

    interface Scenario {
        Object run(World world) throws Exception;
    }

    private static void assertSame(Isolation isolation, String expected, Scenario scenario) {
        assertEquals(expected, outcome(engine(isolation), scenario), "on the engine");
        assertEquals(expected, outcome(fake(isolation), scenario), "on the Fake");
    }

    // ---- the Fakes against the engine -------------------------------------

    private static final String CONFLICT = "CommitConflictException";

    static Stream<Arguments> writes() {
        return Stream.of(
                // operation, whether the record exists, how it was read before, what is there afterwards
                Arguments.of("put", false, "no", "{a=2}"), Arguments.of("put", true, "no", CONFLICT),
                Arguments.of("put", false, "get", "{a=2}"), Arguments.of("put", true, "get", "{a=2}"),
                Arguments.of("put", true, "scan", "{a=2}"),
                Arguments.of("insert", false, "no", "{a=2}"), Arguments.of("insert", true, "no", CONFLICT),
                Arguments.of("insert", false, "get", "{a=2}"), Arguments.of("insert", true, "get", CONFLICT),
                Arguments.of("upsert", false, "no", "{a=2}"), Arguments.of("upsert", true, "no", "{a=2}"),
                Arguments.of("upsert", true, "get", "{a=2}"),
                Arguments.of("update", false, "no", "{}"), Arguments.of("update", true, "no", "{a=2}"),
                Arguments.of("update", true, "get", "{a=2}"),
                Arguments.of("delete", false, "no", "{}"), Arguments.of("delete", true, "no", "{}"),
                Arguments.of("delete", true, "get", "{}"));
    }

    @ParameterizedTest(name = "{0}, exists={1}, read first={2} -> {3}")
    @MethodSource("writes")
    void a_write_ends_the_same(String operation, boolean exists, String read, String expected) {
        assertSame(Isolation.SNAPSHOT, expected, world -> {
            if (exists) world.set("a", 1);
            world.template().write("w", RetryPolicy.once(), soon(), tx -> {
                if (read.equals("get")) world.store().get(tx, "a");
                if (read.equals("scan")) world.store().scan(tx);
                apply(world.store(), tx, operation, 2);
                return null;
            });
            return world.rows("a");
        });
    }

    static Stream<Arguments> secondWrites() {
        return Stream.of("insert", "put", "delete").flatMap(first ->
                Stream.of("insert", "put", "upsert", "update", "delete").map(second -> Arguments.of(first, second)));
    }

    /** No expectation of its own: whatever the engine answers is what the Fake has to answer. */
    @ParameterizedTest(name = "{0} then {1}")
    @MethodSource("secondWrites")
    void a_second_write_of_one_record_ends_the_same(String first, String second) {
        Scenario scenario = world -> {
            if (first.equals("delete")) world.set("a", 1);
            world.template().write("w", RetryPolicy.once(), soon(), tx -> {
                apply(world.store(), tx, first, 2);
                apply(world.store(), tx, second, 3);
                return null;
            });
            return world.rows("a");
        };
        assertEquals(outcome(engine(Isolation.SNAPSHOT), scenario), outcome(fake(Isolation.SNAPSHOT), scenario));
    }

    private static void apply(Store store, TxContext tx, String operation, int value) {
        switch (operation) {
            case "put" -> store.put(tx, "a", value);
            case "insert" -> store.insert(tx, "a", value);
            case "upsert" -> store.upsert(tx, "a", value);
            case "update" -> store.update(tx, "a", value);
            default -> store.delete(tx, "a");
        }
    }

    @ParameterizedTest
    @EnumSource(Isolation.class)
    void a_transaction_sees_its_own_write_and_no_one_else_does(Isolation isolation) {
        assertSame(isolation, "[Optional[1], Optional[2], {a=1}, {a=1}]", world -> {
            world.set("a", 1);
            List<Object> seen = new ArrayList<>();
            BoundTransaction tx = world.boundary().begin(false);
            seen.add(world.store().get(tx, "a"));
            world.store().put(tx, "a", 2);
            seen.add(world.store().get(tx, "a"));
            seen.add(world.rows("a"));
            tx.rollback();
            seen.add(world.rows("a"));
            return seen;
        });
    }

    @ParameterizedTest
    @EnumSource(Isolation.class)
    void a_stale_writer_loses(Isolation isolation) {
        assertSame(isolation, CONFLICT, world -> {
            world.set("a", 1);
            BoundTransaction stale = world.boundary().begin(false);
            world.store().get(stale, "a");
            world.store().put(stale, "a", 2);
            world.set("a", 3);
            stale.commit();
            return "committed";
        });
    }

    @ParameterizedTest
    @EnumSource(Isolation.class)
    void a_record_deleted_and_written_again_is_a_changed_record(Isolation isolation) {
        assertSame(isolation, CONFLICT, world -> {
            world.set("a", 1);
            BoundTransaction stale = world.boundary().begin(false);
            world.store().get(stale, "a");
            world.store().put(stale, "a", 2);
            world.template().write("d", RetryPolicy.once(), soon(), tx -> {
                world.store().delete(tx, "a");
                return null;
            });
            world.set("a", 1);
            stale.commit();
            return "committed";
        });
    }

    @ParameterizedTest
    @EnumSource(Isolation.class)
    void write_skew_is_refused_only_under_serializable(Isolation isolation) {
        String expected = isolation == Isolation.SNAPSHOT ? "{a=0, b=0}" : CONFLICT;
        assertSame(isolation, expected, world -> {
            world.set("a", 1);
            world.set("b", 1);
            BoundTransaction one = world.boundary().begin(false);
            BoundTransaction two = world.boundary().begin(false);
            for (BoundTransaction tx : List.of(one, two)) {
                world.store().get(tx, "a");
                world.store().get(tx, "b");
            }
            world.store().put(one, "a", 0);
            world.store().put(two, "b", 0);
            one.commit();
            two.commit();
            return world.rows("a", "b");
        });
    }

    @ParameterizedTest
    @EnumSource(Isolation.class)
    void a_row_that_appears_in_a_scan_is_refused_only_under_serializable(Isolation isolation) {
        String expected = isolation == Isolation.SNAPSHOT ? "{a=1, total=1}" : CONFLICT;
        assertSame(isolation, expected, world -> {
            BoundTransaction counting = world.boundary().begin(false);
            int count = world.store().scan(counting).size();
            world.set("a", 1);
            world.store().put(counting, "total", count + 1);
            counting.commit();
            return world.rows("a", "total");
        });
    }

    @Test
    void a_scan_over_the_transactions_own_write_is_refused() {
        assertSame(Isolation.SNAPSHOT, "IllegalArgumentException", world ->
                world.template().write("w", RetryPolicy.once(), soon(), tx -> {
                    world.store().insert(tx, "a", 1);
                    return world.store().scan(tx);
                }));
    }

    @Test
    void a_scan_returns_the_committed_rows() {
        assertSame(Isolation.SNAPSHOT, "[1, 2]", world -> {
            world.set("a", 1);
            world.set("b", 2);
            return world.template().read("r", RetryPolicy.once(), soon(), world.store()::scan);
        });
    }

    @Test
    void a_write_in_a_read_only_transaction_is_refused() {
        assertSame(Isolation.SNAPSHOT, "IllegalStateException", world ->
                world.template().read("r", RetryPolicy.once(), soon(), tx -> {
                    world.store().upsert(tx, "a", 1);
                    return null;
                }));
    }

    // ---- the boundaries on the engine -------------------------------------

    @Test
    void the_template_retries_a_real_conflict_until_it_clears() {
        World world = engine(Isolation.SNAPSHOT);
        world.set("a", 1);
        AtomicInteger attempts = new AtomicInteger();
        world.template().write("w", TWICE, soon(), tx -> {
            int seen = world.store().get(tx, "a").orElseThrow();
            if (attempts.incrementAndGet() == 1) world.set("a", 10);
            world.store().put(tx, "a", seen + 1);
            return null;
        });
        assertEquals(2, attempts.get());
        assertEquals(Map.of("a", 11), world.rows("a"));
    }

    @Test
    void an_unmet_condition_is_a_state_conflict() {
        World world = engine(Isolation.SNAPSHOT);
        String tenant = ((EngineStore) world.store()).tenant();
        Put onlyIfThere = Put.newBuilder(Rows.stockPut(tenant, "a", 1, 0))
                .condition(ConditionBuilder.putIfExists()).enableImplicitPreRead().build();
        assertThrows(StateConflictException.class, () -> world.template().write("w", TWICE, soon(), tx -> {
            ScalarDbTx.run(tx, crud -> crud.put(onlyIfThere));
            return null;
        }));
    }

    static List<MicroserviceTopology> topologies() {
        return topologies;
    }

    private record Services(TransactionTemplate orchestrator, TransactionTemplate participant, World outside) {
        static Services on(MicroserviceTopology t) {
            return new Services(
                    new TransactionTemplate(new GlobalTransactionBoundary(t.orchestrator()), Clock.systemUTC()),
                    new TransactionTemplate(new GlobalTransactionBoundary(t.participant()), Clock.systemUTC()),
                    engine(Isolation.SNAPSHOT));
        }

        Store store() { return outside.store(); }
    }

    @ParameterizedTest
    @MethodSource("topologies")
    void one_commit_covers_every_branch(MicroserviceTopology topology) {
        Services s = Services.on(topology);
        s.orchestrator().write("order", TWICE, soon(), tx -> {
            s.store().insert(tx, "order", 1);
            return s.participant().branch(tx.id(), "reserve", branch -> {
                s.store().insert(branch, "stock", 9);
                return null;
            });
        });
        assertEquals(Map.of("order", 1, "stock", 9), s.outside().rows("order", "stock"));
        assertEquals(Optional.of(9), s.orchestrator().read("r", TWICE, soon(), tx -> s.store().get(tx, "stock")));
    }

    @ParameterizedTest
    @MethodSource("topologies")
    void a_branch_that_fails_leaves_nothing_behind(MicroserviceTopology topology) {
        Services s = Services.on(topology);
        assertThrows(IllegalArgumentException.class, () -> s.orchestrator().write("order", TWICE, soon(), tx -> {
            s.store().insert(tx, "order", 1);
            return s.participant().branch(tx.id(), "reserve", branch -> {
                s.store().insert(branch, "stock", 9);
                throw new IllegalArgumentException("out of stock");
            });
        }));
        assertEquals(Map.of(), s.outside().rows("order", "stock"));
    }

    @ParameterizedTest
    @MethodSource("topologies")
    void a_failure_after_a_branch_ended_rolls_that_branch_back(MicroserviceTopology topology) {
        Services s = Services.on(topology);
        assertThrows(IllegalArgumentException.class, () -> s.orchestrator().write("order", TWICE, soon(), tx -> {
            s.participant().branch(tx.id(), "reserve", branch -> {
                s.store().insert(branch, "stock", 9);
                return null;
            });
            throw new IllegalArgumentException("declined");
        }));
        assertEquals(Map.of(), s.outside().rows("stock"));
    }

    @ParameterizedTest
    @MethodSource("topologies")
    void a_conflict_in_a_branch_retries_the_whole_global_transaction(MicroserviceTopology topology) {
        Services s = Services.on(topology);
        s.outside().set("stock", 10);
        AtomicInteger attempts = new AtomicInteger();
        s.orchestrator().write("order", TWICE, soon(), tx -> {
            s.store().insert(tx, "order", attempts.incrementAndGet());
            return s.participant().branch(tx.id(), "reserve", branch -> {
                int stock = s.store().get(branch, "stock").orElseThrow();
                if (attempts.get() == 1) s.outside().set("stock", 5);
                s.store().put(branch, "stock", stock - 1);
                return null;
            });
        });
        assertEquals(Map.of("order", 2, "stock", 4), s.outside().rows("order", "stock"));
    }

    @ParameterizedTest
    @MethodSource("topologies")
    void a_branch_of_a_global_transaction_that_is_gone_is_reported_or_cannot_commit(MicroserviceTopology topology) {
        Services s = Services.on(topology);
        Exception e = assertThrows(com.example.platform.tx.TransactionOutcomeException.class,
                () -> s.participant().branch("no-such-transaction", "reserve", branch -> s.store().get(branch, "a")));
        assertEquals(GlobalTransactionNotFoundException.class, e.getClass());
    }

    @Test
    void a_conflict_that_stays_is_a_transaction_conflict() {
        World world = engine(Isolation.SNAPSHOT);
        world.set("a", 1);
        AtomicInteger attempts = new AtomicInteger();
        assertThrows(TransactionConflictException.class, () -> world.template().write("w", TWICE, soon(), tx -> {
            attempts.incrementAndGet();
            world.store().insert(tx, "a", 2);
            return null;
        }));
        assertEquals(2, attempts.get());
    }
}
