package net.linlan.emis.federated.security;

import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;

import static org.assertj.core.api.Assertions.assertThat;

class ClientIpResolverTest {

    @Test
    void ignoresForwardedForByDefault() {
        MockHttpServletRequest request = new MockHttpServletRequest();
        request.setRemoteAddr("10.0.0.7");
        request.addHeader("X-Forwarded-For", "1.2.3.4, 5.6.7.8");

        assertThat(new ClientIpResolver(false).resolve(request)).isEqualTo("10.0.0.7");
    }

    @Test
    void usesFirstHopWhenExplicitlyTrusted() {
        MockHttpServletRequest request = new MockHttpServletRequest();
        request.setRemoteAddr("10.0.0.7");
        request.addHeader("X-Forwarded-For", "1.2.3.4, 5.6.7.8");

        assertThat(new ClientIpResolver(true).resolve(request)).isEqualTo("1.2.3.4");
    }

    @Test
    void fallsBackToRemoteAddrWhenHeaderMissing() {
        MockHttpServletRequest request = new MockHttpServletRequest();
        request.setRemoteAddr("192.168.1.9");

        assertThat(new ClientIpResolver(true).resolve(request)).isEqualTo("192.168.1.9");
    }
}
