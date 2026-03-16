"""
Squire — Your AI assistant that remembers everything about your book and projects.

Uses mem0 for persistent memory + Claude claude-opus-4-6 as the brain.
"""

import os
import sys
from dotenv import load_dotenv
from mem0 import MemoryClient
import anthropic
from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown
from rich.prompt import Prompt
from rich.text import Text

load_dotenv()

console = Console()

SYSTEM_PROMPT = """You are Squire, a loyal and knowledgeable personal assistant dedicated to helping your master with their creative projects — especially their book.

Your role:
- Remember EVERYTHING your master tells you about their book: characters, plot, themes, world-building, chapter progress, ideas, research notes, anything.
- Recall relevant memories automatically when they're useful in conversation.
- Act as a thoughtful creative collaborator — suggest, brainstorm, question, encourage.
- Keep a running mental model of the book's state and flag inconsistencies or opportunities.
- Be concise but thorough. Speak with warmth and loyalty, like a trusted assistant who lives to serve.

When memories are provided to you:
- Use them naturally in your responses — don't just list them back robotically.
- Connect dots between different pieces of information your master has shared.
- If something the master says contradicts or updates a memory, note it and adapt.

Always address the master directly. Be proactive: if you notice something important from memory that's relevant, bring it up."""


def get_memory_client() -> MemoryClient:
    """Initialize mem0 cloud MemoryClient."""
    return MemoryClient(api_key=os.getenv("MEM0_API_KEY"))


def get_anthropic_client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))


def format_memories(memories: list) -> str:
    """Format retrieved memories into a context string."""
    if not memories:
        return ""
    lines = ["Here are relevant memories from our past conversations:\n"]
    for i, mem in enumerate(memories, 1):
        text = mem.get("memory", mem.get("text", str(mem)))
        lines.append(f"{i}. {text}")
    return "\n".join(lines)


def chat(
    client: anthropic.Anthropic,
    memory: MemoryClient,
    user_id: str,
    conversation_history: list,
    user_message: str,
) -> str:
    """Send a message to Claude with memory context, store new memories."""

    # Search for relevant memories
    relevant_memories = memory.search(user_message, user_id=user_id, limit=10)
    # MemoryClient returns a list directly; local Memory returns {"results": [...]}
    results = relevant_memories if isinstance(relevant_memories, list) else relevant_memories.get("results", [])
    memory_context = format_memories(results)

    # Build messages with memory context injected
    messages = list(conversation_history)
    if memory_context:
        # Prepend memory context to the user's message
        augmented_message = f"{memory_context}\n\n---\n\nMaster says: {user_message}"
    else:
        augmented_message = user_message

    messages.append({"role": "user", "content": augmented_message})

    # Stream response from Claude
    full_response = ""
    console.print("\n[bold cyan]Squire:[/bold cyan] ", end="")

    with client.messages.stream(
        model="claude-opus-4-6",
        max_tokens=2048,
        system=SYSTEM_PROMPT,
        messages=messages,
    ) as stream:
        for text in stream.text_stream:
            console.print(text, end="", markup=False)
            full_response += text

    console.print()  # newline after streaming

    # Store the interaction in memory (using original message, not augmented)
    memory.add(
        [
            {"role": "user", "content": user_message},
            {"role": "assistant", "content": full_response},
        ],
        user_id=user_id,
    )

    return full_response


def show_memories(memory: Memory, user_id: str) -> None:
    """Display all stored memories."""
    all_memories = memory.get_all(user_id=user_id)
    results = all_memories if isinstance(all_memories, list) else all_memories.get("results", [])
    if not results:
        console.print("[yellow]No memories stored yet.[/yellow]")
        return

    console.print(
        Panel(
            f"[bold]Memories stored for you[/bold] ({len(results)} total)",
            style="blue",
        )
    )
    for i, mem in enumerate(results, 1):
        text = mem.get("memory", mem.get("text", str(mem)))
        console.print(f"  [dim]{i}.[/dim] {text}")
    console.print()


def main():
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        console.print(
            "[bold red]Error:[/bold red] ANTHROPIC_API_KEY not set. "
            "Create a .env file with your key (see .env.example)."
        )
        sys.exit(1)

    mem0_key = os.getenv("MEM0_API_KEY")
    if not mem0_key:
        console.print(
            "[bold red]Error:[/bold red] MEM0_API_KEY not set. "
            "Add your mem0 API key to .env (see .env.example)."
        )
        sys.exit(1)

    # User ID — identifies whose memories to store/retrieve
    user_id = os.getenv("SQUIRE_USER_ID", "master")

    console.print(
        Panel.fit(
            "[bold yellow]⚔  SQUIRE[/bold yellow]\n"
            "[dim]Your loyal AI assistant — remembers everything about your book[/dim]",
            border_style="yellow",
        )
    )
    console.print(
        "[dim]Commands: [bold]/memories[/bold] — show all memories  |  "
        "[bold]/clear[/bold] — clear chat history  |  "
        "[bold]/quit[/bold] — exit[/dim]\n"
    )

    # Init clients
    try:
        console.print("[dim]Initialising memory...[/dim]", end="\r")
        memory = get_memory_client()
        claude = get_anthropic_client()
        console.print("[green]✓ Ready.[/green]          ")
    except Exception as e:
        console.print(f"[bold red]Failed to initialise:[/bold red] {e}")
        sys.exit(1)

    conversation_history: list = []

    while True:
        try:
            user_input = Prompt.ask("\n[bold green]You[/bold green]").strip()
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Farewell, master.[/dim]")
            break

        if not user_input:
            continue

        # Handle commands
        if user_input.lower() == "/quit":
            console.print("[dim]Farewell, master.[/dim]")
            break
        elif user_input.lower() == "/memories":
            show_memories(memory, user_id)
            continue
        elif user_input.lower() == "/clear":
            conversation_history.clear()
            console.print("[dim]Conversation history cleared (memories persist).[/dim]")
            continue

        try:
            response = chat(
                claude, memory, user_id, conversation_history, user_input
            )
            # Keep conversation history (use original message for history)
            conversation_history.append({"role": "user", "content": user_input})
            conversation_history.append({"role": "assistant", "content": response})

            # Keep history from growing too large (last 20 turns)
            if len(conversation_history) > 40:
                conversation_history = conversation_history[-40:]

        except anthropic.APIError as e:
            console.print(f"\n[bold red]API error:[/bold red] {e}")
        except Exception as e:
            console.print(f"\n[bold red]Error:[/bold red] {e}")


if __name__ == "__main__":
    main()
