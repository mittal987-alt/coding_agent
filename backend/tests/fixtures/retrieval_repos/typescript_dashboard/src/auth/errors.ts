export function unauthorized(message = "authentication required") {
  return Response.json({ error: message }, { status: 401 });
}

export function forbidden(message = "permission denied") {
  return Response.json({ error: message }, { status: 403 });
}
