package com.example.platform.tx;

import java.time.Duration;

/** Waits between attempts; a test records the pause instead. */
@FunctionalInterface
public interface Sleeper {
    void sleep(Duration pause) throws InterruptedException;
}
