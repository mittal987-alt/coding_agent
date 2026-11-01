package auth

import "testing"

func TestValidateJWTRejectsWrongIssuer(t *testing.T) {
    _, err := ValidateJWT("token", "secret", "different-issuer")
    if err == nil { t.Fatal("expected issuer validation error") }
}
