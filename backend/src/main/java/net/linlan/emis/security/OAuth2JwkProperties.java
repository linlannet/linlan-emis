package net.linlan.emis.security;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

/**
 * OIDC JWKS 配置。
 * mode=file：从受限 PKCS#8 PEM 文件加载（生产默认）；mode=auto：仅 standalone 生成临时密钥、不落盘。
 */
@Component
@ConfigurationProperties(prefix = "emis.oauth2.jwk")
public class OAuth2JwkProperties {

    private String mode = "file";
    private String privateKeyPath = "";
    private String kid = "";
    private int keySize = 2048;

    public String getMode() { return mode; }
    public void setMode(String mode) { this.mode = mode == null ? "" : mode; }
    public String getPrivateKeyPath() { return privateKeyPath; }
    public void setPrivateKeyPath(String privateKeyPath) { this.privateKeyPath = privateKeyPath == null ? "" : privateKeyPath; }
    public String getKid() { return kid; }
    public void setKid(String kid) { this.kid = kid == null ? "" : kid; }
    public int getKeySize() { return keySize; }
    public void setKeySize(int keySize) { this.keySize = keySize; }
}
