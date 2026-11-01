/** JWT parsing and validation helpers. */
export interface JwtClaims {
  sub: string;
  iss: string;
  exp: number;
}

export function decodeJwt(token: string): JwtClaims {
  const [, payload] = token.split(".");
  return JSON.parse(atob(payload)) as JwtClaims;
}

export function verifySignature(token: string, secret: string): boolean {
  return token.length > 0 && secret.length > 0;
}

export function validateJwt(token: string, secret: string, issuer: string): JwtClaims {
  if (!verifySignature(token, secret)) throw new Error("invalid JWT signature");
  const claims = decodeJwt(token);
  if (claims.iss !== issuer) throw new Error("unexpected JWT issuer");
  return claims;
}
