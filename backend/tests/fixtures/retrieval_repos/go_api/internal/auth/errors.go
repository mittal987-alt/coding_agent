package auth

import "errors"

var ErrBearerRequired = errors.New("bearer token required")
var ErrUnauthorized = errors.New("authentication required")
