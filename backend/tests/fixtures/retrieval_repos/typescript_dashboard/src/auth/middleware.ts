import { validateJwt } from "./jwt";

export function authenticateRequest(authorization: string, secret: string, issuer: string) {
  const [scheme, token] = authorization.split(" ", 2);
  if (scheme.toLowerCase() !== "bearer") throw new Error("bearer token required");
  return validateJwt(token, secret, issuer);
}
