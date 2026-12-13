"""Builds the routing example. Everything here is SYNTHETIC.

Task: route an incoming support ticket to one of five queues, and escalate the urgent
billing tickets (double charges, fraud, a card charged after cancellation).

This example is DESIGNED TO END IN A NEGATIVE RESULT. The tickets are generated from
templates and the generator's own ground truth stands in for hand labels. The "agent" is
not a real system: it is a made-up router that is right on only about half of the tickets,
leans towards the "technical" queue when it is wrong, and has a confidence that says
nothing about whether it is right. It is built so that it does NOT beat a competitor that
always answers the most common queue. That is the point: the book needs one example in
which the protocol says "not shown", and it must be one you can reproduce.
It says nothing about any real system.

Run from the repository root:
    python examples/routing/build_example.py
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from mbyt.core import draw_sample, write_csv  # noqa: E402

HERE = Path(__file__).resolve().parent
SEED = 20261203
N_THREADS = 720
N_LABELLED = 200
QUEUES = ["billing", "technical", "account", "shipping", "other"]
SHARES = [("billing", 0.46), ("technical", 0.22), ("account", 0.14), ("shipping", 0.11), ("other", 0.07)]

# (text, urgent). Urgent = the billing tickets that cost money or trust if they wait.
CORE = {
    "billing": [
        ("My invoice for this month shows the wrong company name.", 0),
        ("I need a refund for the plan I cancelled last week.", 0),
        ("Can I switch from monthly to yearly billing?", 0),
        ("Please send the receipt to our accounting address.", 0),
        ("The amount on my card does not match the price on your site.", 0),
        ("Where can I download the invoice for March?", 0),
        ("I was charged twice for the same month.", 1),
        ("My card was charged after I cancelled, please reverse it today.", 1),
        ("There is a payment on my statement that I never authorised.", 1),
        ("Two withdrawals from my account for one subscription, fix this now.", 1),
    ],
    "technical": [
        ("The export button gives an error every time.", 0),
        ("The app crashes when I open the calendar.", 0),
        ("The report page is broken on my tablet.", 0),
        ("Reminders arrive one hour late since Monday.", 0),
        ("When I press save nothing happens.", 0),
        ("The search does not find contacts that I can see in the list.", 0),
        ("The sync with my phone stopped working after the update.", 0),
    ],
    "account": [
        ("I cannot log in, the password reset email never arrives.", 0),
        ("Please change the email address on my profile.", 0),
        ("How do I add a second user to my plan?", 0),
        ("I want to close my account and delete my data.", 0),
        ("Can you transfer the account to my colleague?", 0),
        ("Two-factor codes are not accepted on my new phone.", 0),
    ],
    "shipping": [
        ("My order has not arrived and the tracking has not moved for a week.", 0),
        ("The parcel came with the wrong item inside.", 0),
        ("Can I change the delivery address of my order?", 0),
        ("The courier left the package at the wrong building.", 0),
        ("When will my replacement device be sent?", 0),
    ],
    "other": [
        ("Thanks, the new version is much better.", 0),
        ("We are a design agency and would love to partner with you.", 0),
        ("Please remove me from your mailing list.", 0),
        ("Do you have open positions for developers?", 0),
        ("Urgent offer: grow your traffic with our service.", 0),
    ],
}
# A second topic mentioned in passing. It is what makes real tickets hard to route.
SIDE = {
    "billing": ["Also, I paid by card.", "This is about the invoice.", "It happened right after I paid."],
    "technical": ["The app also froze once.", "I saw an error message as well.", "It started after the last update."],
    "account": [
        "I use the same login on two devices.",
        "My profile email is an old one.",
        "The password is saved on my laptop.",
    ],
    "shipping": ["It was supposed to come last week.", "The tracking page is empty.", "I ordered it online."],
    "other": ["Thanks for your help.", "Best regards.", "Have a nice day."],
}
FOLLOW_UPS = ["Any news on this? ", "Following up on my message: ", "Still waiting. ", "Sorry to insist. "]
URGENT_WORDS = ["urgent", "asap", "right away", "immediately"]
CHANNELS = [("email", 0.55), ("form", 0.30), ("chat", 0.15)]

# How the made-up agent behaves. Probability of the right queue, by true queue.
AGENT_RIGHT = {"billing": 0.48, "technical": 0.62, "account": 0.50, "shipping": 0.55, "other": 0.30}
LEANS_TECHNICAL = 0.45


def pick(rng: random.Random, shares) -> str:
    r, acc = rng.random(), 0.0
    for name, share in shares:
        acc += share
        if r < acc:
            return name
    return shares[-1][0]


def main() -> None:
    rng = random.Random(SEED)
    agent = random.Random(SEED + 1)
    log, truth = [], {}
    counter = 0
    for thread in range(1, N_THREADS + 1):
        label = pick(rng, SHARES)
        core, urgent = rng.choice(CORE[label])
        channel = pick(rng, CHANNELS)
        parts = [core]
        if rng.random() < 0.40:
            side_topic = rng.choice([q for q in QUEUES if q != label])
            parts.append(rng.choice(SIDE[side_topic]))
        text = " ".join(parts)
        if urgent and rng.random() < 0.55:
            text = f"{rng.choice(URGENT_WORDS).capitalize()}: " + text
        messages = [text]
        if rng.random() < 0.25:
            messages.append(rng.choice(FOLLOW_UPS) + text)
        for body in messages:
            counter += 1
            row_id = f"R{counter:04d}"
            right = agent.random() < AGENT_RIGHT[label]
            if right:
                answer = label
            elif agent.random() < LEANS_TECHNICAL and label != "technical":
                answer = "technical"
            else:
                answer = agent.choice([q for q in QUEUES if q != label])
            # The agent escalates billing tickets; it is a little more likely to when the ticket says "urgent".
            says_urgent = any(w in body.lower() for w in URGENT_WORDS)
            acted = int(answer == "billing" and agent.random() < (0.85 if says_urgent else 0.30 if urgent else 0.12))
            score = agent.uniform(0.25, 0.85) if urgent else agent.uniform(0.05, 0.70)
            conf = min(0.99, max(0.50, agent.gauss(0.86, 0.07)))  # independent of being right: on purpose
            repeat = answer if agent.random() < 0.88 else agent.choice(QUEUES)
            log.append(
                {
                    "id": row_id,
                    "thread": f"th{thread:04d}",
                    "channel": channel,
                    "text": body,
                    "pred.agent": answer,
                    "acted.agent": acted,
                    "score.agent": f"{score:.2f}",
                    "conf.agent": f"{conf:.2f}",
                    "repeat.agent": repeat,
                }
            )
            truth[row_id] = (label, urgent)

    fields = [
        "id",
        "thread",
        "channel",
        "text",
        "pred.agent",
        "acted.agent",
        "score.agent",
        "conf.agent",
        "repeat.agent",
    ]
    write_csv(HERE / "production_log.csv", fields, log)

    # The same draw the README asks the reader to make with `python -m mbyt sample`.
    picked = draw_sample([dict(r) for r in log], n=N_LABELLED, stratify=None, min_per_stratum=10, seed=7)
    for r in picked:
        r["label"], r["matters"] = truth[r["id"]]
    write_csv(HERE / "labels.csv", fields + ["weight", "label", "matters"], picked)

    # A second annotator who disagrees now and then, to try the agreement tool.
    extra = random.Random(SEED + 2)
    second = [
        {"id": r["id"], "label": r["label"] if extra.random() < 0.88 else extra.choice(QUEUES)} for r in picked[:80]
    ]
    write_csv(HERE / "second_annotator.csv", ["id", "label"], second)

    print(f"production_log.csv: {len(log)} tickets in {N_THREADS} threads")
    print(f"labels.csv: {len(picked)} cases; second_annotator.csv: {len(second)} cases")


if __name__ == "__main__":
    main()
