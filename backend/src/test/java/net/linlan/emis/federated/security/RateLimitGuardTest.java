package net.linlan.emis.federated.security;

import jakarta.servlet.http.HttpServletRequest;
import net.linlan.emis.federated.config.FederatedProperties;
import net.linlan.emis.federated.error.FederatedException;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;

import static org.assertj.core.api.Assertions.assertThatThrownBy;

class RateLimitGuardTest {

    @Test
    void blocksAfterLimitWithinWindow() {
        FederatedProperties props = new FederatedProperties();
        props.getRateLimit().setLocalLoginPerMinute(2);
        RateLimitGuard guard = new RateLimitGuard(props, new ClientIpResolver(false));
        HttpServletRequest request = new MockHttpServletRequest();

        guard.checkLocalLogin(request);
        guard.checkLocalLogin(request);
        assertThatThrownBy(() -> guard.checkLocalLogin(request))
                .isInstanceOf(FederatedException.class)
                .extracting(ex -> ((FederatedException) ex).getCode()).isEqualTo(42900);
    }
}