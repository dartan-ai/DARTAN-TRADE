"use client";

import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
import { ApiError } from "@/lib/api";

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(() => {
    // Cualquier 401 invalida la identidad; la estructura de la aplicación lleva entonces al inicio de sesión.
    const onError = (e: Error, _: unknown, __?: unknown, m?: { options: { mutationKey?: readonly unknown[] } }) => {
      if (e instanceof ApiError && e.status === 401 && m?.options.mutationKey?.[0] !== "login") c.setQueryData(["me"], null);
    };
    const c: QueryClient = new QueryClient({
      queryCache: new QueryCache({ onError: (e, q) => q.queryKey[0] !== "me" && onError(e, null) }),
      mutationCache: new MutationCache({ onError: (e, v, r, m) => onError(e, v, r, m) }),
      defaultOptions: {
        queries: {
          staleTime: 4000,
          retry: (n, e) => n < 2 && !(e instanceof ApiError && e.status >= 400 && e.status < 500),
        },
      },
    });
    return c;
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
