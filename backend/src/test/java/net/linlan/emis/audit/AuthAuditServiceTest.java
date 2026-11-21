package net.linlan.emis.audit;

import net.linlan.emis.federated.security.ClientIpResolver;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatCode;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class AuthAuditServiceTest {

    @Test
    void insertFailureDoesNotBreakMainFlow() {
        AuthAuditMapper mapper = mock(AuthAuditMapper.class);
        when(mapper.insert(any())).thenThrow(new IllegalStateException("db down"));
        AuthAuditService service = new AuthAuditService(mapper, true, new ClientIpResolver(false));

        assertThatCode(() -> service.success(LocalAuditEventType.LOCAL_LOGIN_SUCCESS, 1L, 2L, "admin"))
                .doesNotThrowAnyException();
        assertThat(service.getFailureCount()).isEqualTo(1);
    }

    @Test
    void disabledSwitchSkipsInsert() {
        AuthAuditMapper mapper = mock(AuthAuditMapper.class);
        AuthAuditService service = new AuthAuditService(mapper, false, new ClientIpResolver(false));

        service.success(LocalAuditEventType.LOCAL_LOGIN_SUCCESS, 1L, 2L, "admin");

        verify(mapper, never()).insert(any());
    }
}
