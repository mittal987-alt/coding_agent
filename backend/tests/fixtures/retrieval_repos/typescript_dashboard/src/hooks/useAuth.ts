import { useState } from "react";
import { validateJwt } from "../auth/jwt";

export function useAuth() {
  const [claims, setClaims] = useState<unknown>(null);
  function signIn(token: string) {
    setClaims(validateJwt(token, "secret", "sample-dashboard"));
  }
  return { claims, signIn };
}
