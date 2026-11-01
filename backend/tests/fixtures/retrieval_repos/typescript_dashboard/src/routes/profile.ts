import { getUserById } from "../users/userService";

export function getProfile(users: { id: string; email: string }[], userId: string) {
  const user = getUserById(users, userId);
  if (!user) throw new Error("user not found");
  return { id: user.id, email: user.email };
}
