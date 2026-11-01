import type { User } from "./userService";

export class UserStore {
  constructor(private readonly users: User[]) {}

  findById(id: string): User | undefined {
    return this.users.find((user) => user.id === id);
  }
}
