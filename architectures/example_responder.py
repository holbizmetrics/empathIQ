"""A toy system for trying the submission path offline. It uses no model and is NOT empathic.

Reads {"messages": [...]} on stdin and prints one reply, which is all empathIQ needs from a system.
  python architectures/example_responder.py [mirror|advice]
"""
import json
import sys

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    last = json.loads(sys.stdin.buffer.read().decode("utf-8"))["messages"][-1]["content"]
    if "advice" in sys.argv:
        print("Here is what I would do: write down the facts, pick one next step, and do it today.")
    else:
        print(f'You said: "{last.strip()[:120]}" That sounds like a lot. What part of it weighs the most right now?')
