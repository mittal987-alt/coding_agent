export const authConfig = {
  jwtSecret: process.env.JWT_SECRET ?? "",
  jwtIssuer: process.env.JWT_ISSUER ?? "sample-dashboard",
  jwtAudience: process.env.JWT_AUDIENCE ?? "sample-web",
};
