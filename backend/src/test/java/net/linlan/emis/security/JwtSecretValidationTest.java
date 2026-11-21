package net.linlan.emis.security;

import net.linlan.emis.user.security.JwtUtil;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThatCode;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class JwtSecretValidationTest {

    @Test
    void rejectsMissingOrShortSecret() {
        assertThatThrownBy(() -> new JwtUtil("", 1000L))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("32");
        assertThatThrownBy(() -> new JwtUtil("1234567890123456789012345678901", 1000L))
                .isInstanceOf(IllegalStateException.class);
    }

    @Test
    void acceptsThirtyTwoBytes() {
        assertThatCode(() -> new JwtUtil("12345678901234567890123456789012", 1000L))
                .doesNotThrowAnyException();
    }
}
