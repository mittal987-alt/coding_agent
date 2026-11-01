package users

type MemoryRepository struct {
    records map[string]User
}

func (repository *MemoryRepository) FindByID(id string) (User, error) {
    return repository.records[id], nil
}

func (repository *MemoryRepository) Insert(user User) error {
    repository.records[user.ID] = user
    return nil
}
