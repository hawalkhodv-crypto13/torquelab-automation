# TorqueLab daily researcher output contract

Use the existing noon IST ChatGPT task. Research exactly five genuinely distinct
topics: facts, comparison, engineering, history, news. Review previous batches
and the exported ledger if available. Do not invent model specifications, dates,
licenses, authors, or source URLs. Read at least two credible distinct sources per
topic; map each source to a specific factual claim. For news use current dated
sources. Use original narration with a strong hook in scene 1; write roughly
80–100 words per video, divided into 3–8 scenes. Actual duration is measured after
TTS and must be 30–50 seconds.

Return ONLY a valid JSON object following this shape, with five complete videos.
No Markdown fences in the file. Change all example text. Review visual file pages
for relevance, identity, rights and license. Select an exact Wikimedia Commons
File: title for each scene, licensed CC0, CC BY 4.0 or public domain;
use JPEG/PNG only. Avoid noncommercial, no-derivatives, share-alike or ambiguous
rights and footage with visible people or endorsements. Do not use a random
Google image or screenshot. Alternatively the owner can provide a local image
and attest to rights. Do not mark facts_reviewed or visual_reviewed true unless
actually reviewed; if insufficient evidence, flag the item and do not render.
Set made_for_kids according to the actual intended audience (not creator age).

Illustrative shape (NOT a valid batch; intentionally incomplete):

```json
{
  "date": "YYYY-MM-DD",
  "videos": [
    {
      "id": "yyyy-mm-dd-facts-unique-slug",
      "category": "facts",
      "topic": "Specific factual topic",
      "title": "Engaging accurate YouTube title",
      "description": "Original video description",
      "hashtags": ["#Cars", "#TorqueLab", "#Shorts"],
      "made_for_kids": false,
      "facts_reviewed": false,
      "sources": [
        {"url": "https://example.com/replace", "claim": "Replace with verified claim"},
        {"url": "https://example.org/replace", "claim": "Replace with verified claim"}
      ],
      "scenes": [
        {
          "narration": "Replace with original spoken text",
          "visual_reviewed": false,
          "asset": {"type": "commons", "file": "File:REPLACE.jpg"}
        }
      ]
    }
  ]
}
```

Save as local `inbox/YYYY-MM-DD.json` (IST date). Do not commit credentials,
research queue or videos to a public GitHub repo. Until an authorized automatic
file delivery mechanism is configured and verified, the owner needs to save
the task output locally. The ChatGPT subscription is not an external API key.
