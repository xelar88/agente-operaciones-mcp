"""Prints the triage records and the cost per email from the local database."""
from operaciones.datos import conectar

with conectar() as con:
    for t in con.execute("SELECT * FROM triajes ORDER BY id"):
        coste = con.execute("SELECT COALESCE(SUM(coste_usd),0) FROM llamadas WHERE correo_id=?", (t["correo_id"],)).fetchone()[0]
        print(f"[{t['correo_id']}] {t['categoria']} · {t['prioridad']}{' · ESCALATE' if t['escalar'] else ''} · ${coste:.4f}")
        print(f"  {t['resumen']}")
        print("  " + t["borrador"].replace("\n", "\n  ") + "\n")
