package net.linlan.emis.security;

import com.nimbusds.jose.jwk.JWK;
import com.nimbusds.jose.jwk.JWKMatcher;
import com.nimbusds.jose.jwk.JWKSelector;
import com.nimbusds.jose.jwk.RSAKey;
import com.nimbusds.jose.jwk.source.JWKSource;
import com.nimbusds.jose.proc.SecurityContext;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.core.env.Environment;
import org.springframework.core.env.Profiles;

import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.util.Base64;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class JwkSourceFactoryTest {

    @TempDir
    Path tempDir;

    @Test
    void fileModeKeepsKidStableAcrossCreations() throws Exception {
        Path pem = writePkcs8Pem();
        OAuth2JwkProperties props = new OAuth2JwkProperties();
        props.setMode("file");
        props.setPrivateKeyPath(pem.toString());
        Environment env = mock(Environment.class);

        JWKSource<SecurityContext> first = new JwkSourceFactory(props, env).create();
        JWKSource<SecurityContext> second = new JwkSourceFactory(props, env).create();

        assertThat(kidOf(first)).isEqualTo(kidOf(second)).isNotBlank();
    }

    @Test
    void fileModeFailsWhenPathMissing() {
        OAuth2JwkProperties props = new OAuth2JwkProperties();
        props.setMode("file");
        props.setPrivateKeyPath(tempDir.resolve("missing.pem").toString());

        assertThatThrownBy(() -> new JwkSourceFactory(props, mock(Environment.class)).create())
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("无法加载");
    }

    @Test
    void autoModeIsRejectedOutsideStandalone() {
        OAuth2JwkProperties props = new OAuth2JwkProperties();
        props.setMode("auto");
        Environment env = mock(Environment.class);
        when(env.acceptsProfiles(any(Profiles.class))).thenReturn(false);

        assertThatThrownBy(() -> new JwkSourceFactory(props, env).create())
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("standalone");
    }

    @Test
    void rejectsPkcs1WithConversionHint() {
        assertThatThrownBy(() -> JwkSourceFactory.parsePrivateKey("-----BEGIN RSA PRIVATE KEY-----\nAAAA\n-----END RSA PRIVATE KEY-----"))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("pkcs8");
    }

    private Path writePkcs8Pem() throws Exception {
        KeyPairGenerator generator = KeyPairGenerator.getInstance("RSA");
        generator.initialize(2048);
        KeyPair keyPair = generator.generateKeyPair();
        String base64 = Base64.getMimeEncoder(64, "\n".getBytes())
                .encodeToString(keyPair.getPrivate().getEncoded());
        Path path = tempDir.resolve("jwk.pem");
        Files.writeString(path, "-----BEGIN PRIVATE KEY-----\n" + base64 + "\n-----END PRIVATE KEY-----\n");
        return path;
    }

    private static String kidOf(JWKSource<SecurityContext> source) throws Exception {
        List<JWK> keys = source.get(new JWKSelector(new JWKMatcher.Builder().build()), null);
        return ((RSAKey) keys.get(0)).getKeyID();
    }
}
