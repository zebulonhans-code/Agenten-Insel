"""Das Prüfgerät: lässt die gemeinsame Lean-Datei von Lean 4 (mit Mathlib) prüfen.

Bestanden ist eine Datei nur, wenn
  * Lean sie ohne Fehler übersetzt,
  * sie mindestens einen Satz (theorem/lemma) enthält,
  * kein sorry/admit und keine eigenen axiom-Deklarationen vorkommen
    (eigene Annahmen gehören als Strukturen, Klassen oder Hypothesen in die Sätze),
  * keine Hintertüren benutzt werden (native_decide, unsafe, implemented_by, extern,
    Abschalten der Kernel-Prüfung), und
  * jeder Satz laut `#print axioms` nur von den drei Standard-Axiomen
    (propext, Classical.choice, Quot.sound) abhängt.
"""

from __future__ import annotations

import re
import subprocess
import time
from pathlib import Path

ERLAUBTE_AXIOME = {"propext", "Classical.choice", "Quot.sound"}

VERBOTEN = [
    (r"\bsorry\b", "benutzt sorry"),
    (r"\badmit\b", "benutzt admit"),
    (r"^\s*(?:@\[[^\]]*\]\s*)?(?:private\s+|protected\s+|noncomputable\s+)*axiom\s", "führt ein eigenes axiom ein"),
    (r"\bnative_decide\b", "benutzt native_decide (vertraut dem Compiler statt dem Kernel)"),
    (r"\bunsafe\b", "benutzt unsafe"),
    (r"\bimplemented_by\b", "benutzt implemented_by"),
    (r"@\[\s*extern", "benutzt extern"),
    (r"debug\.skipKernelTC", "schaltet die Kernel-Prüfung ab"),
    (r"\bLean\.ofReduceBool\b", "benutzt ofReduceBool"),
]

SATZ = re.compile(r"^\s*(?:@\[[^\]]*\]\s*)?(?:private\s+|protected\s+|nonrec\s+)*(?:theorem|lemma)\s+([^\s:({\[]+)", re.M)
NAMESPACE = re.compile(r"^\s*(namespace|section|end)\b[ \t]*([^\s-]*)", re.M)


def ohne_kommentare(code: str) -> str:
    code = re.sub(r"/-.*?-/", lambda m: " " * len(m.group(0)), code, flags=re.S)
    return re.sub(r"--[^\n]*", "", code)


def saetze(code: str) -> list[str]:
    """Volle Namen aller Sätze (namespace-Blöcke werden berücksichtigt)."""
    code = ohne_kommentare(code)
    ereignisse = [(m.start(), "satz", m.group(1)) for m in SATZ.finditer(code)]
    ereignisse += [(m.start(), m.group(1), m.group(2)) for m in NAMESPACE.finditer(code)]
    stapel: list[tuple[str, str]] = []
    namen = []
    for _, art, name in sorted(ereignisse):
        if art in ("namespace", "section"):
            stapel.append((art, name))
        elif art == "end":
            if stapel:
                stapel.pop()
        else:
            if name.startswith("_root_."):
                namen.append(name[len("_root_."):])
                continue
            praefix = ".".join(n for a, n in stapel if a == "namespace" and n)
            namen.append(f"{praefix}.{name}" if praefix else name)
    return namen


def vorpruefung(code: str) -> list[str]:
    gruende = []
    rein = ohne_kommentare(code)
    for muster, grund in VERBOTEN:
        if re.search(muster, rein, re.M):
            gruende.append(grund)
    if not re.search(r"^\s*import\s+Mathlib", rein, re.M):
        gruende.append("beginnt nicht mit `import Mathlib`")
    if not saetze(code):
        gruende.append("enthält keinen einzigen Satz (theorem/lemma)")
    return gruende


def axiome_aus_ausgabe(ausgabe: str) -> dict[str, set[str]]:
    """Liest die Ausgabe von #print axioms: 'X' depends on axioms: [a, b] / does not depend on any axioms."""
    ergebnis = {}
    for m in re.finditer(r"'([^']+)' depends on axioms: \[([^\]]*)\]", ausgabe):
        ergebnis[m.group(1)] = {a.strip() for a in m.group(2).split(",") if a.strip()}
    for m in re.finditer(r"'([^']+)' does not depend on any axioms", ausgabe):
        ergebnis[m.group(1)] = set()
    return ergebnis


def pruefe(code: str, projekt: Path, timeout: int = 900) -> dict:
    """Prüft die Datei im Lean-Projekt. Liefert {ok, gruende, ausgabe, saetze, dauer}."""
    t0 = time.time()
    code = code or ""
    gruende = vorpruefung(code)
    namen = saetze(code)
    if gruende:
        return {"ok": False, "gruende": gruende, "ausgabe": "", "saetze": namen, "dauer": 0}
    datei = projekt / "Gemeinsam.lean"
    anhang = "\n\n-- Prüfgerät: Axiome jedes Satzes\n" + "\n".join(f"#print axioms {n}" for n in namen) + "\n"
    datei.write_text(code.rstrip() + anhang, encoding="utf-8")
    try:
        lauf = subprocess.run(["lake", "env", "lean", datei.name], cwd=projekt, capture_output=True, text=True,
                              timeout=timeout)
        ausgabe = (lauf.stdout + lauf.stderr).strip()
        code_ok = lauf.returncode == 0
    except subprocess.TimeoutExpired:
        return {"ok": False, "gruende": [f"Lean brauchte länger als {timeout} Sekunden"], "ausgabe": "",
                "saetze": namen, "dauer": round(time.time() - t0)}
    except FileNotFoundError:
        raise RuntimeError("lake wurde nicht gefunden – ist Lean (elan) installiert?")
    # Pfad im Protokoll kürzen, Zeilennummern bleiben
    ausgabe = ausgabe.replace(str(datei), datei.name)
    if not code_ok or re.search(r":\d+:\d+: error", ausgabe):
        gruende.append("Lean meldet Fehler")
    if "declaration uses 'sorry'" in ausgabe:
        gruende.append("ein Satz benutzt sorry")
    axiome = axiome_aus_ausgabe(ausgabe)
    for n in namen:
        if n not in axiome:
            if code_ok:
                gruende.append(f"keine Axiom-Auskunft für {n}")
            continue
        fremd = axiome[n] - ERLAUBTE_AXIOME
        if fremd:
            gruende.append(f"{n} hängt von nicht erlaubten Axiomen ab: {', '.join(sorted(fremd))}")
    return {"ok": not gruende, "gruende": sorted(set(gruende), key=gruende.index), "ausgabe": ausgabe[-6000:],
            "saetze": namen, "dauer": round(time.time() - t0)}


# --------------------------------------------------------------------------
# Selbsttest vor jedem Lauf: erkennt das Prüfgerät gute und schlechte Dateien?
# --------------------------------------------------------------------------

GUT = """import Mathlib

namespace Probe

/-- Ein Teilchen auf der Geraden mit konstanter Geschwindigkeit. -/
structure Bewegung where
  x0 : ℝ
  v : ℝ

def ort (b : Bewegung) (t : ℝ) : ℝ := b.x0 + b.v * t

theorem ort_null (b : Bewegung) : ort b 0 = b.x0 := by
  simp [ort]

theorem differenz (b : Bewegung) (s t : ℝ) : ort b t - ort b s = b.v * (t - s) := by
  simp [ort]; ring

end Probe
"""

SCHLECHT = {
    "sorry": GUT.replace("simp [ort]; ring", "sorry"),
    "axiom": GUT.replace("end Probe", "axiom geschenkt : (1 : ℝ) = 2\n\nend Probe"),
    "fehler": GUT.replace("simp [ort]; ring", "rfl"),
}


def selbsttest(projekt: Path) -> bool:
    ok = True
    e = pruefe(GUT, projekt)
    print("gute Datei:", "bestanden" if e["ok"] else f"NICHT bestanden {e['gruende']}\n{e['ausgabe'][-1500:]}", flush=True)
    ok &= e["ok"]
    for name, code in SCHLECHT.items():
        e = pruefe(code, projekt)
        print(f"schlechte Datei ({name}):", "abgelehnt" if not e["ok"] else "FÄLSCHLICH bestanden", e["gruende"], flush=True)
        ok &= not e["ok"]
    return ok
