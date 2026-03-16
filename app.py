"""
Squire — Streamlit web app
Your loyal AI assistant that remembers everything about your book.
"""

import os
import streamlit as st
from mem0 import MemoryClient
import anthropic

st.set_page_config(page_title="Squire ⚔", page_icon="⚔", layout="centered")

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


def get_secret(key: str) -> str:
    """Read from st.secrets (Streamlit Cloud) or env vars (local dev)."""
    try:
        val = st.secrets.get(key, "")
        return val or ""
    except Exception:
        return os.getenv(key, "")


# ── Init clients once per session ──────────────────────────────────────────────
if "clients_ready" not in st.session_state:
    st.session_state.clients_ready = False
    st.session_state.init_error = ""

if not st.session_state.clients_ready:
    anthropic_key = get_secret("ANTHROPIC_API_KEY")
    mem0_key = get_secret("MEM0_API_KEY")
    missing = [k for k, v in [("ANTHROPIC_API_KEY", anthropic_key), ("MEM0_API_KEY", mem0_key)] if not v]
    if missing:
        st.session_state.init_error = f"Missing keys: {', '.join(missing)}"
    else:
        try:
            st.session_state.claude = anthropic.Anthropic(api_key=anthropic_key)
            st.session_state.memory = MemoryClient(api_key=mem0_key)
            st.session_state.clients_ready = True
            st.session_state.init_error = ""
        except Exception as e:
            st.session_state.init_error = str(e)

if "messages" not in st.session_state:
    st.session_state.messages = []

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

    if st.button("📚 Show all memories", use_container_width=True):
        st.session_state.show_memories = True

    if st.button("🗑 Clear chat history", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

    st.divider()
    st.caption("Memories persist across sessions via mem0 cloud.")


# ── Main ─────────────────────────────────────────────────────────────────────────
st.title("⚔ Squire")
st.caption("Remembers everything about your book — characters, plot, world, ideas.")

# Show error and stop if keys are missing or init failed
if not st.session_state.clients_ready:
    st.error(f"⚠ Could not initialise: {st.session_state.init_error}")
    st.markdown("Add your API keys to **Streamlit secrets** (cloud) or `.streamlit/secrets.toml` (local):")
    st.code(
        'ANTHROPIC_API_KEY = "sk-ant-..."\nMEM0_API_KEY = "m0-..."',
        language="toml",
    )
    st.stop()

claude_client: anthropic.Anthropic = st.session_state.claude
memory_client: MemoryClient = st.session_state.memory


def format_memories(memories: list) -> str:
    if not memories:
        return ""
    lines = ["Relevant memories from past conversations:\n"]
    for i, mem in enumerate(memories, 1):
        text = mem.get("memory", mem.get("text", str(mem)))
        lines.append(f"{i}. {text}")
    return "\n".join(lines)


def stream_response(messages: list):
    with claude_client.messages.stream(
        model="claude-opus-4-6",
        max_tokens=2048,
        system=SYSTEM_PROMPT,
        messages=messages,
    ) as stream:
        for text in stream.text_stream:
            yield text


# Show memories panel
if st.session_state.get("show_memories"):
    st.session_state.show_memories = False
    with st.spinner("Fetching memories..."):
        try:
            all_mems = memory_client.get_all(user_id=st.session_state.user_id)
            results = all_mems if isinstance(all_mems, list) else all_mems.get("results", [])
            if results:
                with st.expander(f"📚 All memories ({len(results)})", expanded=True):
                    for i, mem in enumerate(results, 1):
                        text = mem.get("memory", mem.get("text", str(mem)))
                        st.markdown(f"{i}. {text}")
            else:
                st.info("No memories stored yet — start chatting!")
        except Exception as e:
            st.error(f"Could not fetch memories: {e}")

# Render chat history
for msg in st.session_state.messages:
    with st.chat_message(msg["role"], avatar="🧑" if msg["role"] == "user" else "⚔"):
        st.markdown(msg["content"])

# Chat input
if prompt := st.chat_input("Tell your squire something about your book..."):
    with st.chat_message("user", avatar="🧑"):
        st.markdown(prompt)

    # Fetch relevant memories
    with st.spinner("Recalling memories..."):
        try:
            relevant = memory_client.search(prompt, user_id=st.session_state.user_id, limit=10)
            results = relevant if isinstance(relevant, list) else relevant.get("results", [])
            memory_context = format_memories(results)
        except Exception:
            memory_context = ""

    # Build message list for Claude
    history = list(st.session_state.messages)
    augmented = f"{memory_context}\n\n---\n\nMaster says: {prompt}" if memory_context else prompt
    history.append({"role": "user", "content": augmented})

    # Stream response
    with st.chat_message("assistant", avatar="⚔"):
        try:
            response_text = st.write_stream(stream_response(history))
        except Exception as e:
            st.error(f"Error from Claude: {e}")
            st.stop()

    # Save to session
    st.session_state.messages.append({"role": "user", "content": prompt})
    st.session_state.messages.append({"role": "assistant", "content": response_text})
    if len(st.session_state.messages) > 40:
        st.session_state.messages = st.session_state.messages[-40:]

    # Save to mem0
    try:
        memory_client.add(
            [
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": response_text},
            ],
            user_id=st.session_state.user_id,
        )
    except Exception:
        pass  # memory failure shouldn't break the chat
