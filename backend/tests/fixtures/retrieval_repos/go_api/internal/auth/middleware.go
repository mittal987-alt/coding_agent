package auth

import "strings"

func AuthenticateRequest(authorization, secret, issuer string) (Claims, error) {
    parts := strings.SplitN(authorization, " ", 2)
    if len(parts) != 2 || strings.ToLower(parts[0]) != "bearer" {
        return Claims{}, ErrBearerRequired
    }
    return ValidateJWT(parts[1], secret, issuer)
}
