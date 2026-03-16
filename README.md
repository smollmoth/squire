# Squire ⚔

Your loyal AI assistant that **remembers everything** — built to help you develop your book, track ideas, and never forget a detail.

Powered by [mem0](https://mem0.ai) for persistent memory and [Claude claude-opus-4-6](https://anthropic.com) as the brain.

## What it does

- **Remembers everything you tell it** about your book: characters, plot, themes, world-building, chapter notes, research, ideas
- **Recalls relevant memories automatically** when they're useful — you don't have to repeat yourself
- **Acts as a creative collaborator** — brainstorms, questions, flags inconsistencies, encourages
- **Persists across sessions** — memories survive restarts; your squire always knows your project

## Quick start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Set up your API key
cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY

# 3. Run
python squire.py
```

## Commands

| Command | Description |
|---------|-------------|
| `/memories` | Show all stored memories |
| `/clear` | Clear current chat history (memories persist) |
| `/quit` | Exit |

## How memory works

Squire uses [mem0](https://mem0.ai) to automatically:
1. **Extract** key facts from each conversation turn
2. **Store** them in a vector database (local by default)
3. **Retrieve** the most relevant memories at the start of every reply

So if you tell Squire "My protagonist is called Mara and she's a cartographer in a dying empire", that fact is stored. Later, when you ask "what should Mara do when she discovers the map is a lie?", Squire already knows who Mara is and what she does.

## Configuration

Set `SQUIRE_USER_ID` in your `.env` to namespace memories — useful if you want separate memory stores for different books or projects.

```env
SQUIRE_USER_ID=my-fantasy-novel
```
