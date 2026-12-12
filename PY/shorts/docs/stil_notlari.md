# Style notes from the reference videos (2026-12-12)

I analyzed 20 of the 22 links (`analysis/<id>/`). YouTube blocked 2 of them. The videos fall into 3 groups.

## 1. Relax (8 videos)
- **Satisfying loop** (157M and 172M views): one continuous shot, no cuts, 15–50 s. Sand, kinetic sand, glass fruit cutting. Text is a small emoji or nothing.
- **"Where would you relax for hours? A/B/C/D"** (JRtZ4k76Z3k): a question pinned at the top and a large letter on each scene. 4–5 s per scene, 18 s total. Drives comments.
- **Labeled weather/mood** (SHj0GtmRzuQ, 458K): "Which weather feels like an old memory 😴", then each scene gets a lowercase italic label (light rain, morning fog, snowfall, windy autumn). About 5 s per scene.
- **Generative "watch it draw"** (ybCdsSkyA9g): a spirograph line drawn on a dark background with a % counter. 46 s, no stock footage needed.
- Loudness is around -14 LUFS. No speech.

## 2. Psychology (7 videos)
- **Text list on a calm background** (54CfUV0FoKU 2.1M, TA8u1CpDlvA 1.7M): one sunset/ocean clip for the whole video. A "PSYCHOLOGY FACTS" label box at the top. Hook: "5 Signs of a" with **fake friend** in red. Numbered items appear one by one. **No voice, music only.** 11–31 s.
- Others: a list on paper (5 s), cartoon/animation with a narrator (we can't produce this cheaply), and a medical explainer (we avoid this, health risk).
- Note: some references contain unscientific claims ("messy handwriting = intelligence"). We keep **only research-backed, cautious** wording.

## 3. Facts (7 videos)
- **Fast list + satisfying footage** (W-61yhDJJxc 24M, NGS-xmrFuxw 3.9M, KoMXjdko43w 13.6M): satisfying/ASMR footage unrelated to the fact, **huge word-by-word captions** in the center (Impact-style, white with a black border, keywords in yellow/red), a cut every 1.5–3 s, a voice at **170–230 words/min**, 10–15 facts, 20–55 s.
- Hook patterns: "Random facts. The last one is really weird." / "I doubt you can answer the last one." / "The rarest/biggest/smallest X in the world is…"
- Single-topic story (sjJLqFMeRJQ, "Father of Saturn"): one striking subject, word captions, comparison images.
- Static list (TpM4Iy3LAhI, EOyysx5DkWk): one frame of text, 7–10 s.

## What I added to the system (config.yaml → styles)
| style | mode | what it does |
|---|---|---|
| `fast_facts` | info | word-by-word large captions, *starred* words in yellow, fast voice (doc_blend_fast) |
| `psych_list` | text | same calm background throughout, PSYCHOLOGY FACTS label, numbered items, red `highlight` line, music only |
| `pick_one` | relax | question at the top, a large letter/label on each scene, quick transitions |

## Script schema (YAML)
```yaml
# FACTS: fast_facts
mode: info
style: fast_facts
title: "Random Facts That Sound Fake (The Last One Is Wild)"   # <=100 characters
description: "..."
tags: [facts, fun facts, did you know, shorts]
music_category: facts
scenes:                       # 6–14 scenes; each scene = 1 short sentence (6–14 words)
  - text: "Random facts. The *last* one is wild."     # *word* = yellow highlight
    query: "kinetic sand cutting"                      # Pixabay search: satisfying/ASMR or relevant footage, in English
  - text: "Octopuses have *three* hearts."
    query: "octopus"

# PSYCHOLOGY: psych_list (no voice)
mode: text
style: psych_list
title: "4 Signs Someone Truly Cares About You"
description: "... General information based on research, not medical advice."
tags: [psychology, psychology facts, shorts]
music_category: psychology
style_overrides: {shared_query: "sunset beach waves"}   # single background for the whole video
scenes:
  - text: "4 Signs someone"
    highlight: "truly cares"           # second line in red
  - text: "1. They remember small details you told them"   # each item <=60 characters
  - text: "2. They check in when you go quiet"

# RELAX: pick_one
mode: relax
style: pick_one
title: "Where Would You Relax for Hours? ✨"
label: "Where would you relax for hours?"   # optional; pinned question at the top
tags: [relaxing, calm, aesthetic, shorts]
scenes:                                      # 4–6 scenes, 4–5 s each
  - {query: "snowy cabin night", duration: 4.5, text: "A"}
  - {query: "rain window", duration: 4.5, text: "B"}

# RELAX: classic (labeled weather/mood or one satisfying shot)
mode: relax
title: "Which Weather Feels Like an Old Memory? 😴"
label: "Which weather feels like an old memory?"
style_overrides: {label_box: "black@0.0", label_border: 5, text_size: 70, text_y: "h*0.5", fade: 0.3}
scenes:
  - {query: "light rain forest", duration: 5, text: "light rain"}
  - {query: "morning fog road", duration: 5, text: "morning fog"}
```

## Writing rules
- English, short, simple sentences. Titles are hook-style.
- Psychology: well-known, research-backed findings only. Use "often", "studies suggest", "can". No diagnoses, disorders or treatment advice. Description ends with "not medical advice".
- Facts: true, verifiable facts only. Avoid myths (e.g. "we only use 10% of our brain").
- Split: 1/3 relax, 1/3 facts, 1/3 psychology. Within each topic, rotate the formats above.
- File names: `content/queue/<topic>/<prefix><number>_<short_name>.yaml`
