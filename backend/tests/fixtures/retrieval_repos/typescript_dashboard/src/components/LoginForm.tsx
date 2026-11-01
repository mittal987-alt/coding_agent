import React, { useState } from "react";
import { authenticateRequest } from "../auth/middleware";

export function LoginForm() {
  const [error, setError] = useState("");
  async function submit(token: string) {
    try {
      authenticateRequest(`Bearer ${token}`, "secret", "sample-dashboard");
    } catch (failure) {
      setError(String(failure));
    }
  }
  return <form onSubmit={() => submit("token")}><span>{error}</span></form>;
}
