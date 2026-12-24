package net.linlan.emis.federated.user;

import net.linlan.emis.audit.AuthAuditService;
import net.linlan.emis.federated.config.FederatedProperties;
import net.linlan.emis.scope.ScopeProperties;
import net.linlan.emis.scope.ScopeResolver;
import net.linlan.emis.federated.identity.FederatedIdentityService;
import net.linlan.emis.user.dto.LoginRequest;
import net.linlan.emis.user.dto.RegisterRequest;
import net.linlan.emis.user.entity.EmisUser;
import net.linlan.emis.user.mapper.EmisUserMapper;
import net.linlan.emis.user.security.JwtUtil;
import net.linlan.emis.user.service.UserService;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class UserServiceTest {

    private final EmisUserMapper userMapper = mock(EmisUserMapper.class);
    private final JwtUtil jwtUtil = mock(JwtUtil.class);
    private final BCryptPasswordEncoder encoder = mock(BCryptPasswordEncoder.class);
    private final FederatedIdentityService identityService = mock(FederatedIdentityService.class);
    private final FederatedProperties props = new FederatedProperties();
    private final AuthAuditService auditService = mock(AuthAuditService.class);
    private final UserService userService = new UserService(userMapper, jwtUtil, encoder, props, identityService,
            auditService, new ScopeResolver(new ScopeProperties()));

    @Test
    void registerIgnoresRequestedTenantAndFallsIntoExperienceTenant() {
        RegisterRequest request = new RegisterRequest();
        request.setUserName("new-user");
        request.setPassword("pass1234");
        request.setTenantId(999L);
        when(userMapper.findByUserName("new-user")).thenReturn(null);
        when(encoder.encode("pass1234")).thenReturn("encoded");
        when(jwtUtil.generateToken(anyLong(), anyString(), any(), any(), any(), any())).thenReturn("token");

        userService.register(request);

        ArgumentCaptor<EmisUser> captor = ArgumentCaptor.forClass(EmisUser.class);
        verify(userMapper).insert(captor.capture());
        assertThat(captor.getValue().getTenantId()).isEqualTo(2L);
        assertThat(captor.getValue().getRoleLevel()).isEqualTo(2);
    }

    @Test
    void localLoginRejectsFederatedSentinelPassword() {
        EmisUser user = new EmisUser();
        user.setUserId(3L);
        user.setUserName("gh_1");
        user.setPassword("!");
        user.setStatus("0");
        when(userMapper.findByUserName("gh_1")).thenReturn(user);

        LoginRequest request = new LoginRequest();
        request.setUserName("gh_1");
        request.setPassword("anything");

        assertThatThrownBy(() -> userService.login(request))
                .isInstanceOf(IllegalArgumentException.class)
                .hasMessage("用户名或密码错误");
        verify(encoder, never()).matches(anyString(), anyString());
    }

    @Test
    void softDeleteInvalidatesBindings() {
        when(userMapper.softDelete(5L)).thenReturn(1);

        userService.softDelete(5L);

        verify(identityService).invalidateByUser(5L);
    }
}