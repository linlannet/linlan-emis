package net.linlan.emis.federated.security;

import net.linlan.emis.federated.config.FederatedProperties;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

class RedirectWhitelistTest {

    private RedirectWhitelist whitelist(String... entries) {
        FederatedProperties props = new FederatedProperties();
        props.setRedirectWhitelist(List.of(entries));
        return new RedirectWhitelist(props);
    }

    @Test
    void matchesExactly() {
        RedirectWhitelist whitelist = whitelist("https://app.example.com:443/home");
        assertThat(whitelist.matches("https://app.example.com/home")).isTrue();
        assertThat(whitelist.matches("https://app.example.com:443/home")).isTrue();
        assertThat(whitelist.matches("https://app.example.com/home?x=1")).isTrue();
    }

    @Test
    void rejectsLookalikeHostsAndDifferentPorts() {
        RedirectWhitelist whitelist = whitelist("https://good.com/home");
        assertThat(whitelist.matches("https://good.com.evil.com/home")).isFalse();
        assertThat(whitelist.matches("https://good.com@evil.com/home")).isFalse();
        assertThat(whitelist.matches("https://good.com:8443/home")).isFalse();
        assertThat(whitelist.matches("http://good.com/home")).isFalse();
    }

    @Test
    void emptyWhitelistOnlyAllowsDefault() {
        RedirectWhitelist whitelist = whitelist();
        assertThat(whitelist.resolve("https://evil.com")).isEqualTo("/");
        assertThat(whitelist.resolve(null)).isEqualTo("/");
    }
}