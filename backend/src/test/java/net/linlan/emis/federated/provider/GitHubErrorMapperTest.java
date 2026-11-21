package net.linlan.emis.federated.provider;

import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

class GitHubErrorMapperTest {

    @Test
    void mapsCancelAndCodeErrors() {
        assertThat(GitHubErrorMapper.mapCallbackError("access_denied").getCode()).isEqualTo(40110);
        assertThat(GitHubErrorMapper.mapTokenError("bad_verification_code").getCode()).isEqualTo(40112);
    }

    @Test
    void mapsCredentialErrors() {
        for (String error : new String[]{"incorrect_client_credentials", "redirect_uri_mismatch"}) {
            assertThat(GitHubErrorMapper.mapTokenError(error).getCode()).isEqualTo(40114);
        }
    }
}