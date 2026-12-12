package com.example.probe;

import java.util.UUID;

/** Fresh keys per test, so a rerun against the same cluster never meets its own rows. */
final class Ids {

  private Ids() {}

  static String next(String prefix) {
    return prefix + "-" + UUID.randomUUID();
  }
}
