package net.linlan.emis.scope;

import org.springframework.stereotype.Component;

import java.util.Collection;
import java.util.LinkedHashSet;
import java.util.Set;

/** 角色 → scope 白名单，以及与已注册/已授权范围的交集。 */
@Component
public class ScopeResolver {

    private final ScopeProperties properties;

    public ScopeResolver(ScopeProperties properties) {
        this.properties = properties;
    }

    public Set<String> resolve(Integer roleLevel) {
        if (!properties.isEnabled() || roleLevel == null) {
            return Set.of();
        }
        return properties.getRoleMapping().scopesOf(roleLevel);
    }

    public Set<String> intersect(Collection<String> left, Collection<String> right) {
        Set<String> result = new LinkedHashSet<>();
        if (left == null || right == null) {
            return result;
        }
        for (String value : left) {
            if (right.contains(value)) {
                result.add(value);
            }
        }
        return result;
    }

    public String join(Collection<String> scopes) {
        return scopes == null ? "" : String.join(" ", scopes);
    }

    public Set<String> parse(String scopeClaim) {
        Set<String> result = new LinkedHashSet<>();
        if (scopeClaim == null || scopeClaim.isBlank()) {
            return result;
        }
        for (String part : scopeClaim.trim().split("\\s+")) {
            if (!part.isBlank()) {
                result.add(part);
            }
        }
        return result;
    }
}
