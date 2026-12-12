package com.example.ec.config;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.security.crypto.password.PasswordEncoder;

// UserService stores unsalted MD5 hex (md5Hash) and is the UserDetailsService, so Spring Security
// needs an encoder that matches that format: without one, DelegatingPasswordEncoder rejects every
// stored hash ("no PasswordEncoder mapped for the id null") and no authenticated endpoint can be
// reached. This class is not a planted finding. The weak hash itself is — S3 in the README — and
// stays as it is: the analysis has to report it.
@Configuration
public class LegacyPasswordEncoderConfig {

    @Bean
    public PasswordEncoder passwordEncoder() {
        return new PasswordEncoder() {
            @Override
            public String encode(CharSequence raw) {
                try {
                    byte[] hash = MessageDigest.getInstance("MD5")
                        .digest(raw.toString().getBytes(StandardCharsets.UTF_8));
                    StringBuilder sb = new StringBuilder();
                    for (byte b : hash) {
                        sb.append(String.format("%02x", b));
                    }
                    return sb.toString();
                } catch (Exception e) {
                    throw new IllegalStateException(e);
                }
            }

            @Override
            public boolean matches(CharSequence raw, String stored) {
                return encode(raw).equals(stored);
            }
        };
    }
}
