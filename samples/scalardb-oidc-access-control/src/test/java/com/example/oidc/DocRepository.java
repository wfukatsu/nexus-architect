package com.example.oidc;

import org.springframework.data.jpa.repository.JpaRepository;

interface DocRepository extends JpaRepository<Doc, String> {}
