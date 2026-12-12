package com.example.probe;

import org.springframework.boot.autoconfigure.SpringBootApplication;

/**
 * The service-local side of one microservice, with no configuration of its own: Spring Boot wires
 * PostgreSQL's JDBC driver, Hibernate, Spring Data JDBC and MyBatis to the ScalarDB Cluster node's
 * PostgreSQL frontend exactly as it would to a PostgreSQL server.
 */
@SpringBootApplication
class ProbeApplication {}
