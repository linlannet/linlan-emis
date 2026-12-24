package net.linlan.emis.federated;

import jakarta.servlet.http.Cookie;
import net.linlan.emis.federated.provider.GitHubEndpoints;
import net.linlan.emis.federated.provider.ProviderHttpClient;
import net.linlan.emis.federated.provider.WechatEndpoints;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.http.MediaType;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.springframework.web.util.UriComponentsBuilder;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.anyMap;
import static org.mockito.ArgumentMatchers.argThat;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@ActiveProfiles("standalone")
@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:h2:mem:fedtest;DB_CLOSE_DELAY=-1;MODE=MySQL",
        "spring.datasource.driver-class-name=org.h2.Driver",
        "spring.datasource.username=sa",
        "spring.datasource.password=",
        "emis.federated.github.enabled=true",
        "emis.federated.github.client-id=test-client-id",
        "emis.federated.github.client-secret=test-secret",
        "emis.federated.github.redirect-uri=http://localhost:8080/api/auth/federated/github/callback",
        "emis.federated.wechat.enabled=true",
        "emis.federated.wechat.app-id=wx-app-id",
        "emis.federated.wechat.app-secret=wx-secret",
        "emis.federated.wechat.redirect-uri=http://localhost:8080/api/auth/federated/wechat/callback",
        "emis.federated.provisioning.default-tenant-id=2"
})
@AutoConfigureMockMvc
class FederatedLoginIT {

    @Autowired
    private MockMvc mockMvc;

    @MockitoBean
    private ProviderHttpClient http;

    @Test
    void githubFirstLoginProvisionsExperienceTenant() throws Exception {
        stubGithub("12345", "octocat");

        Flow flow = init("github");
        mockMvc.perform(get("/api/auth/federated/github/callback")
                        .param("code", "gh-code-1")
                        .param("state", flow.state())
                        .cookie(new Cookie("EMIS_FED_STATE", flow.cookie())))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.code").value(200))
                .andExpect(jsonPath("$.data.tenantId").value(2))
                .andExpect(jsonPath("$.data.roleLevel").value(2))
                .andExpect(jsonPath("$.data.userName").value("gh_12345"))
                .andExpect(jsonPath("$.data.token").isNotEmpty());
    }

    @Test
    void replayedAuthorizationCodeIsRejected() throws Exception {
        stubGithub("22222", "replay-user");

        Flow first = init("github");
        mockMvc.perform(get("/api/auth/federated/github/callback")
                        .param("code", "gh-replay-code")
                        .param("state", first.state())
                        .cookie(new Cookie("EMIS_FED_STATE", first.cookie())))
                .andExpect(status().isOk());

        Flow second = init("github");
        mockMvc.perform(get("/api/auth/federated/github/callback")
                        .param("code", "gh-replay-code")
                        .param("state", second.state())
                        .cookie(new Cookie("EMIS_FED_STATE", second.cookie())))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value(40112));
    }

    @Test
    void emailConflictRequiresLocalBinding() throws Exception {
        stubGithub("33333", "conflict-user");
        when(http.getJson(eq(GitHubEndpoints.EMAILS_URL), anyMap()))
                .thenReturn("[{\"email\":\"conflict@example.com\",\"primary\":true,\"verified\":true}]");
        mockMvc.perform(post("/api/auth/register")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"userName\":\"local-conflict\",\"password\":\"pass1234\",\"email\":\"conflict@example.com\"}"))
                .andExpect(status().isOk());

        Flow flow = init("github");
        mockMvc.perform(get("/api/auth/federated/github/callback")
                        .param("code", "gh-conflict-code")
                        .param("state", flow.state())
                        .cookie(new Cookie("EMIS_FED_STATE", flow.cookie())))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value(40910));
    }

    @Test
    void wechatMissingUnionIdIsRejected() throws Exception {
        when(http.getJson(argThat(url -> url != null && url.startsWith(WechatEndpoints.ACCESS_TOKEN_URL)), anyMap()))
                .thenReturn("{\"access_token\":\"wx-token\",\"openid\":\"openid-without-unionid\"}");

        Flow flow = init("wechat");
        mockMvc.perform(get("/api/auth/federated/wechat/callback")
                        .param("code", "wx-code-1")
                        .param("state", flow.state())
                        .cookie(new Cookie("EMIS_FED_STATE", flow.cookie())))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value(40115))
                .andExpect(jsonPath("$.data").doesNotExist());
    }

    @Test
    void forgedHeadersCannotElevateRole() throws Exception {
        mockMvc.perform(get("/api/auth/user/count")
                        .header("X-Role-Level", "0")
                        .header("X-User-Id", "1")
                        .header("X-Tenant-Id", "999"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void redirectModeCallbackCarriesTokenInFragment() throws Exception {
        stubGithub("44444", "redirect-user");

        MvcResult authorize = mockMvc.perform(get("/api/auth/federated/github/authorize")
                        .param("response_mode", "redirect"))
                .andExpect(status().isFound())
                .andReturn();
        String location = authorize.getResponse().getHeader("Location");
        String state = UriComponentsBuilder.fromUriString(location).build()
                .getQueryParams().getFirst("state");
        String cookie = authorize.getResponse().getHeader("Set-Cookie")
                .split(";")[0].split("=", 2)[1];

        MvcResult callback = mockMvc.perform(get("/api/auth/federated/github/callback")
                        .param("code", "gh-redirect-code")
                        .param("state", state)
                        .cookie(new Cookie("EMIS_FED_STATE", cookie)))
                .andExpect(status().isFound())
                .andReturn();
        assertThat(callback.getResponse().getHeader("Location"))
                .contains("#access_token=");
    }

    private void stubGithub(String id, String login) {
        when(http.postForm(eq(GitHubEndpoints.TOKEN_URL), anyMap(), anyMap()))
                .thenReturn("{\"access_token\":\"ghu_test-token\",\"token_type\":\"bearer\"}");
        when(http.getJson(eq(GitHubEndpoints.USER_URL), anyMap()))
                .thenReturn("{\"id\":" + id + ",\"login\":\"" + login + "\","
                        + "\"name\":\"" + login + "\",\"avatar_url\":\"https://avatars.example/u/" + id + "\"}");
        when(http.getJson(eq(GitHubEndpoints.EMAILS_URL), anyMap())).thenReturn("[]");
    }

    private Flow init(String provider) throws Exception {
        MvcResult result = mockMvc.perform(get("/api/auth/federated/" + provider + "/authorize")
                        .param("response_mode", "json"))
                .andExpect(status().isFound())
                .andReturn();
        String location = result.getResponse().getHeader("Location");
        String state = UriComponentsBuilder.fromUriString(location).build()
                .getQueryParams().getFirst("state");
        String setCookie = result.getResponse().getHeader("Set-Cookie");
        String cookie = setCookie.split(";")[0].split("=", 2)[1];
        return new Flow(state, cookie);
    }

    private record Flow(String state, String cookie) {
    }
}