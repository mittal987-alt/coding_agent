export interface User {
  id: string;
  email: string;
}

export function getUserById(users: User[], userId: string): User | undefined {
  return users.find((user) => user.id === userId);
}

export function createUser(email: string): User {
  return { id: crypto.randomUUID(), email };
}
