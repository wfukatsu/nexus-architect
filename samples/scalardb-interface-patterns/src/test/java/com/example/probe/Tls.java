package com.example.probe;

import java.io.FileInputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.security.KeyStore;
import java.security.Principal;
import java.security.PrivateKey;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.util.concurrent.atomic.AtomicBoolean;
import javax.net.ssl.KeyManager;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLParameters;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.TrustManagerFactory;
import javax.net.ssl.X509KeyManager;

/**
 * A bare TLS handshake with a server of the separated-tls pattern, without a ScalarDB client or a
 * PostgreSQL driver in between: which certificate the server presents, and whether it asks the
 * client for one.
 */
final class Tls {

  /** What one handshake showed. */
  record Handshake(X509Certificate serverCertificate, boolean askedForClientCertificate) {}

  private Tls() {}

  /** A handshake with a gRPC port (a cluster node's or the Transaction Coordinator's). */
  static Handshake grpc(String port) throws Exception {
    return handshake(port, false);
  }

  /** A handshake with a PostgreSQL frontend, after the protocol's request for TLS. */
  static Handshake postgres(String port) throws Exception {
    return handshake(port, true);
  }

  private static Handshake handshake(String port, boolean postgres) throws Exception {
    AtomicBoolean asked = new AtomicBoolean();
    // The JDK calls the key manager only when the server sent a certificate request.
    X509KeyManager noCertificate =
        new X509KeyManager() {
          @Override
          public String chooseClientAlias(String[] keyType, Principal[] issuers, Socket socket) {
            asked.set(true);
            return null;
          }

          @Override
          public String[] getClientAliases(String keyType, Principal[] issuers) {
            return null;
          }

          @Override
          public String[] getServerAliases(String keyType, Principal[] issuers) {
            return null;
          }

          @Override
          public String chooseServerAlias(String keyType, Principal[] issuers, Socket socket) {
            return null;
          }

          @Override
          public X509Certificate[] getCertificateChain(String alias) {
            return null;
          }

          @Override
          public PrivateKey getPrivateKey(String alias) {
            return null;
          }
        };
    KeyStore trusted = KeyStore.getInstance(KeyStore.getDefaultType());
    trusted.load(null);
    try (InputStream ca = new FileInputStream(Cluster.CA_PATH)) {
      trusted.setCertificateEntry("ca", CertificateFactory.getInstance("X.509").generateCertificate(ca));
    }
    TrustManagerFactory trust = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());
    trust.init(trusted);
    SSLContext context = SSLContext.getInstance("TLS");
    context.init(new KeyManager[] {noCertificate}, trust.getTrustManagers(), null);

    try (Socket plain = new Socket("localhost", Integer.parseInt(port))) {
      plain.setSoTimeout(10_000);
      if (postgres) {
        // SSLRequest: the length 8 and the code 80877103; the server answers S and waits for TLS.
        OutputStream out = plain.getOutputStream();
        out.write(ByteBuffer.allocate(8).putInt(8).putInt(80877103).array());
        out.flush();
        int answer = plain.getInputStream().read();
        if (answer != 'S') {
          throw new IllegalStateException("the frontend answered the request for TLS with " + (char) answer);
        }
      }
      try (SSLSocket socket =
          (SSLSocket) context.getSocketFactory().createSocket(plain, Cluster.AUTHORITY, plain.getPort(), true)) {
        if (!postgres) {
          SSLParameters parameters = socket.getSSLParameters();
          parameters.setApplicationProtocols(new String[] {"h2"});
          socket.setSSLParameters(parameters);
        }
        socket.startHandshake();
        X509Certificate server = (X509Certificate) socket.getSession().getPeerCertificates()[0];
        return new Handshake(server, asked.get());
      }
    }
  }
}
