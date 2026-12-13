"""Email triage agent: Claude + the operations MCP server.

For each email in bandeja/ it looks up whatever it needs through the MCP tools
and files one triage record with a reply draft. It never sends anything.

    python agente.py                     # whole inbox
    python agente.py bandeja/c03.json    # one email
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

import anthropic
from anthropic import beta_async_tool
from anthropic.lib.tools.mcp import async_mcp_tool
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from operaciones.coste import Contador
from operaciones.herramientas import Categoria, Prioridad

RAIZ = Path(__file__).resolve().parent
MODELO = os.environ.get("MODELO", "claude-opus-5-5")
ESFUERZO = os.environ.get("ESFUERZO", "medium")

SISTEMA = """You triage incoming customer emails for Rueda Norte, a bike-parts distributor that sells to workshops.

For each email:
1. Find the facts before answering: look up any order reference, check stock for any product asked about, and search the policies for any rule that applies. Do not state anything about an order, stock or a policy that a tool did not return.
2. File exactly one triage record with registrar_triaje, as your last step.

The reply draft is for a person on the team to review and send. Write it in Spanish, short and direct, signed "Equipo Rueda Norte". No generic greetings like "Espero que estés bien".

Escalate to a person (escalar_a_persona = true) when the email asks for a refund or a credit note, when the customer is angry or threatens to leave, or when the tools do not answer the question. Priority is "alta" for anything blocking a customer's sale or a shipping incident, "baja" for general questions."""


@dataclass
class Resultado:
    correo_id: str
    herramientas: list[str] = field(default_factory=list)
    llamadas: int = 0
    coste_usd: float = 0.0
    parada: str = ""


def servidor_mcp() -> StdioServerParameters:
    return StdioServerParameters(command=sys.executable, args=[str(RAIZ / "servidor_mcp.py")], cwd=str(RAIZ), env={**os.environ})


def herramientas_del_correo(correo: dict, herramientas: list, sesion: ClientSession) -> list:
    """Binds the tools that identify someone to the email being processed.

    The model gives the order reference and the triage content; who sent the email and which email
    the triage belongs to come from the email itself. A prompt in the email body cannot make the agent
    read another customer's order or file a triage against another email.
    """
    remitente = correo["de"]
    triajes = 0

    async def llamar(nombre: str, argumentos: dict) -> str:
        r = await sesion.call_tool(nombre, argumentos)
        texto = "".join(c.text for c in r.content if c.type == "text")
        if r.is_error:
            raise RuntimeError(texto)
        return texto

    @beta_async_tool(name="buscar_pedido")
    async def buscar_pedido(referencia: str) -> str:
        """Look up one of this customer's orders by reference (e.g. RN-10244).

        Returns status, carrier, tracking number and amount, or encontrado=false if the order is not theirs.

        Args:
            referencia: Order reference as written in the email.
        """
        return await llamar("buscar_pedido", {"referencia": referencia, "remitente": remitente})

    @beta_async_tool(name="registrar_triaje")
    async def registrar_triaje(
        categoria: Categoria, prioridad: Prioridad, resumen: str, borrador_respuesta: str, escalar_a_persona: bool
    ) -> str:
        """File the triage result for this email. Call exactly once, as the last step.

        Args:
            categoria: What the email is about.
            prioridad: "alta" if it blocks a customer's sale or is a shipping incident, "baja" for general questions.
            resumen: One-line summary.
            borrador_respuesta: Reply draft in Spanish for a person to review, signed "Equipo Rueda Norte".
            escalar_a_persona: True for refunds, credit notes, angry customers, or anything the tools did not answer.
        """
        nonlocal triajes
        if triajes:
            raise RuntimeError("This email already has a triage record.")
        triajes += 1
        return await llamar("registrar_triaje", {
            "correo_id": correo["id"], "categoria": categoria, "prioridad": prioridad, "resumen": resumen,
            "borrador_respuesta": borrador_respuesta, "escalar_a_persona": escalar_a_persona})

    propias = {"buscar_pedido": buscar_pedido, "registrar_triaje": registrar_triaje}
    return [propias.get(t.name, t) for t in herramientas]


async def triar(cliente: anthropic.AsyncAnthropic, herramientas, correo: dict) -> Resultado:
    contador = Contador(correo["id"])
    resultado = Resultado(correo["id"])
    texto = f"Email id: {correo['id']}\nFrom: {correo['de']}\nSubject: {correo['asunto']}\n\n{correo['cuerpo']}"

    runner = cliente.beta.messages.tool_runner(
        model=MODELO,
        max_tokens=16000,
        system=SISTEMA,
        tools=herramientas,
        messages=[{"role": "user", "content": texto}],
        output_config={"effort": ESFUERZO},
        cache_control={"type": "ephemeral"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        max_iterations=8,
    )
    async for mensaje in runner:
        contador.registrar(MODELO, mensaje.usage)
        resultado.herramientas += [b.name for b in mensaje.content if b.type == "tool_use"]
        resultado.parada = mensaje.stop_reason or ""

    resultado.llamadas, resultado.coste_usd = contador.llamadas, contador.coste
    if resultado.parada == "refusal":
        print(f"  {correo['id']}: the model declined; needs a person", file=sys.stderr)
    elif "registrar_triaje" not in resultado.herramientas:
        print(f"  {correo['id']}: finished without a triage record", file=sys.stderr)
    return resultado


async def procesar(correos: list[dict], cliente: anthropic.AsyncAnthropic | None = None) -> list[Resultado]:
    cliente = cliente or anthropic.AsyncAnthropic()
    async with stdio_client(servidor_mcp()) as (lectura, escritura):
        async with ClientSession(lectura, escritura) as sesion:
            await sesion.initialize()
            herramientas = [async_mcp_tool(t, sesion) for t in (await sesion.list_tools()).tools]
            resultados, fatal = [], None
            for correo in correos:
                try:
                    propias = herramientas_del_correo(correo, herramientas, sesion)
                    resultados.append(await triar(cliente, propias, correo))
                except anthropic.AuthenticationError:
                    fatal = "No credentials: run `ant auth login` or set ANTHROPIC_API_KEY."
                except anthropic.RateLimitError:
                    print(f"  {correo['id']}: rate limited after retries, skipped", file=sys.stderr)
                except anthropic.APIStatusError as e:
                    print(f"  {correo['id']}: API error {e.status_code}: {e.message}", file=sys.stderr)
                except anthropic.APIConnectionError:
                    fatal = "Network error talking to the API."
                if fatal:
                    break
    # exit only after the MCP session closes, or the message is buried in an exception group
    if fatal:
        sys.exit(fatal)
    return resultados


def cargar(rutas: list[str]) -> list[dict]:
    archivos = [Path(r) for r in rutas] or sorted((RAIZ / "bandeja").glob("*.json"))
    return [json.loads(a.read_text(encoding="utf-8")) for a in archivos]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("correos", nargs="*", help="email JSON files (default: bandeja/*.json)")
    args = parser.parse_args()
    resultados = asyncio.run(procesar(cargar(args.correos)))
    total = sum(r.coste_usd for r in resultados)
    for r in resultados:
        print(f"{r.correo_id:6} {r.llamadas} calls  ${r.coste_usd:.4f}  tools: {', '.join(r.herramientas)}")
    if resultados:
        print(f"\n{len(resultados)} emails · ${total:.4f} total · ${total / len(resultados):.4f} per email")
    print("Triage records: python informe.py")


if __name__ == "__main__":
    main()
