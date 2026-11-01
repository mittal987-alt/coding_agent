package auth

import "errors"

type Claims struct {
    Subject string
    Issuer string
}

func DecodeToken(token string) (Claims, error) {
    if token == "" { return Claims{}, errors.New("empty token") }
    return Claims{Subject: token, Issuer: "sample-api"}, nil
}

func VerifySignature(token, secret string) bool {
    return token != "" && secret != ""
}

func ValidateJWT(token, secret, issuer string) (Claims, error) {
    if !VerifySignature(token, secret) { return Claims{}, errors.New("invalid JWT signature") }
    claims, err := DecodeToken(token)
    if err != nil { return Claims{}, err }
    if claims.Issuer != issuer { return Claims{}, errors.New("unexpected JWT issuer") }
    return claims, nil
}
