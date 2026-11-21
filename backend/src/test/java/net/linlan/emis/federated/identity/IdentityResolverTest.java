package net.linlan.emis.federated.identity;

import net.linlan.emis.federated.audit.FederatedAuditService;
import net.linlan.emis.federated.dto.ExternalIdentity;
import net.linlan.emis.federated.error.FederatedException;
import net.linlan.emis.federated.repository.FederatedIdentityMapper;
import net.linlan.emis.federated.repository.entity.FederatedIdentity;
import net.linlan.emis.user.entity.EmisUser;
import net.linlan.emis.user.mapper.EmisUserMapper;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class IdentityResolverTest {

    private final FederatedIdentityMapper identityMapper = mock(FederatedIdentityMapper.class);
    private final EmisUserMapper userMapper = mock(EmisUserMapper.class);
    private final FederatedAuditService audit = mock(FederatedAuditService.class);
    private final IdentityResolver resolver = new IdentityResolver(identityMapper, userMapper, audit);

    @Test
    void boundSubjectLogsInWithoutEmailLookup() {
        EmisUser user = user(1L, 2, "0", "0");
        FederatedIdentity binding = new FederatedIdentity();
        binding.setUserId(1L);
        when(identityMapper.findActiveBySubject("github", "123")).thenReturn(binding);
        when(userMapper.findByIdIncludeDeleted(1L)).thenReturn(user);

        IdentityResolver.Resolution resolution = resolver.resolve(identity("github", "123", "other@example.com"), true);
        assertThat(resolution.kind()).isEqualTo(IdentityResolver.Resolution.Kind.LOGIN);
        assertThat(resolution.user().getUserId()).isEqualTo(1L);
        org.mockito.Mockito.verify(userMapper, org.mockito.Mockito.never()).countActiveByEmail(anyString());
    }

    @Test
    void historicUnbindRequiresRebind() {
        when(identityMapper.findActiveBySubject("github", "123")).thenReturn(null);
        when(identityMapper.countHistoric("github", "123")).thenReturn(1);

        assertThatThrownBy(() -> resolver.resolve(identity("github", "123", null), true))
                .isInstanceOf(FederatedException.class)
                .extracting(ex -> ((FederatedException) ex).getCode()).isEqualTo(40310);
    }

    @Test
    void emailConflictIsRejected() {
        when(identityMapper.findActiveBySubject("github", "123")).thenReturn(null);
        when(identityMapper.countHistoric("github", "123")).thenReturn(0);
        when(userMapper.countActiveByEmail("user@example.com")).thenReturn(1);

        assertThatThrownBy(() -> resolver.resolve(identity("github", "123", "User@Example.com"), true))
                .isInstanceOf(FederatedException.class)
                .extracting(ex -> ((FederatedException) ex).getCode()).isEqualTo(40910);
    }

    @Test
    void provisioningDisabledIsRejected() {
        when(identityMapper.findActiveBySubject("wechat", "union-1")).thenReturn(null);
        when(identityMapper.countHistoric("wechat", "union-1")).thenReturn(0);

        assertThatThrownBy(() -> resolver.resolve(identity("wechat", "union-1", null), false))
                .isInstanceOf(FederatedException.class)
                .extracting(ex -> ((FederatedException) ex).getCode()).isEqualTo(40310);
    }

    @Test
    void missingUnionIdIsRejectedBeforeAnythingElse() {
        assertThatThrownBy(() -> resolver.resolve(identity("wechat", "", null), true))
                .isInstanceOf(FederatedException.class)
                .extracting(ex -> ((FederatedException) ex).getCode()).isEqualTo(40115);
    }

    @Test
    void disabledUserIsRejected() {
        FederatedIdentity binding = new FederatedIdentity();
        binding.setUserId(1L);
        when(identityMapper.findActiveBySubject("github", "123")).thenReturn(binding);
        when(userMapper.findByIdIncludeDeleted(1L)).thenReturn(user(1L, 2, "1", "0"));

        assertThatThrownBy(() -> resolver.resolve(identity("github", "123", null), true))
                .isInstanceOf(FederatedException.class)
                .extracting(ex -> ((FederatedException) ex).getCode()).isEqualTo(40311);
    }

    private static ExternalIdentity identity(String provider, String subject, String email) {
        return new ExternalIdentity(provider, subject, null, "name", null, email, null);
    }

    private static EmisUser user(Long id, int role, String status, String delFlag) {
        EmisUser user = new EmisUser();
        user.setUserId(id);
        user.setTenantId(2L);
        user.setRoleLevel(role);
        user.setUserName("gh_123");
        user.setStatus(status);
        user.setDelFlag(delFlag);
        return user;
    }
}