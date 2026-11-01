package handlers

import "sample/internal/users"

func GetProfile(repository users.Repository, userID string) (users.User, error) {
    return users.GetUserByID(repository, userID)
}
