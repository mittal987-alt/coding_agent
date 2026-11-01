package config

import "os"

type AuthConfig struct {
    JWTSecret string
    JWTIssuer string
    JWTAudience string
}

func LoadAuthConfig() AuthConfig {
    return AuthConfig{
        JWTSecret: os.Getenv("JWT_SECRET"),
        JWTIssuer: os.Getenv("JWT_ISSUER"),
        JWTAudience: os.Getenv("JWT_AUDIENCE"),
    }
}
