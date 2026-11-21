package net.linlan.emis.federated.security;

import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

class SensitiveMaskerTest {

    @Test
    void masksMiddleOfSubject() {
        assertThat(SensitiveMasker.maskSubject("123456789")).isEqualTo("123***789");
        assertThat(SensitiveMasker.maskSubject("abc")).isEqualTo("***");
        assertThat(SensitiveMasker.maskSubject(null)).isNull();
    }

    @Test
    void masksEmailLocalPart() {
        assertThat(SensitiveMasker.maskEmail("alice@example.com")).isEqualTo("a***@example.com");
        assertThat(SensitiveMasker.maskEmail(null)).isNull();
    }
}