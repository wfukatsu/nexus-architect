package com.example.oidc;

import java.sql.Connection;
import java.sql.SQLException;
import javax.sql.DataSource;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.context.annotation.Bean;
import org.springframework.jdbc.datasource.AbstractDataSource;

/**
 * The service-local side of one microservice: Hibernate, Spring Data JDBC and MyBatis over the
 * PostgreSQL frontend of the ScalarDB Cluster node, as in samples/scalardb-interface-patterns.
 * The one difference is the data source, which logs in per connection with the credential of the
 * calling thread, because under access control the login decides what the session may read.
 */
@SpringBootApplication
class ProbeApplication {

  @Bean
  DataSource dataSource() {
    return new CredentialDataSource();
  }

  /** A password, or an access token used as the password, for the work of one thread. */
  record Credential(String user, String password) {
    /** The service's own account: what a connection pool would be configured with. */
    static final Credential SERVICE = new Credential("local_svc", "pw");
  }

  /**
   * Opens one frontend session per connection request, as the thread's credential. No pool: a
   * pooled connection keeps the identity and the claim it logged in with (probe G7).
   */
  static final class CredentialDataSource extends AbstractDataSource {
    private static final ThreadLocal<Credential> CURRENT = new ThreadLocal<>();

    static <T> T as(Credential credential, java.util.function.Supplier<T> work) {
      CURRENT.set(credential);
      try {
        return work.get();
      } finally {
        CURRENT.remove();
      }
    }

    @Override
    public Connection getConnection() throws SQLException {
      Credential credential = CURRENT.get() == null ? Credential.SERVICE : CURRENT.get();
      return Env.postgres(credential.user(), credential.password());
    }

    @Override
    public Connection getConnection(String username, String password) throws SQLException {
      return Env.postgres(username, password);
    }
  }
}
