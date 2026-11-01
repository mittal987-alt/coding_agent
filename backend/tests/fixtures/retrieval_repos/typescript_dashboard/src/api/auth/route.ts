import { authenticateRequest } from "../../auth/middleware";

export async function GET(request: Request) {
  const claims = authenticateRequest(
    request.headers.get("authorization") ?? "",
    process.env.JWT_SECRET ?? "",
    process.env.JWT_ISSUER ?? "sample-dashboard",
  );
  return Response.json({ subject: claims.sub });
}
