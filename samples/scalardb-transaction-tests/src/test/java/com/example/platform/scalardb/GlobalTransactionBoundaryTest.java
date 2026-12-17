package com.example.platform.scalardb;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertThrows;

import com.example.platform.tx.TransactionBoundary.BoundTransaction;
import com.scalar.db.api.BranchTransaction;
import com.scalar.db.api.GlobalTransaction;
import com.scalar.db.api.GlobalTransactionManager;
import com.scalar.db.exception.transaction.TransactionException;
import com.scalar.db.exception.transaction.TransactionNotFoundException;
import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Proxy;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;

/** The protocol of the Microservice Transaction API: which call is made, and in which order. */
class GlobalTransactionBoundaryTest {

    private final List<String> calls = new ArrayList<>();
    private TransactionException atBeginBranch;

    private final BranchTransaction branch = recording(BranchTransaction.class, "branch");
    private final GlobalTransaction global = recording(GlobalTransaction.class, "global");
    private final GlobalTransactionBoundary boundary =
            new GlobalTransactionBoundary(recording(GlobalTransactionManager.class, "manager"));

    private <T> T recording(Class<T> type, String name) {
        InvocationHandler handler = (proxy, method, args) -> switch (method.getName()) {
            case "getId", "getGlobalTransactionId" -> "g-1";
            default -> {
                calls.add(name + "." + method.getName() + (args == null ? "" : List.of(args)));
                if (method.getName().equals("beginBranch") && atBeginBranch != null) {
                    throw atBeginBranch;
                }
                yield method.getName().equals("beginBranch") ? branch
                        : method.getName().startsWith("begin") ? global : null;
            }
        };
        return type.cast(Proxy.newProxyInstance(getClass().getClassLoader(), new Class<?>[] {type}, handler));
    }

    @Test
    void the_orchestrator_ends_its_own_branch_before_it_commits() throws Exception {
        BoundTransaction tx = boundary.begin(false);
        assertEquals("g-1", tx.id());
        tx.commit();
        assertEquals(List.of("manager.begin", "manager.beginBranch[g-1]", "branch.end[SUCCESS]", "global.commit"), calls);
    }

    @Test
    void the_orchestrator_rolls_back_the_whole() throws Exception {
        boundary.begin(true).rollback();
        assertEquals(List.of("manager.beginReadOnly", "manager.beginBranch[g-1]", "global.rollback"), calls);
    }

    @Test
    void a_participant_ends_its_branch_and_nothing_else() throws Exception {
        BoundTransaction tx = boundary.beginBranch("g-1");
        assertEquals("g-1", tx.id());
        tx.commit();
        boundary.beginBranch("g-1").rollback();
        assertEquals(List.of("manager.beginBranch[g-1]", "branch.end[SUCCESS]",
                "manager.beginBranch[g-1]", "branch.end[FAILURE]"), calls);
    }

    @Test
    void a_global_transaction_whose_first_branch_fails_is_rolled_back() {
        atBeginBranch = new TransactionNotFoundException("x", "g-1");
        assertSame(atBeginBranch, assertThrows(TransactionException.class, () -> boundary.begin(false)));
        assertEquals("global.rollback", calls.get(calls.size() - 1));
    }
}
