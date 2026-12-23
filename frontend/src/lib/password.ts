const ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"; // sin letras y cifras que se confunden

/** Cuatro grupos de cuatro, fáciles de copiar a mano: unos 79 bits. */
export function newPassword(): string {
  const out: string[] = [];
  while (out.length < 16) {
    for (const n of crypto.getRandomValues(new Uint8Array(16))) {
      if (n < 248 && out.length < 16) out.push(ALPHABET.charAt(n % ALPHABET.length)); // 248 = 8 × 31: sin sesgo
    }
  }
  return out.join("").replace(/(.{4})(?=.)/g, "$1-");
}
