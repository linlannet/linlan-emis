package net.linlan.emis.federated.state;

import jakarta.servlet.http.Cookie;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;

import static org.assertj.core.api.Assertions.assertThat;

class StateCookieSupportTest {

    private final StateCookieSupport support = new StateCookieSupport();

    @Test
    void cookieIsDigestNotPlainTextAndVerifies() {
        MockHttpServletRequest request = new MockHttpServletRequest();
        request.setServerName("localhost");
        MockHttpServletResponse response = new MockHttpServletResponse();

        support.write(request, response, "plain-state-value");

        String header = response.getHeader("Set-Cookie");
        assertThat(header).contains("HttpOnly").contains("SameSite=Lax")
                .contains("Path=/api/auth/federated").doesNotContain("plain-state-value");
        String value = header.substring(header.indexOf('=') + 1, header.indexOf(';'));

        MockHttpServletRequest callback = new MockHttpServletRequest();
        callback.setCookies(new Cookie(StateCookieSupport.COOKIE_NAME, value));
        assertThat(support.verify(callback, "plain-state-value")).isTrue();
        assertThat(support.verify(callback, "tampered-state")).isFalse();
        assertThat(support.verify(new MockHttpServletRequest(), "plain-state-value")).isFalse();
    }
}