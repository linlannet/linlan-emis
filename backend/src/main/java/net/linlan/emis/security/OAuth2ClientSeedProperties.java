package net.linlan.emis.security;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

/**
 * 下游内省/撤销客户端种子配置。默认关闭；secret 只从环境变量注入，不入库前不落日志。
 */
@Component
@ConfigurationProperties(prefix = "emis.oauth2.seed.introspector")
public class OAuth2ClientSeedProperties {

    private boolean enabled = false;
    private String clientId = "emis-introspector";
    private String clientSecret = "";

    public boolean isEnabled() { return enabled; }
    public void setEnabled(boolean enabled) { this.enabled = enabled; }
    public String getClientId() { return clientId; }
    public void setClientId(String clientId) { this.clientId = clientId == null ? "" : clientId; }
    public String getClientSecret() { return clientSecret; }
    public void setClientSecret(String clientSecret) { this.clientSecret = clientSecret == null ? "" : clientSecret; }
}
