package net.linlan.emis.scope;

import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/** scope 封闭字典 v1（资源类型 + 动作；不做 ABAC/实例级授权）。 */
public final class ScopeCatalog {

    public static final String OPENID = "openid";
    public static final String PROFILE = "profile";
    public static final String TENANT = "tenant";
    public static final String BINDING_READ = "binding:read";
    public static final String BINDING_WRITE = "binding:write";
    public static final String USER_READ = "user:read";
    public static final String AUDIT_READ = "audit:read";
    public static final String TOKEN_INTROSPECT = "token:introspect";
    public static final String TOKEN_REVOKE = "token:revoke";

    public static final Set<String> ALL = Set.of(
            OPENID, PROFILE, TENANT, BINDING_READ, BINDING_WRITE,
            USER_READ, AUDIT_READ, TOKEN_INTROSPECT, TOKEN_REVOKE);

    private ScopeCatalog() {
    }

    public static boolean isKnown(String scope) {
        return scope != null && ALL.contains(scope.trim());
    }

    public static Set<String> normalize(List<String> raw) {
        Set<String> result = new LinkedHashSet<>();
        if (raw == null) {
            return result;
        }
        for (String item : raw) {
            if (item == null) {
                continue;
            }
            for (String part : item.split("[,\\s]+")) {
                String value = part.trim();
                if (!value.isEmpty()) {
                    result.add(value);
                }
            }
        }
        return result;
    }
}
