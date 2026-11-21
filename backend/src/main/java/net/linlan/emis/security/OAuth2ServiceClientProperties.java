package net.linlan.emis.security;

import jakarta.annotation.PostConstruct;
import net.linlan.emis.scope.ScopeCatalog;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

import java.time.Duration;
import java.util.LinkedHashSet;
import java.util.Set;

/**
 * 服务客户端（client_credentials）种子配置。默认关闭；grant 写死，不提供管理 CRUD。
 */
@Component
@ConfigurationProperties(prefix = "emis.oauth2.service-client")
public class OAuth2ServiceClientProperties {

    private boolean enabled = false;
    private String clientId = "emis-service";
    private String clientSecret = "";
    private Long tenantId;
    private String scopes = "tenant";
    private Duration tokenTtl = Duration.ofMinutes(5);

    @PostConstruct
    void validate() {
        if (!enabled) {
            return;
        }
        if (clientId == null || clientId.isBlank()) {
            throw new IllegalStateException("emis.oauth2.service-client.client-id 启用时不得为空");
        }
        if ("emis-introspector".equals(clientId) || "test-client".equals(clientId)) {
            throw new IllegalStateException("emis.oauth2.service-client.client-id 不得复用内置客户端");
        }
        if (tenantId == null || tenantId <= 0) {
            throw new IllegalStateException("emis.oauth2.service-client.tenant-id 启用时必填且 > 0");
        }
        Set<String> parsed = parsedScopes();
        if (parsed.isEmpty()) {
            throw new IllegalStateException("emis.oauth2.service-client.scopes 启用时不得为空");
        }
        if (parsed.contains(ScopeCatalog.OPENID)) {
            throw new IllegalStateException("服务客户端不得包含 openid scope");
        }
        for (String scope : parsed) {
            if (!ScopeCatalog.isKnown(scope)) {
                throw new IllegalStateException("服务客户端含未知 scope：" + scope);
            }
        }
        if (tokenTtl.compareTo(Duration.ofMinutes(15)) > 0) {
            throw new IllegalStateException("emis.oauth2.service-client.token-ttl 不得超过 15m");
        }
    }

    public Set<String> parsedScopes() {
        return new LinkedHashSet<>(ScopeCatalog.normalize(java.util.List.of(scopes == null ? "" : scopes)));
    }

    public boolean isEnabled() { return enabled; }
    public void setEnabled(boolean enabled) { this.enabled = enabled; }
    public String getClientId() { return clientId; }
    public void setClientId(String clientId) { this.clientId = clientId == null ? "" : clientId; }
    public String getClientSecret() { return clientSecret; }
    public void setClientSecret(String clientSecret) { this.clientSecret = clientSecret == null ? "" : clientSecret; }
    public Long getTenantId() { return tenantId; }
    public void setTenantId(Long tenantId) { this.tenantId = tenantId; }
    public String getScopes() { return scopes; }
    public void setScopes(String scopes) { this.scopes = scopes == null ? "" : scopes; }
    public Duration getTokenTtl() { return tokenTtl; }
    public void setTokenTtl(Duration tokenTtl) { this.tokenTtl = tokenTtl; }
}
