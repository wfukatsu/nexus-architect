package com.example.platform.tx;

/** The transaction a repository call runs in. No ScalarDB type shows through it. */
public interface TxContext {
    String id();
}
