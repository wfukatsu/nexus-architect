package com.example.orders;

import org.jetbrains.jetCheck.PropertyChecker;

/** The one place that reads the build's count and re-run value (rules/delivery/property-testing.md §3). */
final class PropertyChecks {
    private PropertyChecks() {}

    @SuppressWarnings("deprecation") // withSeed is deprecated so that a re-run is not committed; here it comes from the build
    static PropertyChecker.Parameters checker() {
        PropertyChecker.Parameters parameters =
                PropertyChecker.customized().withIterationCount(Integer.getInteger("property.tries", 1000));
        String seed = System.getProperty("property.seed");
        return seed == null ? parameters : parameters.withSeed(Long.parseLong(seed));
    }
}
