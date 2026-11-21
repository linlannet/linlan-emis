package net.linlan.emis.federated.audit;

import net.linlan.emis.federated.config.FederatedProperties;
import net.linlan.emis.federated.repository.FederatedAuditMapper;
import net.linlan.emis.federated.security.ClientIpResolver;
import org.junit.jupiter.api.Test;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.assertj.core.api.Assertions.assertThatCode;

class FederatedAuditServiceTest {

    @Test
    void auditFailureDoesNotBreakMainFlow() {
        FederatedAuditMapper mapper = mock(FederatedAuditMapper.class);
        when(mapper.insert(any())).thenThrow(new IllegalStateException("db down"));
        FederatedAuditService service = new FederatedAuditService(mapper, new FederatedProperties(), new ClientIpResolver(false));

        assertThatCode(() -> service.record(FederatedAuditEventType.LOGIN_SUCCESS, "github", "success",
                null, 1L, 2L, "123456789", null)).doesNotThrowAnyException();
        verify(mapper).insert(any());
    }
}