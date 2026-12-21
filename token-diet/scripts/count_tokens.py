#!/usr/bin/env python3
"""Compare the token cost of the same text in your language and in English.

Usage:
  python count_tokens.py --native de.txt --en en.txt
  python count_tokens.py --native "Merhaba dünya" --en "Hello world"

Each of --native / --en is a path to an existing file or a literal string.
GPT counts run offline with tiktoken (the first run downloads the encoding).
Claude counts run only when ANTHROPIC_API_KEY is set (Anthropic count-tokens API).
"""
import argparse
import os
import sys

TEXT_EXTS = (".txt", ".md", ".json", ".csv", ".py", ".js", ".ts", ".html")


def load(value):
    """Return file contents if `value` is an existing file, else `value` itself."""
    if os.path.isfile(value):
        with open(value, encoding="utf-8") as f:
            return f.read()
    if value.lower().endswith(TEXT_EXTS) and " " not in value:
        sys.exit(f"error: file not found: {value}")
    return value


O200K = ("o200k_base", "GPT-5.x / 4o (o200k)")
CL100K = ("cl100k_base", "GPT-4 (cl100k)")


def gpt_counts(text, encodings=(O200K, CL100K)):
    try:
        import tiktoken
    except ImportError:
        return {}
    out = {}
    for name, label in encodings:
        try:
            out[label] = len(tiktoken.get_encoding(name).encode(text))
        except Exception as e:  # e.g. encoding download blocked
            print(f"[skip] {label}: {e}", file=sys.stderr)
    return out


def claude_count(client, text, model, overhead):
    """Tokens of `text` alone: message count minus the fixed message wrapper."""
    n = client.messages.count_tokens(model=model, messages=[{"role": "user", "content": text}]).input_tokens
    return max(n - overhead, 0)


def claude_counts(native, en, model):
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    try:
        import anthropic

        client = anthropic.Anthropic()
        # Wrapper overhead: a one-character message minus that character (~1 token).
        overhead = client.messages.count_tokens(
            model=model, messages=[{"role": "user", "content": "."}]
        ).input_tokens - 1
        return claude_count(client, native, model, overhead), claude_count(client, en, model, overhead)
    except Exception as e:
        print(f"[skip] Claude ({model}): {e}", file=sys.stderr)
        return None


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    p = argparse.ArgumentParser(description="Compare native-language vs English token counts.")
    p.add_argument("--native", "--tr", dest="native", required=True, help="text in your language, or a file path")
    p.add_argument("--en", required=True, help="English text or file path")
    p.add_argument("--claude-model", default="claude-sonnet-5-5", help="model id for the Claude count")
    a = p.parse_args(argv)

    native, en = load(a.native), load(a.en)
    if not native.strip() or not en.strip():
        sys.exit("error: --native and --en must not be empty")

    rows = []
    gnat, gen = gpt_counts(native), gpt_counts(en)
    rows += [(label, gnat[label], gen[label]) for label in gnat if label in gen]
    c = claude_counts(native, en, a.claude_model)
    if c:
        rows.append((f"Claude ({a.claude_model})", c[0], c[1]))
    if not rows:
        sys.exit("error: no tokenizer available. Run: pip install tiktoken anthropic")

    print(f"Characters: native={len(native)}  EN={len(en)}\n")
    print(f"{'Tokenizer':<32}{'Native':>8}{'EN':>8}{'Ratio':>8}{'EN saves':>10}")
    print("-" * 66)
    for label, t, e in rows:  # t = native tokens, e = English tokens
        ratio = f"{t / e:.2f}x" if e else "n/a"
        saves = f"{(1 - e / t) * 100:.1f}%" if t else "n/a"
        print(f"{label:<32}{t:>8}{e:>8}{ratio:>8}{saves:>10}")
    if c is None:
        print("\n(Claude skipped: set ANTHROPIC_API_KEY to include it.)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
