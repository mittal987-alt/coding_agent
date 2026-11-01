package users

type User struct {
    ID string
    Email string
}

type Repository interface {
    FindByID(id string) (User, error)
    Insert(user User) error
}

func GetUserByID(repository Repository, id string) (User, error) {
    return repository.FindByID(id)
}

func CreateUser(repository Repository, email string) (User, error) {
    user := User{ID: email, Email: email}
    return user, repository.Insert(user)
}
