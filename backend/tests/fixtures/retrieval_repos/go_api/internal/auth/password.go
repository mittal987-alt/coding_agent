package auth

import "crypto/sha256"

func HashPassword(password string) [32]byte {
    return sha256.Sum256([]byte(password))
}

func VerifyPassword(password string, expected [32]byte) bool {
    return HashPassword(password) == expected
}
