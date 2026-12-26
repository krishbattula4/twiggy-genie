"""Measure what the two privacy filters let through. Nothing is sent anywhere.

    python -m evaluation.conversation.privacy --set holdout [--show]

`sent` counts any text at all, even when every private word in it is hidden.
"""

import argparse
import json
from pathlib import Path

from app.genie.language import history_text
from app.genie.reader import message


def leaves(text):
    """The words that recovery would send, or None."""
    words = message(text).sendable
    return " ".join(words) if words and any(word.islower() for word in words) else None


def measure(texts):
    return dict(
        messages=len(texts), saved=sum(bool(history_text(text)) for text in texts),
        sent=sum(bool(leaves(text)) for text in texts),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set", choices=["development", "holdout"], required=True)
    parser.add_argument("--show", action="store_true", help="also list what would be sent")
    args = parser.parse_args()
    path = Path(__file__).with_name(f"privacy_{args.set}.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    groups = data["private"] | {"ordinary": data["ordinary"]}
    result = {name: measure(texts) for name, texts in groups.items()}
    result["private total"] = measure([t for texts in data["private"].values() for t in texts])
    print(json.dumps(result, indent=1))
    if args.show:
        for name, texts in groups.items():
            for text in texts:
                if bool(out := leaves(text)) == (name != "ordinary"):
                    print(f"{name}: {text} => {out}")


if __name__ == "__main__":
    main()
