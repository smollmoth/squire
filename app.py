"""
Squire — Streamlit web app
Your loyal AI assistant that remembers everything about your book.
"""

import os
import streamlit as st
from mem0 import MemoryClient
import anthropic

# ── Page config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Squire ⚔",
    page_icon="⚔",
    layout="centered",
)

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


# ── Secrets — works on Streamlit Cloud and local .streamlit/secrets.toml ───────
def get_secret(key: str) -> str:
    """Read from st.secrets first, fall back to env vars for local dev."""
    try:
        return st.secrets[key]
    except (KeyError, FileNotFoundError):
        value = os.getenv(key, "")
        return value


# ── Cached clients (one instance per session) ──────────────────────────────────
@st.cache_resource
def get_clients():
    anthropic_key = get_secret("ANTHROPIC_API_KEY")
    mem0_key = get_secret("MEM0_API_KEY")
    if not anthropic_key or not mem0_key:
        return None, None
    return (
        anthropic.Anthropic(api_key=anthropic_key),
        MemoryClient(api_key=mem0_key),
    )


# ── Session state defaults ──────────────────────────────────────────────────────
if "messages" not in st.session_state:
    st.session_state.messages = []  # [{role, content}]

if "user_id" not in st.session_state:
    st.session_state.user_id = get_secret("SQUIRE_USER_ID") or "master"


# ── Sidebar ─────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("⚔ Squire")
    st.caption("Your loyal book assistant")
    st.divider()

    user_id = st.text_input("Memory namespace", value=st.session_state.user_id)
    if user_id != st.session_state.user_id:
        st.session_state.user_id = user_id

    st.divider()

    # Show all memories
    if st.button("📚 Show all memories", use_container_width=True):
        st.session_state.show_memories = True

    # Clear chat history
    if st.button("🗑 Clear chat history", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

    st.divider()
    st.caption("Memories persist across sessions via mem0 cloud.")


# ── Helpers ─────────────────────────────────────────────────────────────────────
def format_memories(memories: list) -> str:
    if not memories:
        return ""
    lines = ["Relevant memories from past conversations:\n"]
    for i, mem in enumerate(memories, 1):
        text = mem.get("memory", mem.get("text", str(mem)))
        lines.append(f"{i}. {text}")
    return "\n".join(lines)


def stream_response(claude: anthropic.Anthropic, messages: list):
    """Yield text chunks from Claude streaming."""
    with claude.messages.stream(
        model="claude-opus-4-6",
        max_tokens=2048,
        system=SYSTEM_PROMPT,
        messages=messages,
    ) as stream:
        for text in stream.text_stream:
            yield text


# ── Main UI ──────────────────────────────────────────────────────────────────────
st.title("⚔ Squire")
st.caption("Remembers everything about your book — characters, plot, world, ideas.")

# Check secrets
claude_client, memory_client = get_clients()
if not claude_client or not memory_client:
    st.error(
        "API keys not configured. "
        "Add `ANTHROPIC_API_KEY` and `MEM0_API_KEY` to your Streamlit secrets "
        "or a local `.streamlit/secrets.toml` file."
    )
    st.code(
        "[secrets]\nANTHROPIC_API_KEY = 'sk-ant-...'\nMEM0_API_KEY = 'm0-...'",
        language="toml",
    )
    st.stop()

# Show memories panel if requested
if st.session_state.get("show_memories"):
    st.session_state.show_memories = False
    with st.spinner("Fetching memories..."):
        all_mems = memory_client.get_all(user_id=st.session_state.user_id)
        results = all_mems if isinstance(all_mems, list) else all_mems.get("results", [])
    if results:
        with st.expander(f"📚 All memories ({len(results)})", expanded=True):
            for i, mem in enumerate(results, 1):
                text = mem.get("memory", mem.get("text", str(mem)))
                st.markdown(f"{i}. {text}")
    else:
        st.info("No memories stored yet — start chatting!")

# Render chat history
for msg in st.session_state.messages:
    with st.chat_message(msg["role"], avatar="🧑" if msg["role"] == "user" else "⚔"):
        st.markdown(msg["content"])

# Chat input
if prompt := st.chat_input("Tell your squire something about your book..."):
    # Show user message
    with st.chat_message("user", avatar="🧑"):
        st.markdown(prompt)

    # Retrieve relevant memories
    with st.spinner("Recalling memories..."):
        relevant = memory_client.search(
            prompt, user_id=st.session_state.user_id, limit=10
        )
        results = relevant if isinstance(relevant, list) else relevant.get("results", [])
        memory_context = format_memories(results)

    # Build messages for Claude
    history = list(st.session_state.messages)
    augmented = f"{memory_context}\n\n---\n\nMaster says: {prompt}" if memory_context else prompt
    history.append({"role": "user", "content": augmented})

    # Stream Claude response
    with st.chat_message("assistant", avatar="⚔"):
        response_text = st.write_stream(stream_response(claude_client, history))

    # Persist to session state (using original prompt, not augmented)
    st.session_state.messages.append({"role": "user", "content": prompt})
    st.session_state.messages.append({"role": "assistant", "content": response_text})

    # Store in mem0 (background — don't block UI)
    memory_client.add(
        [
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": response_text},
        ],
        user_id=st.session_state.user_id,
    )

    # Trim history to last 20 turns
    if len(st.session_state.messages) > 40:
        st.session_state.messages = st.session_state.messages[-40:]
