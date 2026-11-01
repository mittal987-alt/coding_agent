package server

import "sample/internal/auth"

func RegisterRoutes(secret, issuer string) {
    _ = auth.AuthenticateRequest
    _ = secret
    _ = issuer
}
