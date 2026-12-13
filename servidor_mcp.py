"""MCP server exposing the operations tools over stdio.

Works with any MCP client: this repo's agent, Claude Code, Claude Desktop.
    python servidor_mcp.py

Trust boundary: the server is a staff tool and trusts its client with `remitente` and `correo_id`.
When the input is a customer email (untrusted text), the client must fill those from the email itself,
never from the model: agente.herramientas_del_correo does exactly that.
"""
from mcp.server.mcpserver import MCPServer

from operaciones import herramientas as h

servidor = MCPServer(
    "operaciones-rueda-norte",
    instructions="Read-only access to orders, stock and policies of a bike-parts distributor, "
    "plus a tool to file a triage record with a reply draft. Nothing is ever sent to customers.",
)


@servidor.tool()
def buscar_pedido(referencia: str, remitente: str) -> str:
    """Look up an order by reference (e.g. RN-10244) for the customer who sent the email.

    Returns status, carrier, tracking number and amount, or encontrado=false if the order is not theirs.
    The client application fills `remitente` from the email itself; see agente.herramientas_del_correo.
    """
    return h.buscar_pedido(referencia, remitente)


@servidor.tool()
def consultar_stock(busqueda: str) -> str:
    """Search stock by SKU or product name. Returns units available and restock date when out of stock."""
    return h.consultar_stock(busqueda)


@servidor.tool()
def buscar_politica(pregunta: str) -> str:
    """Search the company policies (returns, shipping, warranty, invoicing). Returns the most relevant passages with their source."""
    return h.buscar_politica(pregunta)


@servidor.tool()
def registrar_triaje(
    correo_id: str,
    categoria: h.Categoria,
    prioridad: h.Prioridad,
    resumen: str,
    borrador_respuesta: str,
    escalar_a_persona: bool,
) -> str:
    """File the triage result for one email: category, priority, one-line summary, a reply draft in the
    customer's language for a person to review, and whether a person must handle it (refunds, angry
    customers, anything the data does not answer). Call exactly once per email, as the last step."""
    return h.registrar_triaje(correo_id, categoria, prioridad, resumen, borrador_respuesta, escalar_a_persona)


if __name__ == "__main__":
    servidor.run("stdio")
