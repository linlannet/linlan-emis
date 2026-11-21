package net.linlan.emis.scope;

import jakarta.annotation.PostConstruct;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/**
 * scope 配置：角色白名单由配置驱动（level-0/1/2），不建 scope 实体表。
 */
@Component
@ConfigurationProperties(prefix = "emis.scope")
public class ScopeProperties {

    private boolean enabled = true;
    private String dictionaryVersion = "v1";
    private boolean auditDowngradeEnabled = true;
    private RoleMapping roleMapping = new RoleMapping();

    @PostConstruct
    void validate() {
        for (int level = 0; level <= 2; level++) {
            for (String scope : roleMapping.scopesOf(level)) {
                if (!ScopeCatalog.isKnown(scope)) {
                    throw new IllegalStateException("emis.scope.role-mapping.level-" + level
                            + " 含未知 scope：" + scope);
                }
            }
        }
        Set<String> level2 = roleMapping.scopesOf(2);
        if (level2.contains(ScopeCatalog.AUDIT_READ)
                || level2.contains(ScopeCatalog.TOKEN_INTROSPECT)
                || level2.contains(ScopeCatalog.TOKEN_REVOKE)) {
            throw new IllegalStateException("level-2（体验角色）不得包含 audit/token 类敏感 scope");
        }
    }

    public static class RoleMapping {
        private List<String> level0 = List.of(
                "openid", "profile", "tenant", "binding:read", "binding:write",
                "user:read", "audit:read", "token:introspect", "token:revoke");
        private List<String> level1 = List.of(
                "openid", "profile", "tenant", "binding:read", "binding:write", "user:read");
        private List<String> level2 = List.of(
                "openid", "profile", "tenant", "binding:read", "binding:write");

        public Set<String> scopesOf(int level) {
            List<String> source = switch (level) {
                case 0 -> level0;
                case 1 -> level1;
                default -> level2;
            };
            return new LinkedHashSet<>(ScopeCatalog.normalize(source));
        }

        public List<String> getLevel0() { return level0; }
        public void setLevel0(List<String> level0) { this.level0 = level0; }
        public List<String> getLevel1() { return level1; }
        public void setLevel1(List<String> level1) { this.level1 = level1; }
        public List<String> getLevel2() { return level2; }
        public void setLevel2(List<String> level2) { this.level2 = level2; }
    }

    public boolean isEnabled() { return enabled; }
    public void setEnabled(boolean enabled) { this.enabled = enabled; }
    public String getDictionaryVersion() { return dictionaryVersion; }
    public void setDictionaryVersion(String dictionaryVersion) { this.dictionaryVersion = dictionaryVersion; }
    public boolean isAuditDowngradeEnabled() { return auditDowngradeEnabled; }
    public void setAuditDowngradeEnabled(boolean auditDowngradeEnabled) { this.auditDowngradeEnabled = auditDowngradeEnabled; }
    public RoleMapping getRoleMapping() { return roleMapping; }
    public void setRoleMapping(RoleMapping roleMapping) { this.roleMapping = roleMapping; }
}
