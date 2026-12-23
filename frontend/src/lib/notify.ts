/** Avisos del sistema operativo mientras la aplicación está abierta en una pestaña. */
export const canNotify = () => typeof window !== "undefined" && "Notification" in window && window.isSecureContext;

export function notify(id: number, title: string, body: string) {
  let on = false;
  try {
    on = localStorage.getItem("dartan.desktop") === "true";
  } catch {
    return; // almacenamiento bloqueado por el navegador
  }
  if (!on || !canNotify() || Notification.permission !== "granted") return;
  try {
    const n = new Notification(title, { body, tag: `dartan-${id}` });
    n.onclick = () => {
      window.focus();
      n.close();
    };
  } catch {
    // Chrome en Android no admite este tipo de aviso.
  }
}
