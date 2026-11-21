package net.linlan.emis.security;

import com.nimbusds.jose.jwk.JWKSet;
import com.nimbusds.jose.jwk.RSAKey;
import com.nimbusds.jose.jwk.source.ImmutableJWKSet;
import com.nimbusds.jose.jwk.source.JWKSource;
import com.nimbusds.jose.proc.SecurityContext;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.env.Environment;
import org.springframework.core.env.Profiles;
import org.springframework.stereotype.Component;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.security.KeyFactory;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.MessageDigest;
import java.security.interfaces.RSAPrivateCrtKey;
import java.security.interfaces.RSAPrivateKey;
import java.security.interfaces.RSAPublicKey;
import java.security.spec.PKCS8EncodedKeySpec;
import java.security.spec.RSAPublicKeySpec;
import java.util.Base64;
import java.util.HexFormat;

/**
 * JWKS 密钥来源：保证 kid 稳定（重启/多实例一致），并拒绝把密钥写入数据库或日志。
 */
@Component
public class JwkSourceFactory {

    private static final Logger log = LoggerFactory.getLogger(JwkSourceFactory.class);
    private static final int MIN_KEY_SIZE = 2048;

    private final OAuth2JwkProperties props;
    private final Environment environment;

    public JwkSourceFactory(OAuth2JwkProperties props, Environment environment) {
        this.props = props;
        this.environment = environment;
    }

    public JWKSource<SecurityContext> create() {
        String mode = props.getMode() == null ? "" : props.getMode().toLowerCase();
        RSAKey rsaKey = switch (mode) {
            case "auto" -> autoKey();
            case "file" -> fileKey();
            default -> throw new IllegalStateException("emis.oauth2.jwk.mode 仅支持 file 或 auto");
        };
        return new ImmutableJWKSet<>(new JWKSet(rsaKey));
    }

    private RSAKey autoKey() {
        if (!environment.acceptsProfiles(Profiles.of("standalone"))) {
            throw new IllegalStateException("emis.oauth2.jwk.mode=auto 仅允许在 standalone profile 使用；生产请使用 file");
        }
        if (props.getKeySize() < MIN_KEY_SIZE) {
            throw new IllegalStateException("emis.oauth2.jwk.key-size 不得小于 2048");
        }
        KeyPair keyPair = generateRsaKey(props.getKeySize());
        RSAPublicKey publicKey = (RSAPublicKey) keyPair.getPublic();
        log.warn("OIDC JWKS 使用临时密钥（standalone），重启后 kid 会变化，仅限本地开发");
        return buildKey((RSAPrivateKey) keyPair.getPrivate(), publicKey, fingerprint(publicKey));
    }

    private RSAKey fileKey() {
        String path = props.getPrivateKeyPath();
        if (path == null || path.isBlank()) {
            throw new IllegalStateException("EMIS_OAUTH2_JWK_PRIVATE_KEY_PATH 未配置：file 模式必须提供 PKCS#8 PEM 文件");
        }
        try {
            Path realPath = Path.of(path).toRealPath(LinkOption.NOFOLLOW_LINKS);
            String pem = Files.readString(realPath, StandardCharsets.US_ASCII);
            RSAPrivateKey privateKey = parsePrivateKey(pem);
            RSAPublicKey publicKey = publicKeyOf(privateKey);
            String kid = props.getKid() == null || props.getKid().isBlank()
                    ? fingerprint(publicKey)
                    : props.getKid().trim();
            log.info("OIDC JWKS loaded from file, kid={}", kid);
            return buildKey(privateKey, publicKey, kid);
        } catch (IllegalStateException ex) {
            throw ex;
        } catch (Exception ex) {
            throw new IllegalStateException("无法加载 OIDC 私钥文件（路径或格式错误，未输出密钥内容）：" + path, ex);
        }
    }

    private static RSAKey buildKey(RSAPrivateKey privateKey, RSAPublicKey publicKey, String kid) {
        return new RSAKey.Builder(publicKey)
                .privateKey(privateKey)
                .keyID(kid)
                .build();
    }

    private static KeyPair generateRsaKey(int keySize) {
        try {
            KeyPairGenerator generator = KeyPairGenerator.getInstance("RSA");
            generator.initialize(keySize);
            return generator.generateKeyPair();
        } catch (Exception ex) {
            throw new IllegalStateException("RSA 密钥生成失败", ex);
        }
    }

    /** 只接受 PKCS#8；PKCS#1 给出可执行的转换提示，不尝试自行解析 ASN.1。 */
    public static RSAPrivateKey parsePrivateKey(String pem) {
        if (pem == null || !pem.contains("-----BEGIN")) {
            throw new IllegalStateException("私钥文件不是 PEM 格式");
        }
        if (pem.contains("BEGIN RSA PRIVATE KEY")) {
            throw new IllegalStateException("检测到 PKCS#1 私钥，请转换为 PKCS#8：openssl pkcs8 -topk8 -nocrypt -in key.pem -out key-pkcs8.pem");
        }
        String base64 = pem.replaceAll("-----BEGIN [^-]+-----", "")
                .replaceAll("-----END [^-]+-----", "")
                .replaceAll("\\s", "");
        try {
            byte[] der = Base64.getDecoder().decode(base64);
            return (RSAPrivateKey) KeyFactory.getInstance("RSA")
                    .generatePrivate(new PKCS8EncodedKeySpec(der));
        } catch (Exception ex) {
            throw new IllegalStateException("PKCS#8 私钥解析失败（内容未输出）", ex);
        }
    }

    public static RSAPublicKey publicKeyOf(RSAPrivateKey privateKey) {
        if (!(privateKey instanceof RSAPrivateCrtKey crt)) {
            throw new IllegalStateException("私钥缺少 CRT 参数，无法推导公钥");
        }
        try {
            return (RSAPublicKey) KeyFactory.getInstance("RSA")
                    .generatePublic(new RSAPublicKeySpec(crt.getModulus(), crt.getPublicExponent()));
        } catch (Exception ex) {
            throw new IllegalStateException("无法由私钥推导公钥", ex);
        }
    }

    public static String fingerprint(RSAPublicKey publicKey) {
        try {
            byte[] hash = MessageDigest.getInstance("SHA-256").digest(publicKey.getEncoded());
            return HexFormat.of().formatHex(hash).substring(0, 16);
        } catch (Exception ex) {
            throw new IllegalStateException("公钥指纹计算失败", ex);
        }
    }
}
