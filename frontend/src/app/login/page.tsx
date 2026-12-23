"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button, Field, Loading, Notice } from "@/components/ui";
import { Logo } from "@/components/logo";
import { api, ApiError } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const state = useQuery({
    queryKey: ["auth-state"],
    queryFn: () => api<{ setup_required: boolean; setup_token_required: boolean }>("/auth/state"),
  });
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [token, setToken] = useState("");
  const [code, setCode] = useState("");
  const [askCode, setAskCode] = useState(false);
  const [remember, setRemember] = useState(false);
  const setup = state.data?.setup_required ?? false;
  const enter = useMutation({
    mutationKey: ["login"],
    mutationFn: () => api<{ username: string }>(setup ? "/auth/setup" : "/auth/login", { method: "POST", body: { username, password, ...(setup ? { setup_token: token } : { code, remember }) } }),
    onError: (e) => {
      if (e instanceof ApiError && e.code === "code_required") setAskCode(true);
    },
    onSuccess: () => {
      qc.clear();
      router.replace("/");
    },
  });

  return (
    <main className="grid min-h-dvh place-items-center p-5">
      <div className="w-full max-w-sm">
        <div className="mb-8 flex justify-center"><Logo className="scale-125" /></div>
        {state.isPending ? (
          <Loading label="Conectando con el servidor" />
        ) : state.error ? (
          <Notice kind="error" action={<Button small onClick={() => state.refetch()}>Reintentar</Button>}>
            {state.error.message}
          </Notice>
        ) : (
          <form
            className="space-y-5 rounded-2xl border border-line bg-panel p-6"
            onSubmit={(e) => {
              e.preventDefault();
              enter.mutate();
            }}
          >
            <div>
              <h1 className="text-xl font-semibold">{setup ? "Crear la cuenta de propietario" : "Iniciar sesión"}</h1>
              {setup && <p className="mt-1 text-sm text-soft">Es la única cuenta de esta instalación. Guarda la contraseña: no se puede recuperar por correo.</p>}
            </div>
            <Field label="Usuario">
              {(id) => <input id={id} className="field" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" minLength={3} autoCapitalize="none" autoCorrect="off" required autoFocus />}
            </Field>
            <Field label="Contraseña" hint={setup ? "12 caracteres como mínimo" : undefined}>
              {(id) => (
                <input id={id} type="password" className="field" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete={setup ? "new-password" : "current-password"} minLength={setup ? 12 : 1} required />
              )}
            </Field>
            {setup && state.data?.setup_token_required && (
              <Field label="Código de instalación" hint="El valor de DARTAN_SETUP_TOKEN en el servidor">
                {(id) => <input id={id} type="password" className="field" value={token} onChange={(e) => setToken(e.target.value)} autoComplete="off" required />}
              </Field>
            )}
            {!setup && askCode && (
              <Field label="Código de verificación" hint="Las 6 cifras de tu aplicación del móvil, o un código de recuperación.">
                {(id) => <input id={id} className="field" value={code} onChange={(e) => setCode(e.target.value)} autoComplete="one-time-code" autoCapitalize="none" maxLength={20} required autoFocus />}
              </Field>
            )}
            {!setup && (
              <label className="flex min-h-11 items-center gap-2.5 text-sm text-soft">
                <input type="checkbox" className="size-4 accent-brand" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
                Mantener la sesión abierta 30 días en este dispositivo
              </label>
            )}
            {enter.error && !(askCode && !code) && <Notice kind="error">{enter.error.message}</Notice>}
            <Button type="submit" variant="primary" busy={enter.isPending} className="w-full">
              {setup ? "Crear cuenta" : "Iniciar sesión"}
            </Button>
          </form>
        )}
      </div>
    </main>
  );
}
