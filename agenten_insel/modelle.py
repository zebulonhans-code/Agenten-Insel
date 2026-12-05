"""Anbindung der Sprachmodelle.

Jede Unterhaltung (= ein Tag eines Agenten) ist ein ``Gespraech``. Es merkt sich
seinen Verlauf selbst, weil manche Anbieter (Anthropic) ihre Antwortblöcke
unverändert zurückbekommen möchten.

Anbieter:
  anthropic          – Claude über das offizielle Anthropic-SDK
  openai             – OpenAI über das offizielle OpenAI-SDK
  openai_kompatibel  – alles mit OpenAI-kompatibler Chat-API (Gemini, Mistral,
                       DeepSeek, OpenRouter, Ollama, LM Studio, ...) über base_url
  zufall             – kein Modell, würfelt Handlungen (zum Testen ohne API-Schlüssel)
  skript             – kein Modell, spielt eine feste Liste von Handlungen ab
"""

from __future__ import annotations

import os
import random
import time
import json


class ModellFehler(RuntimeError):
    def __init__(self, text: str, ueberlastet: bool = False):
        super().__init__(text)
        self.ueberlastet = ueberlastet  # Ratenlimit/Überlastung: abwarten lohnt sich


class Gespraech:
    def __init__(self, system: str):
        self.system = system

    def sende(self, text: str) -> str:  # pragma: no cover - Schnittstelle
        raise NotImplementedError


# --------------------------------------------------------------------------
# Anthropic
# --------------------------------------------------------------------------


class AnthropicGespraech(Gespraech):
    def __init__(self, system: str, cfg: dict):
        super().__init__(system)
        try:
            import anthropic
        except ImportError as e:  # pragma: no cover
            raise ModellFehler("Bitte 'pip install anthropic' ausführen.") from e
        self._anthropic = anthropic
        kwargs = {}
        if cfg.get("api_key_env") and os.environ.get(cfg["api_key_env"]):
            kwargs["api_key"] = os.environ[cfg["api_key_env"]]
        try:
            self.client = anthropic.Anthropic(**kwargs)
        except anthropic.AnthropicError as e:
            raise ModellFehler(f"Anthropic-Client konnte nicht erstellt werden: {e}") from e
        self.modell = cfg.get("modell", "claude-opus-5-5")
        self.effort = cfg.get("effort", "medium")
        self.max_tokens = int(cfg.get("max_tokens", 16000))
        self.fallbacks = cfg.get("fallbacks", True)
        self.verlauf: list[dict] = []

    def sende(self, text: str) -> str:
        self.verlauf.append({"role": "user", "content": text})
        params = dict(
            model=self.modell,
            max_tokens=self.max_tokens,
            system=self.system,
            messages=self.verlauf,
            output_config={"effort": self.effort},
            cache_control={"type": "ephemeral"},  # der Tagesverlauf wächst nur hinten an
        )
        try:
            if self.fallbacks:
                antwort = self.client.beta.messages.create(
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default", **params)
            else:
                antwort = self.client.messages.create(**params)
        except self._anthropic.APIError as e:
            self.verlauf.pop()
            status = getattr(e, "status_code", None)
            raise ModellFehler(f"Anthropic-Fehler: {e}", ueberlastet=status in (429, 500, 502, 503, 504, 529)) from e
        # Antwortblöcke (auch Denkblöcke) unverändert weitergeben
        # Leere Textblöcke lehnt die API im nächsten Aufruf ab ("must contain non-whitespace text")
        inhalt = [blk for blk in antwort.content if not (blk.type == "text" and not blk.text.strip())]
        self.verlauf.append({"role": "assistant", "content": inhalt or [{"type": "text", "text": "…"}]})
        if antwort.stop_reason == "refusal":
            return '{"gedanke": "", "aktion": "warten", "notiz": null}'
        return "".join(b.text for b in antwort.content if b.type == "text")


# --------------------------------------------------------------------------
# OpenAI und OpenAI-kompatible Anbieter
# --------------------------------------------------------------------------


class OpenAIGespraech(Gespraech):
    def __init__(self, system: str, cfg: dict):
        super().__init__(system)
        try:
            import openai
        except ImportError as e:  # pragma: no cover
            raise ModellFehler("Bitte 'pip install openai' ausführen.") from e
        self._openai = openai
        kwargs = {}
        key_env = cfg.get("api_key_env") or ("OPENAI_API_KEY" if cfg.get("anbieter") == "openai" else None)
        # Lokale Server (Ollama, LM Studio) brauchen keinen Schlüssel, das SDK aber einen Wert
        kwargs["api_key"] = (os.environ.get(key_env) if key_env else None) or "kein-schluessel"
        if cfg.get("base_url"):
            kwargs["base_url"] = cfg["base_url"]
        kwargs["max_retries"] = int(cfg.get("wiederholungen", 4))  # 429/503 automatisch wiederholen
        kwargs["timeout"] = float(cfg.get("timeout", 180))
        try:
            self.client = openai.OpenAI(**kwargs)
        except openai.OpenAIError as e:
            raise ModellFehler(f"OpenAI-Client konnte nicht erstellt werden: {e}") from e
        self.modell = cfg["modell"]
        self.extra = cfg.get("extra", {})  # z. B. {"reasoning_effort": "low"}
        self.verlauf: list[dict] = [{"role": "system", "content": system}]

    def sende(self, text: str) -> str:
        self.verlauf.append({"role": "user", "content": text})
        try:
            antwort = self.client.chat.completions.create(model=self.modell, messages=self.verlauf, **self.extra)
        except self._openai.OpenAIError as e:
            self.verlauf.pop()
            status = getattr(e, "status_code", None)
            raise ModellFehler(f"API-Fehler ({self.modell}): {e}", ueberlastet=status in (429, 500, 502, 503, 504)) from e
        inhalt = antwort.choices[0].message.content or ""
        self.verlauf.append({"role": "assistant", "content": inhalt})
        return inhalt


# --------------------------------------------------------------------------
# Zufall (Testbetrieb ohne Modell)
# --------------------------------------------------------------------------


class ZufallGespraech(Gespraech):
    """Würfelt plausible Handlungen. Kennt keine Regeln, probiert nur herum."""

    VERBEN = ["gehe", "gehe", "gehe", "springe", "springe", "hebe", "wirf", "lege ab", "untersuche", "schüttle", "iss", "läute", "warte", "tanze"]
    RICHTUNGEN = ["nach Norden", "nach Osten", "nach Süden", "nach Westen"]

    def __init__(self, system: str, cfg: dict):
        super().__init__(system)
        self.rng = random.Random(cfg.get("seed"))
        self.verzoegerung = float(cfg.get("verzoegerung", 0))
        self.letzte_aktion: str | None = None
        self.erlebt: list[tuple[str, str]] = []  # (Handlung, Ergebnis)

    def _merke_ergebnis(self, text: str) -> None:
        if self.letzte_aktion and text.startswith("Ergebnis: "):
            ergebnis = text[len("Ergebnis: "):].split("\n", 1)[0]
            self.erlebt.append((self.letzte_aktion, ergebnis))

    def sende(self, text: str) -> str:
        if self.verzoegerung:
            time.sleep(self.verzoegerung)
        self._merke_ergebnis(text)
        if "Notizbuch" in text and "Sonne geht unter" in text:
            geklappt = [(a, e) for a, e in self.erlebt
                        if not any(w in e for w in ("Nichts passiert", "nicht", "Leere", "leer", "kein", "zu weit", "zu hoch"))]
            zeilen = [f"Heute habe ich {len(self.erlebt)} Dinge ausprobiert."]
            if geklappt:
                zeilen.append("Was funktioniert hat:")
                gesehen = set()
                for a, e in geklappt:
                    verb = a.split()[0]
                    if verb in gesehen:
                        continue
                    gesehen.add(verb)
                    zeilen.append(f"- »{a}«: {e}")
                    if len(gesehen) >= 4:
                        break
            else:
                zeilen.append("Nichts davon hat richtig funktioniert.")
            return json.dumps({"notiz": "\n".join(zeilen)}, ensure_ascii=False)
        verb = self.rng.choice(self.VERBEN)
        teile = [verb]
        if verb in ("hebe", "untersuche") and "#" in text and self.rng.random() < 0.7:
            nummern = [int(t.split()[0]) for t in text.split("#")[1:] if t.split() and t.split()[0].rstrip("(),.:").isdigit()]
            if nummern:
                teile.append(f"Stein #{self.rng.choice(nummern)}")
        if verb not in ("iss", "warte", "läute") and self.rng.random() < 0.85:
            teile.append(self.rng.choice(self.RICHTUNGEN))
        if verb == "hebe":
            teile.append("auf")
        self.letzte_aktion = " ".join(teile)
        return json.dumps({"gedanke": "(würfelt eine Handlung)", "aktion": self.letzte_aktion, "notiz": None}, ensure_ascii=False)


class SkriptGespraech(Gespraech):
    """Spielt eine feste Liste von Handlungen ab (z. B. um einen Lösungsweg vorzuführen)."""

    def __init__(self, system: str, cfg: dict):
        super().__init__(system)
        # aktionen: Liste für jeden Tag gleich, oder Liste von Listen (eine pro Tag)
        aktionen = cfg.get("aktionen", [])
        if aktionen and isinstance(aktionen[0], list):
            tag = int(cfg.get("tag", 1))
            aktionen = aktionen[tag - 1] if tag <= len(aktionen) else []
        self.aktionen = list(aktionen)
        abend = cfg.get("abendnotiz", "Ich habe meinen Plan abgearbeitet.")
        if isinstance(abend, list):
            abend = abend[min(len(abend), int(cfg.get("tag", 1))) - 1]
        self.abend = abend

    def sende(self, text: str) -> str:
        if "Sonne geht unter" in text and "Notizbuch" in text:
            return json.dumps({"notiz": self.abend}, ensure_ascii=False)
        aktion = self.aktionen.pop(0) if self.aktionen else "warte"
        return json.dumps({"gedanke": "(Skript)", "aktion": aktion, "notiz": None}, ensure_ascii=False)


ANBIETER = {
    "skript": SkriptGespraech,
    "anthropic": AnthropicGespraech,
    "openai": OpenAIGespraech,
    "openai_kompatibel": OpenAIGespraech,
    "zufall": ZufallGespraech,
}


def neues_gespraech(system: str, cfg: dict) -> Gespraech:
    anbieter = cfg.get("anbieter", "zufall")
    if anbieter not in ANBIETER:
        raise ModellFehler(f"Unbekannter Anbieter '{anbieter}'. Möglich: {', '.join(ANBIETER)}")
    return ANBIETER[anbieter](system, cfg)
