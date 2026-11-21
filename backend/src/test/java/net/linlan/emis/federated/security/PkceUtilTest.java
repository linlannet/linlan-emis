package net.linlan.emis.federated.security;

import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

class PkceUtilTest {

    @Test
    void verifierHasRfc7636LengthAndIsUrlSafe() {
        String verifier = PkceUtil.verifier();
        assertThat(verifier).hasSize(43).doesNotContain("=", "+", "/");
    }

    @Test
    void challengeMatchesRfc7636AppendixBVector() {
        String verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk";
        assertThat(PkceUtil.challengeS256(verifier)).isEqualTo("E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM");
    }
}