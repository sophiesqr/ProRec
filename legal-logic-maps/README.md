# Legal Logic Maps — Sophie Squire, J.D.

I started making these maps in law school because I couldn't really understand a complicated rule until I could see how its pieces fit together. I wanted to know what changed the answer, what happened next, and where a seemingly straightforward rule became too nuanced to reduce to a yes/no decision.

Since graduating, I’ve continued to reference these maps whenever their subject matter comes up in my work. I still use my civil procedure timeline regularly, for example, and frequently referred to my Private Works Act and property maps during my insurance-defense work.

## Selected maps

| Map | What it demonstrates |
| --- | --- |
| [Louisiana leases (PDF)](maps/leases.pdf) | Interdependent contractual obligations; defaults, carve-outs, remedies and waiver language |
| [Private Works Act (PDF)](maps/private-works-act.pdf) | Conditional workflows: claimant type, notice events, privity and different filing paths |
| [Civil procedure timeline (PDF)](maps/civil-procedure-timeline.pdf) | Event dependencies, sequencing, conditional next steps and timing traps |

[**View the three-page portfolio**](portfolio.pdf) — a short, screen-share-friendly walkthrough of how the same reasoning transfers to legal product design.

The lease and PWA PDFs are vector reconstructions of my original Miro maps; node content and layout are retained, while connector routing and typography are approximate. The civil-procedure PDF preserves my original export. These are historical study notes, not verified current statements of law or legal advice.

## From a legal rule to a playbook check

The most useful part of a map isn't the visual itself. It's specifying what information matters, what changes the result, and when the available information isn't enough to make a decision. That's also how I approach the design of AI workflows: first establish how I would reason through the task without AI, then identify what can be structured, tested or escalated.

The fictional **tenant-side lease repair playbook** in [examples/](examples/) is a small illustration of that approach. It does not implement Louisiana law or represent an actual company's policy.

- Define a preferred allocation of responsibility and its exception.
- Identify missing or ambiguous context before making a recommendation.
- Preserve the existing clause if the result is compliant; recommend a targeted change only if it is not.
- Escalate issues involving health or safety rather than applying a rule mechanically.

The evaluator reads structured inputs and a policy file. Run its built-in tests with only Python 3:

```sh
python examples/check_playbook.py
```

[Policy JSON](examples/lease_repair_playbook.json) · [Evaluator and tests](examples/check_playbook.py) · [Example inputs and expected results](examples/cases.json)

This is a deterministic demonstration, not a contract extraction model or a production review tool. An AI system could propose the structured inputs from the contract and cite the supporting clause; a reviewer would still need to validate the extraction, the policy and the treatment of exceptions.

## Related project

[ProRec](https://github.com/sophiesqr/ProRec) takes a similar approach to a different problem: structuring record-production reconciliation around the way I would approach it manually, with evidence, checks and clear indications of what needs further review.

No client files or case-specific work product are included in this collection.
