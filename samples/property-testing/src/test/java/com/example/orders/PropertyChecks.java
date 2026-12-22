package com.example.orders;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Predicate;
import org.jetbrains.jetCheck.Generator;
import org.jetbrains.jetCheck.PropertyChecker;

/**
 * The one place that decides how many cases a property runs, re-runs a failure and records what
 * ran (rules/delivery/property-testing.md §3).
 */
final class PropertyChecks {
    /** The count of an invariant whose specification gives none. */
    static final int DEFAULT_TRIES = 1000;

    private PropertyChecks() {}

    static <T> void forAll(String invariant, Generator<T> generator, Predicate<T> holds) {
        forAll(invariant, DEFAULT_TRIES, generator, holds);
    }

    /** Checks one invariant, with the count its specification gives it. */
    static <T> void forAll(String invariant, int invariantTries, Generator<T> generator, Predicate<T> holds) {
        String fromBuild = System.getProperty("property.tries"); // set only when the build was given -PpropertyTries
        int tries = tries(fromBuild, invariantTries);
        String countFrom = fromBuild != null ? "build" : invariantTries == DEFAULT_TRIES ? "default" : "invariant";
        AtomicInteger ran = new AtomicInteger();
        String result = "failed";
        try {
            checker(tries).forAll(generator, value -> {
                ran.incrementAndGet();
                return holds.test(value);
            });
            if (ran.get() == 0) {
                throw new AssertionError(invariant + ": no case was run");
            }
            result = "passed";
        } finally {
            record(invariant, tries, countFrom, ran.get(), result);
        }
    }

    /** The build's count when it gave one, else the invariant's; never fewer than one case. */
    static int tries(String fromBuild, int invariantTries) {
        int tries = fromBuild == null ? invariantTries : Integer.parseInt(fromBuild.trim());
        if (tries < 1) {
            throw new IllegalArgumentException("a property runs at least one case; " + tries + " were asked for");
        }
        return tries;
    }

    @SuppressWarnings("deprecation") // withSeed is deprecated so that a re-run is not committed; here it comes from the build
    private static PropertyChecker.Parameters checker(int tries) {
        PropertyChecker.Parameters parameters = PropertyChecker.customized().withIterationCount(tries);
        String seed = System.getProperty("property.seed");
        return seed == null ? parameters : parameters.withSeed(Long.parseLong(seed));
    }

    private static String quoted(String text) {
        return text.replace("\\", "\\\\").replace("\"", "\\\"");
    }

    /** One file per property in the directory the build names; for a failure the count includes the runs that minimised it. */
    private static void record(String invariant, int requested, String countFrom, int casesRun, String result) {
        String directory = System.getProperty("property.evidence");
        if (directory == null) {
            return;
        }
        // The run the build names, when it names one: what ties this record to that invocation and no other.
        String run = System.getProperty("property.run", "");
        String json = String.format(
                "{\"invariant\": \"%s\", \"requested\": %d, \"count_from\": \"%s\", \"cases_run\": %d, \"result\": \"%s\", \"run\": \"%s\"}%n",
                quoted(invariant), requested, countFrom, casesRun, result, quoted(run));
        try {
            Path folder = Files.createDirectories(Path.of(directory));
            Files.writeString(folder.resolve(invariant.replaceAll("[^A-Za-z0-9_.-]", "_") + ".json"), json, StandardCharsets.UTF_8);
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }
}
