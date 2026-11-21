package net.linlan.emis.scope;

import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class ScopeResolverTest {

    private final ScopeResolver resolver = new ScopeResolver(new ScopeProperties());

    @Test
    void experienceRoleHasNoSensitiveScopes() {
        assertThat(resolver.resolve(2))
                .contains("openid", "profile", "tenant", "binding:read", "binding:write")
                .doesNotContain("audit:read", "token:introspect", "token:revoke");
    }

    @Test
    void directorHasAllScopes() {
        assertThat(resolver.resolve(0)).contains("audit:read", "token:introspect", "user:read");
    }

    @Test
    void intersectDowngradesRequestedScopes() {
        assertThat(resolver.intersect(resolver.parse("openid profile audit:read"), resolver.resolve(2)))
                .containsExactly("openid", "profile");
    }

    @Test
    void rejectsUnknownScopeInConfiguration() {
        ScopeProperties props = new ScopeProperties();
        props.getRoleMapping().setLevel2(java.util.List.of("openid", "unknown:scope"));
        assertThatThrownBy(props::validate).isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("未知 scope");
    }

    @Test
    void rejectsSensitiveScopeForExperienceRole() {
        ScopeProperties props = new ScopeProperties();
        props.getRoleMapping().setLevel2(java.util.List.of("openid", "audit:read"));
        assertThatThrownBy(props::validate).isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("敏感");
    }
}
