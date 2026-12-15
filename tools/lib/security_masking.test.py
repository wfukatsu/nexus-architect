#!/usr/bin/env python3
"""Contract test for tools/lib/security_masking.py.

Verifies that unmasked secrets (AWS keys, tokens, private keys, database passwords)
are flagged, while standard documentation placeholders, environment variables,
and redacted values pass cleanly.

Exit 1 on failure.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import security_masking

failures = 0
checks = 0

def check(label, condition, detail=""):
    global failures, checks
    checks += 1
    print("  [%s] %s%s" % ("ok" if condition else "FAIL", label,
                           " — " + str(detail) if detail and not condition else ""))
    if not condition:
        failures += 1

print("security_masking")

# 1. Flag real-looking secrets
# Every value below is a dummy written for this suite: sequential digits and
# letters in the shape of each credential type, never issued by any service.
# Secret scanners match them by format (GitHub alerts on the Slack and Google
# samples); such an alert is closed as "used in tests", and nothing is rotated.
leak_samples = [
    ("AWS Key", "Here is the key: AKIA1234567890ABCDEF", "AWS Access Key ID"),
    ("Private Key", "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA...", "Private Key Block"),
    ("GitHub Token", "ghp_1234567890abcdefghijklmnopqrstuvwxyz", "GitHub Token"),
    ("Slack Token", "xoxb-1234567890-123456789012-abcdefghijklmnop", "Slack Token"),
    ("Anthropic Key", "sk-ant-api03-abcdefghijklmnopqrstuvwxyz1234567890", "Anthropic API Key"),
    ("OpenAI Key", "sk-1234567890abcdefghijklmnopqrstuvwxyz", "OpenAI API Key"),
    ("Google API Key", "AIzaSyD-1234567890abcdefghijklmnopqrstu", "Google API Key"),
    ("DB URI", "postgresql://user:mypassword1234@db.prod.internal:5432/app", "Database URI Credential"),
    ("Hardcoded Password", 'password: "supersecretpassword123"', "Hardcoded Secret / Password Assignment"),
    # The keyword after an underscore: \\b does not hold between `_` and a letter.
    ("env-style password", 'MYSQL_PASSWORD="s3cr3tPassw0rd"', "Hardcoded Secret / Password Assignment"),
    ("JSON password", '{"db_password": "s3cr3tPassw0rd"}', "Hardcoded Secret / Password Assignment"),
    ("unquoted YAML password", "password: s3cr3tPassw0rd", "Hardcoded Secret / Password Assignment"),
    ("connection-string password", "Server=db;User Id=app;Password=s3cr3tPassw0rd;", "Hardcoded Secret / Password Assignment"),
    ("Azure account key", "AccountName=acct;AccountKey=abc123DEF456ghi789JKL012==;", "Hardcoded Secret / Password Assignment"),
    ("JSON AWS secret", '"aws_secret_access_key": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYzzzzzzzzzz"', "AWS Secret Access Key"),
    ("JWT", "token eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dBjftJeZ4CVPmB92K27uhbUJU1p1r_wW1gFWFOEjXk",
     "JSON Web Token"),
    ("Bearer token", "Authorization: Bearer abcdefghijklmnopqrstuvwxyz012345", "Bearer Token"),
    # A line of code quoted inside a JSON string escapes its quotes (#440).
    ("escaped password", r'{"evidence": "password = \"s3cr3tPassw0rd\";"}', "Hardcoded Secret / Password Assignment"),
    ("escaped JSON key", r'{"evidence": "{\"db_password\": \"s3cr3tPassw0rd\"}"}', "Hardcoded Secret / Password Assignment"),
    ("escaped twice", r'"password = \\\"s3cr3tPassw0rd\\\""', "Hardcoded Secret / Password Assignment"),
    ("escaped AWS secret", r'"aws_secret_access_key = \"wJalrXUtnFEMI/K7MDENG/bPxRfiCYzzzzzzzzzz\""', "AWS Secret Access Key"),
    ("escaped bearer", r'"Authorization: \"Bearer abcdefghijklmnopqrstuvwxyz012345\""', "Bearer Token"),
]

for label, text in (("placeholder", r'"password = \"<password>\""'), ("variable", r'"password = \"${DB_PASSWORD}\""'),
                    ("placeholder word", r'"password = \"changeme\""'), ("short value", r'"password = \"abcdefg\""')):
    check("escaped quotes around a %s pass" % label, not security_masking.scan_text(text),
          security_masking.scan_text(text))

# Token forms, full-width separators and Japanese key names (issue #338). The prefixes are
# concatenated so that this file does not itself carry a literal token shape that push protection
# matches; the values are dummies like the ones above.
leak_samples += [
    ("GitLab token", "token " + "glp" + "at-" + "abcdefghij1234567890", "GitLab Personal Access Token"),
    ("Stripe live secret key", "STRIPE_KEY=" + "sk_" + "live_" + "abcdefghij1234567890", "Stripe Live Key"),
    ("Stripe live restricted key", "key " + "rk_" + "live_" + "abcdefghij1234567890", "Stripe Live Key"),
    ("Oracle JDBC URL", "url: jdbc:oracle:thin:app/s3cr3tPassw0rd@db.prod.internal:1521/ORCL", "Database URI Credential"),
    ("full-width colon", "password：Abc12345xyz", "Hardcoded Secret / Password Assignment"),
    ("full-width equals", "DB_PASSWORD＝Abc12345xyz", "Hardcoded Secret / Password Assignment"),
    ("Japanese key, full-width colon", "パスワード：Abc12345xyz", "Hardcoded Secret / Password Assignment"),
    ("Japanese key, quoted", '秘密鍵: "Abc12345xyz"', "Hardcoded Secret / Password Assignment"),
    ("Japanese access key", "アクセスキー＝Abc12345xyz", "Hardcoded Secret / Password Assignment"),
    ("Japanese token key", "トークン：Abc12345xyz、毎月更新", "Hardcoded Secret / Password Assignment"),
    ("Japanese secret key", "シークレット=Abc12345xyz", "Hardcoded Secret / Password Assignment"),
    # `example` inside a value is not a delimited placeholder word.
    ("a value containing 'example'", 'password: "Xexample9Kq2Lm"', "Hardcoded Secret / Password Assignment"),
    ("a value containing 'dummy'", "client_secret: dummyAb12cd34", "Hardcoded Secret / Password Assignment"),
]

for name, text, expected_rule in leak_samples:
    v = security_masking.scan_text(text)
    check(f"detects unmasked {name}", len(v) > 0 and v[0]["rule_name"] == expected_rule, v)

# 2. Allow deliberate placeholders and redacted values
clean_samples = [
    ("placeholder password", "password: 'password'"),
    ("dummy secret", "client_secret: 'dummy'"),
    ("template variable", "password: '${DB_PASSWORD}'"),
    ("angle bracket placeholder", "postgresql://app:<password>@localhost:5432/app"),
    ("bracket placeholder", "apiKey: '[your-api-key]'"),
    ("redacted marker", "secret: 'REDACTED'"),
    ("asterisk mask", "password: '****************'"),
    ("example text", "apiKey: 'example-api-key'"),
    ("plain doc text", "# Architecture Overview\nThis is a standard system."),
    # Prose after a keyword is the common case in a design document, not a secret.
    ("prose after a keyword", "password: must be rotated every ninety days"),
    ("a type after a keyword", "password: VARCHAR, hashed with bcrypt"),
    ("unquoted template variable", "DB_PASSWORD=${DB_PASSWORD}"),
    ("bearer placeholder", "Authorization: Bearer <access-token>"),
    # Placeholders stay placeholders when the word is a delimited token of the value.
    ("example.com host in a DB URI", "postgresql://app:example@db.example.com:5432/app"),
    ("your-token placeholder", "access_token: '<your-token>'"),
    ("changeme", "password: changeme"),
    ("xxxx mask", "password: 'xxxx'"),
    ("placeholder word as a token", "api_key: 'my-example-key-123'"),
    ("your_ prefix", "auth_token: your_token_here1"),
    ("masked Stripe key", "sk_" + "live_" + "x" * 24),
    ("masked GitLab token", "glp" + "at-" + "x" * 20),
    ("Oracle JDBC URL with a placeholder", "jdbc:oracle:thin:app/<password>@db.example.com:1521/ORCL"),
    ("Oracle JDBC URL without credentials", "jdbc:oracle:thin:@db.prod.internal:1521/ORCL"),
    ("full-width angle bracket placeholder", "パスワード：＜パスワード＞"),
    # Japanese prose after a Japanese key is not a secret, even with digits in it.
    ("Japanese prose after a key", "パスワード：12文字以上の英数字を含む"),
    ("Japanese prose after a token key", "トークン：有効期限は30日間とする"),
    ("quoted Japanese prose after a key", 'トークン: "有効期限は三十日間とする"'),
]

for name, text in clean_samples:
    v = security_masking.scan_text(text)
    check(f"passes {name}", len(v) == 0, v)

# 3. The report of a finding repeats none of the secret: stderr goes back into the transcript.
for name, text, _ in leak_samples:
    for v in security_masking.scan_text(text):
        secret_words = [w for w in text.replace('"', " ").replace("=", " ").replace(":", " ").split() if len(w) >= 8]
        check(f"the preview of {name} carries no part of the value",
              not any(w[:3] in v["preview"] and w[-3:] in v["preview"] for w in secret_words), v["preview"])

check("one value is reported once per line, whichever patterns describe it",
      len(security_masking.scan_text('password: "s3cr3tPassw0rd"')) == 1,
      security_masking.scan_text('password: "s3cr3tPassw0rd"'))

print("%d checks, %d failures" % (checks, failures))
if failures:
    sys.exit(1)
